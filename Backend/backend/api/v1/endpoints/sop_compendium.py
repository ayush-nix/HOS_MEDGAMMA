from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from pydantic import BaseModel
import httpx
import os
import shutil
from api.v1.auth.dependencies import get_current_active_user, admin_required
from api.v1.auth.models import User
from core.celery.tasks import delete_file_task
from fastapi.responses import StreamingResponse, FileResponse
from services.chat_service import get_sop_chat_service
from services.sop_feedback_service import get_sop_feedback_service
from api.v1.utils.serializers import make_json_serializable
from schemas.chat import Query, File as FileSchema
from schemas.domain import Domain, Category
from services.domain_service import get_domain_service
from services.category_service import get_category_service
from typing import List, Optional
from db.session import get_db
from sqlalchemy.ext.asyncio import AsyncSession

class QueryRequest(BaseModel):
    query: str
    domain: str
    category: str | None = None
router = APIRouter()

sop_compendium_url = os.getenv("SOP_COMPENDIUM_URL", "http://sop_compendium:8009")

LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000")

async def log_request(user_id: str, service_name: str, request_data: dict, response_data: dict):
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            await client.post(LOGGER_URL, json={
                "user_id": user_id,
                "service_name": service_name,
                "request": request_data,
                "response": response_data,
            })
        except Exception as e:
            print(f"Failed to log: {e}")

async def _ensure_domain_exists(domain: str):
    print("domain",domain)
    print("sdfsdfsfdsfsdfsf")
    domain_service = get_domain_service()
    print("SFDASDFSDFsaf")
    exists = await domain_service.ensure_exists(domain)
    print("Sfsfsdfsdf")
    if not exists:
        raise HTTPException(status_code=404, detail="Domain not found")


def _get_unpublished_dir(domain: str) -> str:
    base = os.path.abspath(os.path.join(os.getcwd(), "unpublished"))
    path = os.path.join(base, domain)
    os.makedirs(path, exist_ok=True)
    return path


def _safe_filename(name: str) -> str:
    return os.path.basename(name)


@router.get("/domains")
async def list_domains(current_user: User = Depends(get_current_active_user)):
    """List available SOP domains from MongoDB with privacy filtering."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains_for_user(
        user_id=str(current_user.id),
        is_admin=current_user.is_admin(),
    )
    return make_json_serializable({"domains": domains})

@router.get("/domains/details/{domain_name}")
async def get_domain_details(
    domain_name: str,
    current_user: User = Depends(admin_required),
):
    """Get full domain details from MongoDB (admin only)."""
    domain_service = get_domain_service()
    domain = await domain_service.repository.get_by_name(domain_name)
    if not domain:
        raise HTTPException(status_code=404, detail="Domain not found")
    return make_json_serializable(domain)

@router.get("/categories")
async def list_categories(current_user: User = Depends(get_current_active_user)):
    """List available SOP categories from MongoDB."""
    category_service = get_category_service()
    categories = await category_service.list_categories()
    return make_json_serializable({"categories": categories})

@router.post("/domains/unpublish")
async def unpublish_domain_files(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Unpublish published files for a domain (admin or assigned subadmin)."""
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            raise HTTPException(status_code=403, detail="You are not authorized to unpublish this domain")
    
    try:
        # Call SOP service to unpublish published files
        data = {"domain": domain}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/unpublish", data=data)
            response.raise_for_status()
            result = response.json()
        
        if result.get("status") != "unpublished":
            raise HTTPException(status_code=500, detail="Unpublishing failed on remote service")

        # Mark domain as unpublished
        domain_service = get_domain_service()
        await domain_service.mark_as_unpublished(domain)

        return {"message": "Domain files unpublished. Vector DB preserved for incremental updates.", "filenames": result.get("filenames", [])}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unpublish failed: {str(e)}")


