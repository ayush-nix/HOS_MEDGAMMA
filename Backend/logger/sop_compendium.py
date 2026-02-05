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
from api.v1.utils.serializers import make_json_serializable
from schemas.chat import Query, File as FileSchema
from schemas.domain import Domain, Category
from services.domain_service import get_domain_service
from services.category_service import get_category_service
from typing import List
import asyncio

class QueryRequest(BaseModel):
    query: str
    domain: str
    category: str | None = None
router = APIRouter()

sop_compendium_url = os.getenv("SOP_COMPENDIUM_URL", "http://sop_compendium:8009")

LOGGER_URL = "http://host.docker.internal:9000/log"


async def _ensure_domain_exists(domain: str):
    domain_service = get_domain_service()
    exists = await domain_service.ensure_exists(domain)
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
    """List available SOP domains from MongoDB."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains()
    return make_json_serializable({"domains": domains})


@router.get("/categories")
async def list_categories(current_user: User = Depends(get_current_active_user)):
    """List available SOP categories from MongoDB."""
    category_service = get_category_service()
    categories = await category_service.list_categories()
    return make_json_serializable({"categories": categories})


@router.get("/domains/published")
async def list_published_domains(current_user: User = Depends(get_current_active_user)):
    """List published domains grouped by category."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains()
    
    # Filter published domains and group by category
    published_domains = [d for d in domains if d.get("is_published", False)]
    
    # Group by category
    categories_dict = {}
    for domain in published_domains:
        category_name = domain.get("category", {}).get("name", "Unknown")
        if category_name not in categories_dict:
            categories_dict[category_name] = []
        
        categories_dict[category_name].append({
            "name": domain.get("name"),
            "description": domain.get("description"),
            "files": domain.get("files", [])
        })
    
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
    """List unpublished domains grouped by category."""
    domain_service = get_domain_service()
    domains = await domain_service.list_domains()
    
    # Filter unpublished domains and group by category
    unpublished_domains = [d for d in domains if not d.get("is_published", False)]
    
    # Group by category
    categories_dict = {}
    for domain in unpublished_domains:
        category_name = domain.get("category", {}).get("name", "Unknown")
        if category_name not in categories_dict:
            categories_dict[category_name] = []
        
        categories_dict[category_name].append({
            "name": domain.get("name"),
            "description": domain.get("description"),
            "files": domain.get("files", [])
        })
    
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
        doc = await domain_service.create_domain(name, description, category)
        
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
            async with httpx.AsyncClient(timeout=1200) as client:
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


@router.put("/domains")
async def update_domain(
    data: DomainUpdateRequest,
    current_user: User = Depends(admin_required)
):
    """Update a domain's description/category (admin only)."""
    domain_service = get_domain_service()
    try:
        if data.category is not None:
            category_service = get_category_service()
            if not await category_service.ensure_exists(data.category):
                raise HTTPException(status_code=400, detail="Category not found")
        updated = await domain_service.update_domain(data.name, data.description, data.category, data.new_name)
        if not updated:
            raise HTTPException(status_code=404, detail="Domain not found or unchanged")
        return make_json_serializable({"message": "Domain updated", "name": data.new_name or data.name})
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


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
        async with httpx.AsyncClient(timeout=600) as client:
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
    current_user: User = Depends(admin_required)
):
    """Add files to unpublished storage and record filenames in DB (admin only)."""
    await _ensure_domain_exists(domain)
    try:
        domain_service = get_domain_service()
        saved: List[str] = []
        
        # Prepare files for SOP service
        multipart_files = []
        for f in files:
            filename = _safe_filename(f.filename)
            content = await f.read()
            multipart_files.append(("files", (filename, content, "application/octet-stream")))
            await domain_service.repository.add_file(domain, FileSchema(filename=filename).dict())
            saved.append(filename)
        
        # Send to SOP service for unpublished storage
        data = {"domain": domain, "unpublished": "true"}
        async with httpx.AsyncClient(timeout=1200) as client:
            response = await client.post(f"{sop_compendium_url}/upload-unpublished", data=data, files=multipart_files)
            response.raise_for_status()
        
        return {"message": "Files saved to unpublished storage", "filenames": saved}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Saving unpublished files failed: {str(e)}")


