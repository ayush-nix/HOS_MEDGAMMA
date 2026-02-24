from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, Request, Response
from pydantic import BaseModel
import httpx
import os
import shutil
import logging
import time
from http import HTTPStatus
from fastapi.routing import APIRoute
from jose import jwt, JWTError
from api.v1.auth.dependencies import get_current_active_user, admin_required
from api.v1.auth.models import User
from core.config import settings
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
logger = logging.getLogger(__name__)


class AccessLogRoute(APIRoute):
    """Emit access-log style lines for each request hitting this router."""

    def get_route_handler(self):
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            user_id = "-"
            # Prefer explicit request state if any middleware/dependency sets it.
            if hasattr(request.state, "user_id") and request.state.user_id:
                user_id = str(request.state.user_id)
            else:
                # Decode auth cookie to map access log lines to authenticated user.
                token = request.cookies.get("access_token")
                if token:
                    try:
                        payload = jwt.decode(
                            token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM]
                        )
                        user_id = str(payload.get("sub") or "-")
                    except JWTError:
                        user_id = "-"
                elif request.headers.get("x-user-id"):
                    user_id = request.headers.get("x-user-id", "-")

            start = time.perf_counter()
            status_code = 500
            try:
                response: Response = await original_route_handler(request)
                status_code = response.status_code
                return response
            except HTTPException as exc:
                status_code = exc.status_code
                raise
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000
                http_version = request.scope.get("http_version", "1.1")
                reason = HTTPStatus(status_code).phrase if status_code in HTTPStatus._value2member_map_ else ""
                logger.info(
                    'user_id=%s - "%s %s HTTP/%s" %s %s | %.2fms',
                    user_id,
                    request.method,
                    request.url.path,
                    http_version,
                    status_code,
                    reason,
                    elapsed_ms,
                )

        return custom_route_handler


router = APIRouter(route_class=AccessLogRoute)

sop_compendium_url = os.getenv("SOP_COMPENDIUM_URL", "http://sop_compendium:8009")

LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000")

async def log_request(user_id: str, service_name: str, request_data: dict, response_data: dict):
    logger.debug("Sending log payload to logger service", extra={"service_name": service_name, "user_id": user_id})
    async with httpx.AsyncClient(timeout=10) as client:
        try:
            await client.post(LOGGER_URL, json={
                "user_id": user_id,
                "service_name": service_name,
                "request": request_data,
                "response": response_data,
            })
            logger.debug("Log payload sent successfully", extra={"service_name": service_name, "user_id": user_id})
        except Exception as e:
            logger.warning("Failed to send request log to logger service", extra={"service_name": service_name, "user_id": user_id, "error": str(e)})

async def _ensure_domain_exists(domain: str):
    logger.debug("Validating domain existence", extra={"domain": domain})
    domain_service = get_domain_service()
    exists = await domain_service.ensure_exists(domain)
    if not exists:
        logger.warning("Domain validation failed; domain not found", extra={"domain": domain})
        raise HTTPException(status_code=404, detail="Domain not found")
    logger.debug("Domain validation successful", extra={"domain": domain})


def _get_unpublished_dir(domain: str) -> str:
    logger.debug("Resolving unpublished directory", extra={"domain": domain})
    base = os.path.abspath(os.path.join(os.getcwd(), "unpublished"))
    path = os.path.join(base, domain)
    os.makedirs(path, exist_ok=True)
    logger.debug("Unpublished directory ready", extra={"domain": domain, "path": path})
    return path


def _safe_filename(name: str) -> str:
    safe_name = os.path.basename(name)
    logger.debug("Sanitized filename", extra={"original": name, "safe": safe_name})
    return safe_name


@router.get("/domains/details/{domain_name}")
async def get_domain_details(
    domain_name: str,
    current_user: User = Depends(admin_required),
):
    """Get full domain details from MongoDB (admin only)."""
    logger.info("Get domain details requested", extra={"domain": domain_name, "user_id": str(current_user.id)})
    domain_service = get_domain_service()
    domain = await domain_service.repository.get_by_name(domain_name)
    if not domain:
        logger.warning("Get domain details failed; domain not found", extra={"domain": domain_name})
        raise HTTPException(status_code=404, detail="Domain not found")
    logger.info("Get domain details completed", extra={"domain": domain_name})
    return make_json_serializable(domain)