@router.get("/domains/published")
async def list_published_domains(current_user: User = Depends(get_current_active_user)):
    """List published domains grouped by category with privacy filtering."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains_for_user(
        user_id=str(current_user.id),
        is_admin=current_user.is_admin(),
    )
    
    # Filter published domains and group by category
    published_domains = [d for d in domains if d.get("is_published", False)]
    
    # Group by category
    categories_dict = {}
    for domain in published_domains:
        category_name = domain.get("category", {}).get("name", "Unknown")
        if category_name not in categories_dict:
            categories_dict[category_name] = []
        
        categories_dict[category_name].append(
            {
                "name": domain.get("name"),
                "description": domain.get("description"),
                "files": domain.get("files", []),
                "subadmins": domain.get("subadmins", []),
                "is_private": domain.get("is_private", False),
            }
        )
    
    # Convert to list format
    result = []
    for category_name, domain_list in categories_dict.items():
        result.append({
            "category": category_name,
            "domains": domain_list
        })
    
    return make_json_serializable(result)


@router.get("/domains/unpublished")
async def list_unpublished_domains(current_user: User = Depends(get_current_active_user)):
    """List unpublished domains grouped by category with privacy filtering."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains_for_user(
        user_id=str(current_user.id),
        is_admin=current_user.is_admin(),
    )
    
    # Filter unpublished domains and group by category
    unpublished_domains = [d for d in domains if not d.get("is_published", False)]
    
    # Group by category
    categories_dict = {}
    for domain in unpublished_domains:
        category_name = domain.get("category", {}).get("name", "Unknown")
        if category_name not in categories_dict:
            categories_dict[category_name] = []
        
        categories_dict[category_name].append(
            {
                "name": domain.get("name"),
                "description": domain.get("description"),
                "files": domain.get("files", []),
                "subadmins": domain.get("subadmins", []),
                "is_private": domain.get("is_private", False),
            }
        )
    
    # Convert to list format
    result = []
    for category_name, domain_list in categories_dict.items():
        result.append({
            "category": category_name,
            "domains": domain_list
        })
    
    return make_json_serializable(result)


@router.post("/domains")
async def create_domain_with_files(
    name: str = Form(...),
    description: str = Form(None),
    category: str = Form(...),
    custom_prompt: str = Form(None),
    welcome_prompt: str = Form(None),
    files: List[UploadFile] = File(default=[]),
    current_user: User = Depends(admin_required)
):
    """Create a new SOP domain with optional files (admin only)."""
    domain_service = get_domain_service()
    try:
        # ensure category exists, create if it doesn't
        category_service = get_category_service()
        category_created = False
        if not await category_service.ensure_exists(category):
            await category_service.create_category(category)
            category_created = True
        
        # Create the domain
        doc = await domain_service.create_domain(name, description, category, custom_prompt, welcome_prompt)
        
        # Handle file uploads if provided - store in SOP service as unpublished
        saved_files = []
        if files:
            # Send files to SOP service as unpublished
            multipart_files = []
            for f in files:
                filename = _safe_filename(f.filename)
                content = await f.read()
                multipart_files.append(("files", (filename, content, "application/octet-stream")))
                await domain_service.repository.add_file(name, FileSchema(filename=filename).dict())
                saved_files.append(filename)
            
            # Send to SOP service for unpublished storage
            data = {"domain": name, "unpublished": "true"}
            async with httpx.AsyncClient(timeout=6000) as client:
                response = await client.post(f"{sop_compendium_url}/upload-unpublished", data=data, files=multipart_files)
                response.raise_for_status()
        
        message = "Domain created successfully"
        if category_created:
            message += f" (category '{category}' was created automatically)"
        
        return make_json_serializable({
            "message": message, 
            "domain": doc,
            "files_uploaded": saved_files,
            "category_created": category_created
        })
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class CategoryRequest(BaseModel):
    name: str
class CategoryUpdateRequest(BaseModel):
    name: str
    new_name: str


class DomainPrivacyRequest(BaseModel):
    domain: str
    is_private: bool
    whitelisted_users: Optional[List[str]] = None


class WhitelistUserRequest(BaseModel):
    domain: str
    user_id: str


@router.put("/categories")
async def update_category(
    data: CategoryUpdateRequest,
    current_user: User = Depends(admin_required)
):
    """Update a category name (admin only)."""
    category_service = get_category_service()
    try:
        updated = await category_service.update_category(data.name, data.new_name)
        if not updated:
            raise HTTPException(status_code=404, detail="Category not found or unchanged")
        return make_json_serializable({"message": "Category updated", "name": data.name, "new_name": data.new_name})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


class DomainUpdateRequest(BaseModel):
    name: str
    description: str | None = None
    category: str | None = None
    new_name: str | None = None
    custom_prompt: str | None = None
    welcome_prompt: str | None = None