@router.post("/domains/files/upload-published")
async def add_published_files(
    domain: str = Form(...),
    files: List[UploadFile] = File(...),
    current_user: User = Depends(admin_required)
):
    """Add files directly to published domain storage and ingest into SOP system (admin only)."""
    await _ensure_domain_exists(domain)
    try:
        domain_service = get_domain_service()
        saved: List[str] = []
        
        # Prepare files for SOP service
        multipart_files = []
        for f in files:
            filename = _safe_filename(f.filename)
            content = await f.read()
            multipart_files.append(("files", (filename, content, "application/octet-stream")))
            await domain_service.repository.add_file(domain, FileSchema(filename=filename).dict())
            saved.append(filename)
        
        # Send to SOP service for direct published storage and ingestion
        data = {"domain": domain}
        async with httpx.AsyncClient(timeout=1200) as client:
            response = await client.post(f"{sop_compendium_url}/upload", data=data, files=multipart_files)
            response.raise_for_status()
            result = response.json()
        
        if result.get("status") != "uploaded":
            raise HTTPException(status_code=500, detail="File upload failed on remote service")
        
        # Update domain with summary and questions if available
        if "summary" in result and "suggested_questions" in result:
            domain_service = get_domain_service()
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
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Uploading published files failed: {str(e)}")


@router.post("/domains/files/remove")
async def remove_unpublished_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Remove a file from unpublished storage and DB list (admin only)."""
    await _ensure_domain_exists(domain)
    try:
        safe_name = _safe_filename(filename)
        
        # Call SOP service to remove unpublished file
        data = {"domain": domain, "filename": safe_name, "unpublished": "true"}
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(f"{sop_compendium_url}/delete-unpublished", data=data)
            response.raise_for_status()
        
        # Remove from database
        domain_service = get_domain_service()
        await domain_service.repository.remove_file(domain, safe_name)
        return {"message": "Unpublished file removed", "filename": safe_name}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Removing unpublished file failed: {str(e)}")


@router.post("/domains/publish")
async def publish_domain_files(
    domain: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Publish all unpublished files for a domain by forwarding them to SOP service (admin only)."""
    await _ensure_domain_exists(domain)
    try:
        # Call SOP service to publish unpublished files
        data = {"domain": domain}
        async with httpx.AsyncClient(timeout=1200) as client:
            response = await client.post(f"{sop_compendium_url}/publish", data=data)
            response.raise_for_status()
            result = response.json()
        
        if result.get("status") != "published":
            raise HTTPException(status_code=500, detail="Publishing failed on remote service")

        # Mark domain as published and update with summary/questions
        domain_service = get_domain_service()
        await domain_service.mark_as_published(domain)
        
        # Update domain with summary and questions if available
        if "summary" in result and "suggested_questions" in result:
            await domain_service.update_summary_and_questions(
                domain, 
                result["summary"], 
                result["suggested_questions"]
            )

        return {"message": "Domain files published", "filenames": result.get("filenames", [])}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Publish failed: {str(e)}")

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


@router.post("/chats/{chat_id}/query")
async def query(
    chat_id: str,
    data: QueryRequest,
    current_user: User = Depends(get_current_active_user)
):
    """Query SOP documents and add result to chat history."""
    service = get_sop_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to modify this chat")
    try:
        await _ensure_domain_exists(data.domain)
        request_data = data.model_dump()
        request_data["user_id"] = str(current_user.id)
        request_data["session_id"]=chat_id

        async with httpx.AsyncClient(timeout=1200) as client:
            response = await client.post(f"{sop_compendium_url}/query/", json=request_data)
            response.raise_for_status()
            result = response.json()

        domain_doc = Domain(name=data.domain, description=None, category=Category(name=data.category or ""), files=[])

        await log_request(
            user_id=str(current_user.id),
            service_name="milbot",
            request_data=data.query,
            response_data=result.get("answer")
        )
        
        query_history = Query(
            query=result["query"],
            answer=result["answer"],
            context=result.get("context", []),
            domain=domain_doc,
            category=domain_doc.category
        )

        await service.add_query_to_chat(chat_id, query_history)
        return {"message": "Query completed and added to chat", "result":result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query & add failed: {str(e)}")

@router.post("/domains/files/delete")
async def delete_file(
    domain: str = Form(...),
    filename: str = Form(...),
    current_user: User = Depends(admin_required)
):
    """Delete a file from SOP compendium service (admin only)."""
    try:
        await _ensure_domain_exists(domain)
        data = {"domain": domain, "filename": filename}
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(f"{sop_compendium_url}/delete", data=data)
            response.raise_for_status()
            # remove file from domain
            domain_service = get_domain_service()
            await domain_service.repository.remove_file(domain, filename)
            return response.json()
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
        async with httpx.AsyncClient(timeout=600) as client:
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
async def list_chats(current_user: User = Depends(get_current_active_user)):
    """List all SOP chats for the current user."""
    service = get_sop_chat_service()
    chats = await service.list_user_chats(current_user.id)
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
        async with httpx.AsyncClient(timeout=600) as client:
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