@router.post("/domains/unpublish")
async def unpublish_domain_files(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Unpublish published files for a domain (admin or assigned subadmin)."""
    logger.info("Unpublish domain requested", extra={"domain": domain, "user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            logger.warning("Unpublish domain forbidden for user", extra={"domain": domain, "user_id": str(current_user.id)})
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
        logger.info("Unpublish domain completed", extra={"domain": domain, "filenames_count": len(result.get("filenames", []))})
        return {"message": "Domain files unpublished. Vector DB preserved for incremental updates.", "filenames": result.get("filenames", [])}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unpublish domain failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Unpublish failed: {str(e)}")


@router.get("/domains/published")
async def list_published_domains(current_user: User = Depends(get_current_active_user)):
    """List published domains grouped by category with privacy filtering."""
    logger.info("List published domains requested", extra={"user_id": str(current_user.id), "is_admin": current_user.is_admin()})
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
    
    logger.info("List published domains completed", extra={"user_id": str(current_user.id), "categories_count": len(result), "domains_count": len(published_domains)})
    return make_json_serializable(result)


@router.get("/domains/unpublished")
async def list_unpublished_domains(current_user: User = Depends(get_current_active_user)):
    """List unpublished domains grouped by category with privacy filtering."""
    logger.info("List unpublished domains requested", extra={"user_id": str(current_user.id), "is_admin": current_user.is_admin()})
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
    
    logger.info("List unpublished domains completed", extra={"user_id": str(current_user.id), "categories_count": len(result), "domains_count": len(unpublished_domains)})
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
    logger.info("Create domain requested", extra={"domain": name, "category": category, "files_count": len(files), "user_id": str(current_user.id)})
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
        
        logger.info("Create domain completed", extra={"domain": name, "files_uploaded_count": len(saved_files), "category_created": category_created})
        return make_json_serializable({
            "message": message, 
            "domain": doc,
            "files_uploaded": saved_files,
            "category_created": category_created
        })
    except ValueError as e:
        logger.warning("Create domain validation failed", extra={"domain": name, "error": str(e)})
        raise HTTPException(status_code=400, detail=str(e))


class DomainPrivacyRequest(BaseModel):
    domain: str
    is_private: bool
    whitelisted_users: Optional[List[str]] = None


class WhitelistUserRequest(BaseModel):
    domain: str
    user_id: str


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
    logger.info("Update domain requested", extra={"domain": data.name, "new_name": data.new_name, "user_id": str(current_user.id)})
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
    logger.info("Set domain privacy requested", extra={"domain": data.domain, "is_private": data.is_private, "user_id": str(current_user.id)})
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

        logger.info("Set domain privacy completed", extra={"domain": data.domain, "is_private": data.is_private, "whitelist_count": len(data.whitelisted_users) if data.whitelisted_users else 0})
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
        logger.exception("Set domain privacy failed", extra={"domain": data.domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to set privacy: {str(e)}")


@router.post("/domains/whitelist/add")
async def add_whitelisted_user(
    data: WhitelistUserRequest,
    current_user: User = Depends(get_current_active_user),
):
    """Add a user to domain whitelist (admin or domain subadmin)."""
    logger.info("Add whitelisted user requested", extra={"domain": data.domain, "target_user_id": data.user_id, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(data.domain)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(data.domain)
            if str(current_user.id) not in (subadmins or []):
                logger.warning("Add whitelisted user forbidden", extra={"domain": data.domain, "actor_user_id": str(current_user.id)})
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to manage the whitelist for this domain",
                )
        existing_whitelist = await domain_service.repository.get_whitelisted_users(data.domain)
        if data.user_id in existing_whitelist:
            logger.info("Add whitelisted user noop; already present", extra={"domain": data.domain, "target_user_id": data.user_id})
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

        logger.info("Add whitelisted user completed", extra={"domain": data.domain, "target_user_id": data.user_id})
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
        logger.exception("Add whitelisted user failed", extra={"domain": data.domain, "target_user_id": data.user_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to add whitelisted user: {str(e)}")


@router.post("/domains/whitelist/remove")
async def remove_whitelisted_user(
    data: WhitelistUserRequest,
    current_user: User = Depends(get_current_active_user),
):
    """Remove a user from domain whitelist (admin or domain subadmin)."""
    logger.info("Remove whitelisted user requested", extra={"domain": data.domain, "target_user_id": data.user_id, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(data.domain)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(data.domain)
            if str(current_user.id) not in (subadmins or []):
                logger.warning("Remove whitelisted user forbidden", extra={"domain": data.domain, "actor_user_id": str(current_user.id)})
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to manage the whitelist for this domain",
                )
        existing_whitelist = await domain_service.repository.get_whitelisted_users(data.domain)
        if data.user_id not in existing_whitelist:
            logger.info("Remove whitelisted user noop; user not in whitelist", extra={"domain": data.domain, "target_user_id": data.user_id})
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

        logger.info("Remove whitelisted user completed", extra={"domain": data.domain, "target_user_id": data.user_id})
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
        logger.exception("Remove whitelisted user failed", extra={"domain": data.domain, "target_user_id": data.user_id, "error": str(e)})
        raise HTTPException(
            status_code=500, detail=f"Failed to remove whitelisted user: {str(e)}"
        )


@router.get("/domains/{domain_name}/whitelist")
async def list_whitelisted_users(
    domain_name: str,
    current_user: User = Depends(get_current_active_user),
):
    """List all whitelisted users for a specific domain (admin or domain subadmin)."""
    logger.info("List whitelisted users requested", extra={"domain": domain_name, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(domain_name)

    try:
        domain_service = get_domain_service()

        # Allow admins or subadmins of this domain
        if not current_user.is_admin():
            subadmins = await domain_service.repository.get_subadmins(domain_name)
            if str(current_user.id) not in (subadmins or []):
                logger.warning("List whitelisted users forbidden", extra={"domain": domain_name, "actor_user_id": str(current_user.id)})
                raise HTTPException(
                    status_code=403,
                    detail="You are not authorized to view the whitelist for this domain",
                )
        whitelist = await domain_service.repository.get_whitelisted_users(domain_name)
        logger.info("List whitelisted users completed", extra={"domain": domain_name, "count": len(whitelist or [])})
        return make_json_serializable({"domain": domain_name, "whitelisted_users": whitelist})
    except Exception as e:
        logger.exception("List whitelisted users failed", extra={"domain": domain_name, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get whitelist: {str(e)}")


@router.post("/categories/delete")
async def delete_category(
    name: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Delete an existing SOP category (admin only)."""
    logger.info("Delete category requested", extra={"category": name, "user_id": str(current_user.id)})
    category_service = get_category_service()
    deleted = await category_service.delete_category(name)
    if not deleted:
        logger.warning("Delete category failed; category not found", extra={"category": name})
        raise HTTPException(status_code=404, detail="Category not found or already deleted")
    logger.info("Delete category completed", extra={"category": name})
    return make_json_serializable({"message": "Category deleted", "name": name})


@router.post("/domains/delete")
async def delete_domain(
    name: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Delete an existing SOP domain (admin only)."""
    logger.info("Delete domain requested", extra={"domain": name, "user_id": str(current_user.id)})
    domain_service = get_domain_service()
    
    # First delete from database
    deleted = await domain_service.delete_domain(name)
    if not deleted:
        logger.warning("Delete domain failed; domain not found", extra={"domain": name})
        raise HTTPException(status_code=404, detail="Domain not found or already deleted")
    
    # Then delete from SOP service (documents, unpublished, db folders)
    try:
        data = {"domain": name}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/delete-domain", data=data)
            response.raise_for_status()
            result = response.json()
        
        logger.info("Delete domain completed with SOP cleanup", extra={"domain": name})
        return make_json_serializable({
            "message": "Domain deleted successfully", 
            "name": name,
            "sop_cleanup": result
        })
    except Exception as e:
        # Domain was deleted from DB but SOP cleanup failed
        # Log the error but don't fail the request since DB deletion succeeded
        logger.warning("SOP cleanup failed after domain deletion in DB", extra={"domain": name, "error": str(e)})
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
    logger.info("Add unpublished files requested", extra={"domain": domain, "files_count": len(files), "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    
    domain_service = get_domain_service()
    
    # Check if domain is currently being published - block if so
    domain_doc = await domain_service.repository.get_by_name(domain)
    if domain_doc and domain_doc.get("is_publishing", False):
        logger.warning("Add unpublished files blocked; domain is publishing", extra={"domain": domain})
        raise HTTPException(
            status_code=423, 
            detail="Domain is currently being published. Please wait for the publish to complete and try again."
        )
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            logger.warning("Add unpublished files forbidden", extra={"domain": domain, "actor_user_id": str(current_user.id)})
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
        
        logger.info("Add unpublished files completed", extra={"domain": domain, "saved_count": len(saved)})
        return {"message": "Files saved to unpublished storage", "filenames": saved}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Add unpublished files failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Saving unpublished files failed: {str(e)}")


@router.post("/domains/files/upload-published")
async def add_published_files(
    domain: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user)
):
    """Add files directly to published domain storage and ingest into SOP system (admin or subadmin)."""
    logger.info("Add published files requested", extra={"domain": domain, "files_count": len(files), "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            logger.warning("Add published files forbidden", extra={"domain": domain, "actor_user_id": str(current_user.id)})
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

        logger.info("Add published files completed", extra={"domain": domain, "saved_count": len(saved)})
        return {
            "message": "Files uploaded and ingested into published domain", 
            "filenames": saved,
            "sop_result": result
        }
    except HTTPException:
        raise
    except httpx.HTTPStatusError as e:
        logger.exception("Add published files failed with upstream HTTP error", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=502, detail=f"File processing service error: {str(e)}")
    except Exception as e:
        logger.exception("Add published files failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Uploading published files failed: {str(e)}")


@router.post("/domains/files/remove")
async def remove_unpublished_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Remove a file from unpublished storage and DB list (admin or subadmin)."""
    logger.info("Remove unpublished file requested", extra={"domain": domain, "file_name": filename, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    
    domain_service = get_domain_service()
    
    # Check if domain is currently being published - block if so
    domain_doc = await domain_service.repository.get_by_name(domain)
    if domain_doc and domain_doc.get("is_publishing", False):
        logger.warning("Remove unpublished file blocked; domain is publishing", extra={"domain": domain, "file_name": filename})
        raise HTTPException(
            status_code=423, 
            detail="Domain is currently being published. Please wait for the publish to complete and try again."
        )
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            logger.warning("Remove unpublished file forbidden", extra={"domain": domain, "actor_user_id": str(current_user.id)})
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
        logger.info("Remove unpublished file completed", extra={"domain": domain, "file_name": safe_name})
        return {"message": "Unpublished file removed", "filename": safe_name}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Remove unpublished file failed", extra={"domain": domain, "file_name": filename, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Removing unpublished file failed: {str(e)}")


@router.post("/domains/publish")
async def publish_domain_files(
    domain: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Publish all unpublished files for a domain by forwarding them to SOP service (admin only)."""
    logger.info("Publish domain requested", extra={"domain": domain, "user_id": str(current_user.id)})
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

        logger.info("Publish domain completed", extra={"domain": domain, "published_files_count": len(result.get("filenames", [])), "deleted_files_count": len(result.get("deleted", []))})
        return {
            "message": "Domain files published", 
            "filenames": result.get("filenames", []),
            "deleted": result.get("deleted", [])
        }
    except Exception as e:
        # Clear publishing lock on failure
        await domain_service.clear_publishing(domain)
        logger.exception("Publish domain failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Publish failed: {str(e)}")


@router.get("/domains/{domain_name}/pending-changes")
async def get_domain_pending_changes(
    domain_name: str,
    current_user: User = Depends(admin_required)
):
    """Get pending file changes for admin review before publishing (admin only)."""
    logger.info("Get domain pending changes requested", extra={"domain": domain_name, "user_id": str(current_user.id)})
    await _ensure_domain_exists(domain_name)
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{sop_compendium_url}/pending-changes", data={"domain": domain_name})
            response.raise_for_status()
            result = response.json()
            logger.info("Get domain pending changes completed", extra={"domain": domain_name, "pending_added_count": len(result.get("pending_added_files", [])), "pending_deleted_count": len(result.get("pending_deleted_files", []))})
            return make_json_serializable(result)
    except Exception as e:
        logger.exception("Get domain pending changes failed", extra={"domain": domain_name, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get pending changes: {str(e)}")

@router.post("/chats/{chat_id}/query")
async def query(
    chat_id: str,
    data: QueryRequest,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Query SOP documents and add result to chat history.
    Supports single or multiple domains.
    """

    logger.info("Chat query requested", extra={"chat_id": chat_id, "user_id": str(current_user.id), "domain": data.domain})
    service = get_sop_chat_service()
    chat = await service.get_chat_by_id(chat_id)

    if not chat:
        logger.warning("Chat query failed; chat not found", extra={"chat_id": chat_id})
        raise HTTPException(status_code=404, detail="Chat not found")

    if chat["user_id"] != str(current_user.id):
        logger.warning("Chat query forbidden", extra={"chat_id": chat_id, "user_id": str(current_user.id)})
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
                logger.warning("Could not fetch welcome prompt summary for query injection", extra={"domain": data.domain, "error": str(e)})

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

        # Create feedback entry so the user can later like/dislike this answer
        query_id = str(int(time.time() * 1000))
        metadata = result.get("metadata", {})
        try:
            feedback_service = get_sop_feedback_service(db)
            await feedback_service.create_feedback(
                user_id=str(current_user.id),
                session_id=chat_id,
                query_id=query_id,
                domain=data.domain,
                user_question=data.query,
                reformulated_question=metadata.get("reformulated_question"),
                query_expansions=metadata.get("query_expansion") if isinstance(metadata.get("query_expansion"), list) else None,
                context_relevance=metadata.get("context_relevance"),
                answer_relevance=metadata.get("answer_relevance"),
                safety=metadata.get("safety"),
                model_name=metadata.get("model_name"),
            )
        except Exception as e:
            logger.warning("Failed to create feedback entry", extra={"chat_id": chat_id, "query_id": query_id, "error": str(e)})

        result["query_id"] = query_id

        logger.info("Chat query completed", extra={"chat_id": chat_id, "user_id": str(current_user.id), "is_multi_domain": is_multi_domain, "domains_count": len(domains_list)})
        return {
            "message": "Query completed and added to chat",
            "result": result,
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Chat query failed", extra={"chat_id": chat_id, "user_id": str(current_user.id), "error": str(e)})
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
    logger.info("Delete published file requested", extra={"domain": domain, "file_name": filename, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    
    # Check if user is admin or subadmin of this domain
    if not current_user.is_admin():
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain)
        if str(current_user.id) not in subadmins:
            logger.warning("Delete published file forbidden", extra={"domain": domain, "actor_user_id": str(current_user.id)})
            raise HTTPException(status_code=403, detail="You are not authorized to delete files from this domain")
    
    try:
        data = {"domain": domain, "filename": filename}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/delete", data=data)
            response.raise_for_status()
            # remove file from domain
            domain_service = get_domain_service()
            await domain_service.repository.remove_file(domain, filename)
            logger.info("Delete published file completed", extra={"domain": domain, "file_name": filename})
            return response.json()
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Delete published file failed", extra={"domain": domain, "file_name": filename, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@router.post("/domains/files/download")
async def download_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Download a file from a domain (admin only)."""
    logger.info("Download file requested", extra={"domain": domain, "file_name": filename, "user_id": str(current_user.id)})
    try:
        await _ensure_domain_exists(domain)
        
        # Check if file exists in domain's files list
        domain_service = get_domain_service()
        domain_data = await domain_service.repository.get_by_name(domain)
        if not domain_data:
            logger.warning("Download file failed; domain not found", extra={"domain": domain})
            raise HTTPException(status_code=404, detail="Domain not found")
        
        # Check if file is in the domain's files list
        files = domain_data.get("files", [])
        file_exists = any(f.get("filename") == filename for f in files)
        if not file_exists:
            logger.warning("Download file failed; file not found in domain metadata", extra={"domain": domain, "file_name": filename})
            raise HTTPException(status_code=404, detail="File not found in domain")
        
        # Call SOP service to download the file
        data = {"domain": domain, "filename": filename}
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/download", data=data)
            response.raise_for_status()
            
            # Return the file content as a streaming response
            logger.info("Download file completed", extra={"domain": domain, "file_name": filename, "bytes": len(response.content)})
            return StreamingResponse(
                iter([response.content]),
                media_type='application/octet-stream',
                headers={"Content-Disposition": f"attachment; filename={filename}"}
            )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Download file failed", extra={"domain": domain, "file_name": filename, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


@router.post("/domains/files/download-all")
async def download_all_files(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Download all files from a domain as a ZIP archive (admin or subadmin).
    
    Uses true streaming to handle large files (5GB+) without loading into memory.
    """
    logger.info("Download all files requested", extra={"domain": domain, "user_id": str(current_user.id)})
    try:
        await _ensure_domain_exists(domain)
        
        # Check if user is admin or subadmin of this domain
        if not current_user.is_admin():
            domain_service = get_domain_service()
            subadmins = await domain_service.repository.get_subadmins(domain)
            if str(current_user.id) not in subadmins:
                logger.warning("Download all files forbidden", extra={"domain": domain, "actor_user_id": str(current_user.id)})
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
        logger.exception("Download all files failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Download all failed: {str(e)}")


@router.get("/chats")
async def list_chats(
    domain: Optional[str] = None,
    current_user: User = Depends(get_current_active_user),
):
    """List SOP chats for the current user, optionally filtered by bot/domain name."""
    service = get_sop_chat_service()
    chats = await service.list_user_chats(current_user.id, domain=domain)
    return make_json_serializable(chats)

@router.post("/chats/create")
async def create_new_chat(
    chat_id: str = Form(None),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new SOP chat session."""
    logger.info("Create chat requested", extra={"requested_chat_id": chat_id, "user_id": str(current_user.id)})
    service = get_sop_chat_service()
    
    if chat_id!="":
        existing_chat = await service.get_chat_by_id(chat_id)
        if existing_chat:

            # if existing_chat["user_id"] != str(current_user.id):
            #     raise HTTPException(status_code=403, detail="Not authorized to access this chat")
            await service.delete_empty_chat(chat_id)

    new_chat_id = await service.create_chat(str(current_user.id))
    logger.info("Create chat completed", extra={"user_id": str(current_user.id), "new_chat_id": new_chat_id})
    return {"chat_id": new_chat_id}


@router.post("/domains/summary")
async def get_domain_summary(
    domain: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Get summary and suggested questions for a specific domain."""
    logger.info("Get domain summary requested", extra={"domain": domain, "user_id": str(current_user.id)})
    await _ensure_domain_exists(domain)
    try:
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(f"{sop_compendium_url}/domain/summary", data={"domain": domain})
            response.raise_for_status()
            result = response.json()
        logger.info("Get domain summary completed", extra={"domain": domain, "questions_count": len(result.get("suggested_questions", []))})
        return make_json_serializable(result)
    except Exception as e:
        logger.exception("Get domain summary failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get domain summary: {str(e)}")

class SubadminRequest(BaseModel):
    domain: str
    user_id: str


@router.post("/domains/subadmins/assign")
async def assign_subadmin(
    data: SubadminRequest,
    current_user: User = Depends(admin_required)
):
    """Assign a user as subadmin to a domain (admin only)."""
    logger.info("Assign subadmin requested", extra={"domain": data.domain, "target_user_id": data.user_id, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(data.domain)
    try:
        domain_service = get_domain_service()
        # Make this endpoint idempotent: assigning an already-assigned subadmin is a no-op (200).
        existing_subadmins = await domain_service.repository.get_subadmins(data.domain)
        if data.user_id in (existing_subadmins or []):
            logger.info("Assign subadmin noop; already assigned", extra={"domain": data.domain, "target_user_id": data.user_id})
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
        logger.info("Assign subadmin completed", extra={"domain": data.domain, "target_user_id": data.user_id})
        return make_json_serializable({
            "message": f"User {data.user_id} assigned as subadmin to {data.domain}",
            "domain": data.domain,
            "user_id": data.user_id,
            "already_assigned": False,
        })
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Assign subadmin failed", extra={"domain": data.domain, "target_user_id": data.user_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to assign subadmin: {str(e)}")


@router.post("/domains/subadmins/remove")
async def remove_subadmin(
    data: SubadminRequest,
    current_user: User = Depends(admin_required)
):
    """Remove a user from subadmins of a domain (admin only)."""
    logger.info("Remove subadmin requested", extra={"domain": data.domain, "target_user_id": data.user_id, "actor_user_id": str(current_user.id)})
    await _ensure_domain_exists(data.domain)
    try:
        domain_service = get_domain_service()
        # Idempotent: removing a non-assigned user is a no-op (200).
        existing_subadmins = await domain_service.repository.get_subadmins(data.domain)
        if data.user_id not in (existing_subadmins or []):
            logger.info("Remove subadmin noop; user not assigned", extra={"domain": data.domain, "target_user_id": data.user_id})
            return make_json_serializable({
                "message": f"User {data.user_id} is not a subadmin of {data.domain}",
                "domain": data.domain,
                "user_id": data.user_id,
                "already_removed": True,
            })

        updated = await domain_service.repository.remove_subadmin(data.domain, data.user_id)
        if not updated:
            raise HTTPException(status_code=500, detail="Failed to remove subadmin")
        logger.info("Remove subadmin completed", extra={"domain": data.domain, "target_user_id": data.user_id})
        return make_json_serializable({
            "message": f"User {data.user_id} removed from subadmins of {data.domain}",
            "domain": data.domain,
            "user_id": data.user_id,
            "already_removed": False,
        })
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Remove subadmin failed", extra={"domain": data.domain, "target_user_id": data.user_id, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to remove subadmin: {str(e)}")


@router.get("/domains/my-domains")
async def get_my_domains(current_user: User = Depends(get_current_active_user)):
    """Get domains where the current user is assigned as subadmin."""
    logger.info("Get my domains requested", extra={"user_id": str(current_user.id)})
    try:
        domain_service = get_domain_service()
        all_domains = await domain_service.list_domains()
        
        # Filter domains where current user is a subadmin
        my_domains = [
            domain for domain in all_domains 
            if str(current_user.id) in domain.get("subadmins", [])
        ]
        
        logger.info("Get my domains completed", extra={"user_id": str(current_user.id), "domains_count": len(my_domains)})
        return make_json_serializable({"domains": my_domains})
    except Exception as e:
        logger.exception("Get my domains failed", extra={"user_id": str(current_user.id), "error": str(e)})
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
    logger.info("Update feedback requested", extra={"query_id": data.query_id, "feedback": data.feedback, "user_id": str(current_user.id)})
    try:
        if data.feedback not in [1, -1, 0]:
            raise HTTPException(status_code=400, detail="Feedback must be 1 (like), -1 (dislike), or 0 (neutral)")
        
        feedback_service = get_sop_feedback_service(db)
        result = await feedback_service.update_feedback(data.query_id, data.feedback)
        
        if not result:
            raise HTTPException(status_code=404, detail="Feedback entry not found")
        logger.info("Update feedback completed", extra={"query_id": data.query_id, "user_id": str(current_user.id)})
        return {"message": "Feedback updated", "feedback": result}
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Update feedback failed", extra={"query_id": data.query_id, "user_id": str(current_user.id), "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to update feedback: {str(e)}")