@router.put("/domains")
async def update_domain(
    data: DomainUpdateRequest,
    current_user: User = Depends(admin_required)
):
    """Update a domain's description/category (admin only)."""
    domain_service = get_domain_service()
    try:
        await _ensure_domain_exists(data.name)
        if data.category is not None:
            # Match create behavior: auto-create category if it doesn't exist
            category_service = get_category_service()
            category_name = (data.category or "").strip()
            if not category_name:
                raise HTTPException(status_code=400, detail="Category cannot be empty")
            if not await category_service.ensure_exists(category_name):
                await category_service.create_category(category_name)
            data.category = category_name
        # If renaming, rename SOP storage first to avoid breaking file paths
        if data.new_name is not None and data.new_name.strip() and data.new_name.strip() != data.name:
            old_name = data.name
            new_name = data.new_name.strip()
            # Validate new name doesn't exist (old already checked above)
            if await domain_service.repository.get_by_name(new_name):
                raise HTTPException(status_code=400, detail="Domain with new name already exists")
            async with httpx.AsyncClient(timeout=6000) as client:
                resp = await client.post(
                    f"{sop_compendium_url}/rename-domain",
                    data={"old_domain": old_name, "new_domain": new_name},
                )
                resp.raise_for_status()
            # Rename backend-local unpublished folder if present
            try:
                base = os.path.abspath(os.path.join(os.getcwd(), "unpublished"))
                old_dir = os.path.join(base, old_name)
                new_dir = os.path.join(base, new_name)
                if os.path.exists(old_dir) and not os.path.exists(new_dir):
                    os.makedirs(os.path.dirname(new_dir), exist_ok=True)
                    shutil.move(old_dir, new_dir)
            except Exception:
                # Best-effort only; storage is managed primarily by SOP service
                pass
        updated = await domain_service.update_domain(data.name, data.description, data.category, data.new_name, data.custom_prompt, data.welcome_prompt)
        if not updated:
            return make_json_serializable({
                "message": "Domain unchanged",
                "name": data.new_name or data.name,
                "unchanged": True,
            })
        return make_json_serializable({"message": "Domain updated", "name": data.new_name or data.name})
    except ValueError as e:
        if "No fields to update" in str(e):
            return make_json_serializable({
                "message": "Domain unchanged",
                "name": data.name,
                "unchanged": True,
            })
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/domains/privacy")
async def set_domain_privacy(
    data: DomainPrivacyRequest,
    current_user: User = Depends(admin_required),
):
    """Set privacy status for a domain (admin only)."""
    await _ensure_domain_exists(data.domain)

    try:
        domain_service = get_domain_service()
        updated = await domain_service.set_domain_privacy(
            data.domain,
            data.is_private,
            data.whitelisted_users,
        )

        if not updated:
            return make_json_serializable(
                {
                    "message": f"Privacy settings unchanged for {data.domain}",
                    "domain": data.domain,
                    "is_private": data.is_private,
                    "whitelisted_users_count": len(data.whitelisted_users)
                    if data.whitelisted_users
                    else 0,
                    "unchanged": True,
                }
            )

        return make_json_serializable(
            {
                "message": f"Privacy settings updated for {data.domain}",
                "domain": data.domain,
                "is_private": data.is_private,
                "whitelisted_users_count": len(data.whitelisted_users)
                if data.whitelisted_users
                else 0,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to set privacy: {str(e)}")


@router.post("/domains/whitelist/add")
async def add_whitelisted_user(
    data: WhitelistUserRequest,
    current_user: User = Depends(get_current_active_user),
):
    """Add a user to domain whitelist (admin or domain subadmin)."""
    await _ensure_domain_exists(data.domain)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(data.domain)
            if str(current_user.id) not in (subadmins or []):
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to manage the whitelist for this domain",
                )
        existing_whitelist = await domain_service.repository.get_whitelisted_users(data.domain)
        if data.user_id in existing_whitelist:
            return make_json_serializable(
                {
                    "message": f"User {data.user_id} is already whitelisted for {data.domain}",
                    "domain": data.domain,
                    "user_id": data.user_id,
                    "already_whitelisted": True,
                }
            )

        updated = await domain_service.add_whitelisted_user(data.domain, data.user_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to add user to whitelist")

        return make_json_serializable(
            {
                "message": f"User {data.user_id} added to whitelist for {data.domain}",
                "domain": data.domain,
                "user_id": data.user_id,
                "already_whitelisted": False,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to add whitelisted user: {str(e)}")


@router.post("/domains/whitelist/remove")
async def remove_whitelisted_user(
    data: WhitelistUserRequest,
    current_user: User = Depends(get_current_active_user),
):
    """Remove a user from domain whitelist (admin or domain subadmin)."""
    await _ensure_domain_exists(data.domain)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(data.domain)
            if str(current_user.id) not in (subadmins or []):
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to manage the whitelist for this domain",
                )
        existing_whitelist = await domain_service.repository.get_whitelisted_users(data.domain)
        if data.user_id not in existing_whitelist:
            return make_json_serializable(
                {
                    "message": f"User {data.user_id} is not in whitelist for {data.domain}",
                    "domain": data.domain,
                    "user_id": data.user_id,
                    "already_removed": True,
                }
            )

        updated = await domain_service.remove_whitelisted_user(data.domain, data.user_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to remove user from whitelist")

        return make_json_serializable(
            {
                "message": f"User {data.user_id} removed from whitelist for {data.domain}",
                "domain": data.domain,
                "user_id": data.user_id,
                "already_removed": False,
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Failed to remove whitelisted user: {str(e)}"
        )


@router.get("/domains/{domain_name}/whitelist")
async def list_whitelisted_users(
    domain_name: str,
    current_user: User = Depends(get_current_active_user),
):
    """List all whitelisted users for a specific domain (admin or domain subadmin)."""
    await _ensure_domain_exists(domain_name)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(domain_name)
            if str(current_user.id) not in (subadmins or []):
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to view the whitelist for this domain",
                )
        whitelist = await domain_service.repository.get_whitelisted_users(domain_name)
        return make_json_serializable({"domain": domain_name, "whitelisted_users": whitelist})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get whitelist: {str(e)}")


@router.post("/categories")
async def create_category(
    data: CategoryRequest,
    current_user: User = Depends(admin_required)
):
    """Create a new SOP category (admin only)."""
    category_service = get_category_service()
    try:
        doc = await category_service.create_category(data.name)
        return make_json_serializable({"message": "Category created", "category": doc})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/categories/delete")
async def delete_category(
    name: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Delete an existing SOP category (admin only)."""
    category_service = get_category_service()
    deleted = await category_service.delete_category(name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Category not found or already deleted")
    return make_json_serializable({"message": "Category deleted", "name": name})


@router.post("/domains/delete")
async def delete_domain(
    name: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Delete an existing SOP domain (admin only)."""
    domain_service = get_domain_service()
    
    # First delete from database
    deleted = await domain_service.delete_domain(name)
    if not deleted:
        raise HTTPException(status_code=404, detail="Domain not found or already deleted")
    
    # Then delete from SOP service (documents, unpublished, db folders)
    try:
        data = {"domain": name}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/delete-domain", data=data)
            response.raise_for_status()
            result = response.json()
        
        return make_json_serializable({
            "message": "Domain deleted successfully", 
            "name": name,
            "sop_cleanup": result
        })
    except Exception as e:
        # Domain was deleted from DB but SOP cleanup failed
        # Log the error but don't fail the request since DB deletion succeeded
        print(f"Warning: SOP cleanup failed for domain '{name}': {str(e)}")
        return make_json_serializable({
            "message": "Domain deleted from database", 
            "name": name,
            "warning": f"SOP cleanup failed: {str(e)}"
        })


@router.post("/domains/files/upload")
async def add_unpublished_files(
    domain: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user)
):
    """Add files to unpublished storage and record filenames in DB (admin or subadmin)."""
    await _ensure_domain_exists(domain)
    
    domain_service = get_domain_service()
    
    # Check if domain is currently being published - block if so
    domain_doc = await domain_service.repository.get_by_name(domain)
    if domain_doc and domain_doc.get("is_publishing", False):
        raise HTTPException(
            status_code=423, 
            detail="Domain is currently being published. Please wait for the publish to complete and try again."
        )
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            raise HTTPException(status_code=403, detail="You are not authorized to upload files to this domain")
    
    try:
        domain_service = get_domain_service()
        saved: List[str] = []
        filenames_to_add: List[str] = []
        
        # Prepare files for SOP service
        multipart_files = []
        for f in files:
            filename = _safe_filename(f.filename)
            content = await f.read()
            if len(content) == 0:
                raise HTTPException(status_code=400, detail=f"File '{filename}' is empty")
            multipart_files.append(("files", (filename, content, "application/octet-stream")))
            filenames_to_add.append(filename)
        
        # Send to SOP service for unpublished storage FIRST
        data = {"domain": domain, "unpublished": "true"}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/upload-unpublished", data=data, files=multipart_files)
            response.raise_for_status()
        
        # Only add files to DB AFTER successful upload to SOP service
        for filename in filenames_to_add:
            await domain_service.repository.add_file(domain, FileSchema(filename=filename).dict())
            saved.append(filename)
        
        return {"message": "Files saved to unpublished storage", "filenames": saved}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Saving unpublished files failed: {str(e)}")


@router.post("/domains/files/upload-published")
async def add_published_files(
    domain: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user)
):
    """Add files directly to published domain storage and ingest into SOP system (admin or subadmin)."""
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            raise HTTPException(status_code=403, detail="You are not authorized to upload files to this domain")
    
    try:
        domain_service = get_domain_service()
        saved: List[str] = []
        filenames_to_add: List[str] = []
        
        # Prepare files for SOP service
        multipart_files = []
        for f in files:
            filename = _safe_filename(f.filename)
            content = await f.read()
            if len(content) == 0:
                raise HTTPException(status_code=400, detail=f"File '{filename}' is empty")
            multipart_files.append(("files", (filename, content, "application/octet-stream")))
            filenames_to_add.append(filename)
        
        # Send to SOP service for direct published storage and ingestion FIRST
        data = {"domain": domain}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/upload", data=data, files=multipart_files)
            if response.status_code != 200:
                error_detail = "Unknown error"
                try:
                    error_detail = response.json().get("detail", response.text)
                except Exception:
                    error_detail = response.text or "Service returned an error"
                raise HTTPException(status_code=response.status_code, detail=f"File processing failed: {error_detail}")
            result = response.json()
        
        if result.get("status") != "uploaded":
            raise HTTPException(status_code=500, detail="File upload failed on remote service")
        
        # Only add files to DB AFTER successful ingestion
        for filename in filenames_to_add:
            await domain_service.repository.add_file(domain, FileSchema(filename=filename).dict())
            saved.append(filename)
        
        # Update domain with summary and questions if available
        if "summary" in result and "suggested_questions" in result:
            await domain_service.update_summary_and_questions(
                domain, 
                result["summary"], 
                result["suggested_questions"]
            )

        return {
            "message": "Files uploaded and ingested into published domain", 
            "filenames": saved,
            "sop_result": result
        }
    except HTTPException:
        raise
    except httpx.HTTPStatusError as e:
        raise HTTPException(status_code=502, detail=f"File processing service error: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Uploading published files failed: {str(e)}")


@router.post("/domains/files/remove")
async def remove_unpublished_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Remove a file from unpublished storage and DB list (admin or subadmin)."""
    await _ensure_domain_exists(domain)
    
    domain_service = get_domain_service()
    
    # Check if domain is currently being published - block if so
    domain_doc = await domain_service.repository.get_by_name(domain)
    if domain_doc and domain_doc.get("is_publishing", False):
        raise HTTPException(
            status_code=423, 
            detail="Domain is currently being published. Please wait for the publish to complete and try again."
        )
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            raise HTTPException(status_code=403, detail="You are not authorized to delete files from this domain")
    
    try:
        safe_name = _safe_filename(filename)
        
        # Call SOP service to remove unpublished file
        data = {"domain": domain, "filename": safe_name, "unpublished": "true"}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/delete-unpublished", data=data)
            response.raise_for_status()
        
        # Remove from database
        domain_service = get_domain_service()
        await domain_service.repository.remove_file(domain, safe_name)
        return {"message": "Unpublished file removed", "filename": safe_name}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Removing unpublished file failed: {str(e)}")


@router.post("/domains/publish")
async def publish_domain_files(
    domain: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Publish all unpublished files for a domain by forwarding them to SOP service (admin only)."""
    await _ensure_domain_exists(domain)
    domain_service = get_domain_service()
    
    # Set publishing lock to prevent file operations during publish
    await domain_service.mark_as_publishing(domain)
    
    try:
        # Call SOP service to publish unpublished files
        data = {"domain": domain}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/publish", data=data)
            response.raise_for_status()
            result = response.json()
        
        if result.get("status") != "published":
            raise HTTPException(status_code=500, detail="Publishing failed on remote service")

        # Mark domain as published (this also clears is_publishing flag)
        await domain_service.mark_as_published(domain)
        
        # Update domain with summary and questions if available
        if "summary" in result and "suggested_questions" in result:
            await domain_service.update_summary_and_questions(
                domain, 
                result["summary"], 
                result["suggested_questions"]
            )

        return {
            "message": "Domain files published", 
            "filenames": result.get("filenames", []),
            "deleted": result.get("deleted", [])
        }
    except Exception as e:
        # Clear publishing lock on failure
        await domain_service.clear_publishing(domain)
        raise HTTPException(status_code=500, detail=f"Publish failed: {str(e)}")


@router.get("/domains/{domain_name}/pending-changes")
async def get_domain_pending_changes(
    domain_name: str,
    current_user: User = Depends(admin_required)
):
    """Get pending file changes for admin review before publishing (admin only)."""
    await _ensure_domain_exists(domain_name)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{sop_compendium_url}/pending-changes", data={"domain": domain_name})
            response.raise_for_status()
            return make_json_serializable(response.json())
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get pending changes: {str(e)}")

# @router.post("/{domain}/upload")
# async def upload(
#     domain: str,
#     files: List[UploadFile] = File(...),
#     current_user: User = Depends(admin_required)
# ):
#     """Upload files to SOP compendium service (admin only)."""
#     try:
#         await _ensure_domain_exists(domain)
#         multipart_files = []
#         for file in files:
#             file_bytes = await file.read()
#             multipart_files.append(
#                 ("files", (file.filename, file_bytes, file.content_type))
#             )
#         data = {
#             "domain": domain
#         }
#         async with httpx.AsyncClient(timeout=60) as client:
#             response = await client.post(f"{sop_compendium_url}/upload", data=data, files=multipart_files)
#             response.raise_for_status()
#             result = response.json()
#         if result.get("status") != "uploaded":
#             raise HTTPException(status_code=500, detail="File upload failed on remote service")
#         # persist file list against domain
#         domain_service = get_domain_service()
#         for fname in result.get("filenames", []):
#             await domain_service.repository.add_file(domain, FileSchema(filename=fname).dict())
#         return {"message": "File uploaded and added to domain", "filenames": result.get("filenames", [])}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Upload & attach failed: {str(e)}")
    
@router.post("/chats/{chat_id}/query")
async def query(
    chat_id: str,
    data: QueryRequest,
    current_user: User = Depends(get_current_active_user),
):
    """
    Query SOP documents and add result to chat history.
    Supports single or multiple domains.
    """

    service = get_sop_chat_service()
    chat = await service.get_chat_by_id(chat_id)

    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")

    if chat["user_id"] != str(current_user.id):
        raise HTTPException(
            status_code=403,
            detail="Not authorized to modify this chat",
        )

    try:
        # Check if this is a multi-domain query (comma-separated)
        is_multi_domain = "," in data.domain
        domains_list = []

        if is_multi_domain:
            # Parse comma-separated domains
            domains_list = [
                d.strip() for d in data.domain.split(",") if d.strip()
            ]

            if len(domains_list) < 2:
                raise HTTPException(
                    status_code=400,
                    detail="Multi-domain query requires at least 2 domains",
                )

            # Validate each domain exists
            domain_service = get_domain_service()
            for domain in domains_list:
                exists = await domain_service.ensure_exists(domain)
                if not exists:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Domain '{domain}' not found",
                    )
        else:
            # Single domain query - use existing validation
            await _ensure_domain_exists(data.domain)
            domains_list = [data.domain]

        request_data = data.model_dump()

        # Inject summary from MongoDB for RAG context (hybrid retrieval)
        if not is_multi_domain:
            try:
                domain_service = get_domain_service()
                domain_data = await domain_service.repository.get_by_name(data.domain)
                
                if domain_data:
                    # Handle if domain_data is Pydantic model
                    if isinstance(domain_data, dict) and domain_data.get("welcome_prompt"):
                         request_data["summary"] = domain_data["welcome_prompt"]
                    # Fallback if it somehow is an object (though repo returns dict)
                    elif hasattr(domain_data, "welcome_prompt") and domain_data.welcome_prompt:
                        request_data["summary"] = domain_data.welcome_prompt

            except Exception as e:
                print(f"Warning: Could not fetch summary (welcome_prompt) from DB for injection: {e}")

        request_data["user_id"] = str(current_user.id)
        request_data["session_id"] = chat_id

        # Forward query to SOP compendium service (handles multi-domain internally)
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(
                f"{sop_compendium_url}/query/",
                json=request_data,
            )
            response.raise_for_status()
            result = response.json()

        # Create domain document for history storage
        # For multi-domain, use comma-separated name; for single, use domain name
        domain_name = data.domain  # Keep original format
        category_name = data.category or ""

        # If category is also comma-separated, use it as-is;
        # otherwise use first domain's category
        if is_multi_domain and category_name and "," in category_name:
            # Multi-category query - use as-is
            pass
        elif is_multi_domain and not category_name:
            # Multi-domain but no category specified - try to get from first domain
            domain_service = get_domain_service()
            first_domain_data = await domain_service.repository.get_by_name(
                domains_list[0]
            )

            if first_domain_data and first_domain_data.get("category"):
                category_name = first_domain_data["category"].get("name", "")

        domain_doc = Domain(
            name=domain_name,
            description=(
                f"Multi-domain query: {', '.join(domains_list)}"
                if is_multi_domain
                else None
            ),
            category=Category(name=category_name),
            files=[],
        )

        query_history = Query(
            query=result["query"],
            answer=result["answer"],
            context=result.get("context", []),
            domain=domain_doc,
            category=domain_doc.category,
        )

        await service.add_query_to_chat(chat_id, query_history)

        return {
            "message": "Query completed and added to chat",
            "result": result,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Query & add failed: {str(e)}",
        )

@router.post("/domains/files/delete")
async def delete_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a file from SOP compendium service (admin or subadmin)."""
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            raise HTTPException(status_code=403, detail="You are not authorized to delete files from this domain")
    
    try:
        data = {"domain": domain, "filename": filename}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/delete", data=data)
            response.raise_for_status()
            # remove file from domain
            domain_service = get_domain_service()
            await domain_service.repository.remove_file(domain, filename)
            return response.json()
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@router.post("/domains/files/download")
async def download_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Download a file from a domain (admin only)."""
    try:
        await _ensure_domain_exists(domain)
        
        # Check if file exists in domain's files list
        domain_service = get_domain_service()
        domain_data = await domain_service.repository.get_by_name(domain)
        if not domain_data:
            raise HTTPException(status_code=404, detail="Domain not found")
        
        # Check if file is in the domain's files list
        files = domain_data.get("files", [])
        file_exists = any(f.get("filename") == filename for f in files)
        if not file_exists:
            raise HTTPException(status_code=404, detail="File not found in domain")
        
        # Call SOP service to download the file
        data = {"domain": domain, "filename": filename}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/download", data=data)
            response.raise_for_status()
            
            # Return the file content as a streaming response
            return StreamingResponse(
                iter([response.content]),
                media_type='application/octet-stream',
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


@router.post("/domains/files/download-all")
async def download_all_files(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Download all files from a domain as a ZIP archive (admin or subadmin).
    
    Uses true streaming to handle large files (5GB+) without loading into memory.
    """
    try:
        await _ensure_domain_exists(domain)
        
        # Check if user is admin or subadmin of this domain
        if not current_user.is_admin():
            domain_service = get_domain_service()
            subadmins = await domain_service.repository.get_subadmins(domain)
            if str(current_user.id) not in subadmins:
                raise HTTPException(status_code=403, detail="You are not authorized to download files from this domain")
        
        # Call SOP service to download all files as ZIP with true streaming
        zip_filename = f"{domain}_files.zip"
        
        async def stream_zip():
            """Stream ZIP from sop_compendium service in chunks."""
            data = {"domain": domain}
            async with httpx.AsyncClient(timeout=httpx.Timeout(1800.0, connect=30.0)) as client:
                async with client.stream("POST", f"{sop_compendium_url}/download-all", data=data) as response:
                    response.raise_for_status()
                    async for chunk in response.aiter_bytes(chunk_size=1024 * 1024):  # 1MB chunks
                        yield chunk
        
        return StreamingResponse(
            stream_zip(),
            media_type='application/zip',
            headers={
                "Content-Disposition": f"attachment; filename=\"{zip_filename}\""
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download all failed: {str(e)}")


# @router.post("/preview")
# async def forward_preview(
#     filename: str = Form(...),
#     chat_id: str = Form(...),
#     current_user: User = Depends(get_current_active_user)
# ):
#     """Preview an SOP document file as PDF."""
#     try:
#         async with httpx.AsyncClient() as client:
#             response = await client.post(
#                 f"{sop_compendium_url}/preview/",
#                 data={"filename": filename, "user_id": current_user.id, "session_id":chat_id}
#             )
#         response.raise_for_status()
#         user_id = str(current_user.id)
#         pdf_filename = filename.rsplit(".", 1)[0] + ".pdf"
#         pdf_path = f"/host_temp/{user_id}/{chat_id}/{pdf_filename}"
#         delete_file_task.delay(pdf_path)
#         return StreamingResponse(
#             content=response.aiter_bytes(),
#             media_type=response.headers.get("content-type", "application/pdf"),
#             headers={
#                 "Content-Disposition": response.headers.get("content-disposition", f'inline; filename="{pdf_filename}"')
#             },
#             status_code=response.status_code,
#         )
#     except httpx.RequestError:
#         raise HTTPException(status_code=502, detail="AI Doc Query service is unreachable")
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")
    
@router.get("/chats")
async def list_chats(
    domain: Optional[str] = None,
    current_user: User = Depends(get_current_active_user),
):
    """List SOP chats for the current user, optionally filtered by bot/domain name."""
    service = get_sop_chat_service()
    chats = await service.list_user_chats(current_user.id, domain=domain)
    return make_json_serializable(chats)

# @router.get("/{chat_id}")
# async def read_chat(chat_id: str, current_user: User = Depends(get_current_active_user)):
#     """Get a specific SOP chat by ID."""
#     service = get_sop_chat_service()
#     chat = await service.get_chat_by_id(chat_id)
#     if not chat:
#         raise HTTPException(status_code=404, detail="Chat not found")
#     if chat["user_id"] != str(current_user.id):
#         raise HTTPException(status_code=403, detail="Not authorized to view this chat")
#     return make_json_serializable(chat)

@router.post("/chats/create")
async def create_new_chat(
    chat_id: str = Form(None),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new SOP chat session."""
    service = get_sop_chat_service()
    
    if chat_id!="":
        existing_chat = await service.get_chat_by_id(chat_id)
        if existing_chat:

            # if existing_chat["user_id"] != str(current_user.id):
            #     raise HTTPException(status_code=403, detail="Not authorized to access this chat")
            await service.delete_empty_chat(chat_id)

    new_chat_id = await service.create_chat(str(current_user.id))
    return {"chat_id": new_chat_id}


@router.post("/domains/summary")
async def get_domain_summary(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Get summary and suggested questions for a specific domain."""
    await _ensure_domain_exists(domain)
    try:
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/domain/summary", data={"domain": domain})
            response.raise_for_status()
            result = response.json()
        
        return make_json_serializable(result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get domain summary: {str(e)}")

# @router.delete("/clear-history")
# async def clear_chat_history(current_user: User = Depends(get_current_active_user)):
#     """Clear all SOP chat history for the current user."""
#     try:
#         service = get_sop_chat_service()
#         deleted_count = await service.delete_all_user_chats(str(current_user.id))
#         return {"message": f"{deleted_count} chat(s) deleted."}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Failed to clear chat history: {str(e)}")


class SubadminRequest(BaseModel):
    domain: str
    user_id: str


@router.post("/domains/subadmins/assign")
async def assign_subadmin(
    data: SubadminRequest,
    current_user: User = Depends(admin_required)
):
    """Assign a user as subadmin to a domain (admin only)."""
    await _ensure_domain_exists(data.domain)
    try:
        domain_service = get_domain_service()
        # Make this endpoint idempotent: assigning an already-assigned subadmin is a no-op (200).
        existing_subadmins = await domain_service.repository.get_subadmins(data.domain)
        if data.user_id in (existing_subadmins or []):
            return make_json_serializable({
                "message": f"User {data.user_id} is already a subadmin of {data.domain}",
                "domain": data.domain,
                "user_id": data.user_id,
                "already_assigned": True,
            })

        updated = await domain_service.repository.add_subadmin(data.domain, data.user_id)
        if not updated:
            # Domain existence already checked; treat this as an unexpected update failure.
            raise HTTPException(status_code=500, detail="Failed to assign subadmin")
        return make_json_serializable({
            "message": f"User {data.user_id} assigned as subadmin to {data.domain}",
            "domain": data.domain,
            "user_id": data.user_id,
            "already_assigned": False,
        })
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to assign subadmin: {str(e)}")


@router.post("/domains/subadmins/remove")
async def remove_subadmin(
    data: SubadminRequest,
    current_user: User = Depends(admin_required)
):
    """Remove a user from subadmins of a domain (admin only)."""
    await _ensure_domain_exists(data.domain)
    try:
        domain_service = get_domain_service()
        # Idempotent: removing a non-assigned user is a no-op (200).
        existing_subadmins = await domain_service.repository.get_subadmins(data.domain)
        if data.user_id not in (existing_subadmins or []):
            return make_json_serializable({
                "message": f"User {data.user_id} is not a subadmin of {data.domain}",
                "domain": data.domain,
                "user_id": data.user_id,
                "already_removed": True,
            })

        updated = await domain_service.repository.remove_subadmin(data.domain, data.user_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to remove subadmin")
        return make_json_serializable({
            "message": f"User {data.user_id} removed from subadmins of {data.domain}",
            "domain": data.domain,
            "user_id": data.user_id,
            "already_removed": False,
        })
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to remove subadmin: {str(e)}")


@router.get("/domains/{domain_name}/subadmins")
async def list_domain_subadmins(
    domain_name: str,
    current_user: User = Depends(admin_required)
):
    """List all subadmins for a specific domain (admin only)."""
    await _ensure_domain_exists(domain_name)
    try:
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain_name)
        return make_json_serializable({"domain": domain_name, "subadmins": subadmins})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get subadmins: {str(e)}")


@router.get("/domains/my-domains")
async def get_my_domains(current_user: User = Depends(get_current_active_user)):
    """Get domains where the current user is assigned as subadmin."""
    try:
        domain_service = get_domain_service()
        all_domains = await domain_service.list_domains()
        
        # Filter domains where current user is a subadmin
        my_domains = [
            domain for domain in all_domains 
            if str(current_user.id) in domain.get("subadmins", [])
        ]
        
        return make_json_serializable({"domains": my_domains})
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get domains: {str(e)}")
        
class FeedbackUpdateRequest(BaseModel):
    """Request model for updating feedback value."""
    query_id: str
    feedback: int  # 1 for like, -1 for dislike, 0 for neutral


@router.post("/feedback/update")
async def update_feedback(
    data: FeedbackUpdateRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """Update feedback value (like/dislike) for a query."""
    try:
        if data.feedback not in [1, -1, 0]:
            raise HTTPException(status_code=400, detail="Feedback must be 1 (like), -1 (dislike), or 0 (neutral)")
        
        feedback_service = get_sop_feedback_service(db)
        result = await feedback_service.update_feedback(data.query_id, data.feedback)
        
        if not result:
            raise HTTPException(status_code=404, detail="Feedback entry not found")
        
        return {"message": "Feedback updated", "feedback": result}
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to update feedback: {str(e)}")


@router.get("/feedback/detail/{query_id}")
async def get_feedback_detail(
    query_id: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db)
):
    """Get detailed feedback including query expansions (for analytics/debugging)."""
    try:
        feedback_service = get_sop_feedback_service(db)
        feedback = await feedback_service.get_feedback_with_expansions(query_id)
        if not feedback:
            raise HTTPException(status_code=404, detail="Feedback not found")
        return feedback
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get feedback detail: {str(e)}")