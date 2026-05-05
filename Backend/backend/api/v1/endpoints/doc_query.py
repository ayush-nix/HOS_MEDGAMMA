from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
import httpx
import os
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from core.celery.tasks import delete_file_task, clear_doc_query_session_data_task
from fastapi.responses import StreamingResponse
from services.chat_service import get_document_chat_service
from api.v1.utils.serializers import make_json_serializable
from schemas.chat import Query, File as FileSchema
from typing import List, Optional
from api.v1.utils.logging_helper import track_service_utilization

class QueryRequest(BaseModel):
    query: str
router = APIRouter()

DOC_QUERY_URL = os.getenv("DOC_QUERY_URL", "http://doc_query:8004")

LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000")
MAX_DOC_QUERY_CHATS_PER_USER = 10

@router.post("/{chat_id}/upload-and-add-file")
async def upload_and_add_file(
    chat_id: str,
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    current_user: User = Depends(get_current_active_user)
):
    """Upload files to AI doc query service and add to chat."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to modify this chat")
    try:
        multipart_files = []
        for file in files:
            file_bytes = await file.read()
            multipart_files.append(
                ("files", (file.filename, file_bytes, file.content_type))
            )
        data = {
            "user_id": str(current_user.id),
            "session_id": chat_id
        }
        async with httpx.AsyncClient(timeout=300.0) as client:
            response = await client.post(f"{DOC_QUERY_URL}/upload/", data=data, files=multipart_files)
            response.raise_for_status()
            result = response.json()
        if result.get("status") != "uploaded":
            raise HTTPException(status_code=500, detail="File upload failed on remote service")
        for fname in result.get("filenames", []):
            file_summary = FileSchema(filename=fname)
            await service.add_file_to_chat(chat_id, file_summary)
        return {
            "message": "File uploaded and added to chat", 
            "filenames": result.get("filenames", []), 
            "summary": result.get("summary", ""),
            "suggested_questions": result.get("suggested_questions", []),
            "ingest_results": result.get("ingest_results", {})
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload & attach failed: {str(e)}")


    
@router.post("/{chat_id}/query-and-add")
async def query_and_add_to_chat(
    chat_id: str,
    data: QueryRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user)
):
    """Query documents and add result to chat history."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to modify this chat")
    try:
        request_data = data.model_dump()
        request_data["user_id"] = str(current_user.id)
        request_data["session_id"] = chat_id
        # Pass MongoDB chat history so doc_query can hydrate LangChain context
        chat_history = chat.get("history", [])
        request_data["history"] = [
            {"query": h["query"], "answer": h["answer"]}
            for h in chat_history
        ]
        async with track_service_utilization(
            service_name="doc_query",
            user_id=str(current_user.id),
            request_data=data.query,
            background_tasks=background_tasks
        ) as tracker:
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(f"{DOC_QUERY_URL}/query/", json=request_data)
                response.raise_for_status()
                result = response.json()
                tracker.set_response(result["answer"])

        query_history = Query(
            query=result["query"],
            answer=result["answer"],
            context=result.get("context", [])
        )
        await service.add_query_to_chat(chat_id, query_history)
        return {"message": "Query completed and added to chat", "result":result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Query & add failed: {str(e)}")

@router.post("/{chat_id}/delete-file")
async def delete_file(
    chat_id:str,
    filename: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Delete a file from the AI doc query service and chat metadata."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to modify this chat")
    try:
        data = {"user_id": str(current_user.id), "filename": filename, "session_id":chat_id}
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.post(f"{DOC_QUERY_URL}/delete-file/", data=data)
            response.raise_for_status()
            result = response.json()
        # Keep MongoDB `files` in sync with session storage / vector DB
        if result.get("status") in ("deleted", "not_found"):
            await service.remove_file_from_chat(chat_id, filename)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")

@router.post("/preview")
async def forward_preview(
    filename: str = Form(...),
    chat_id: str = Form(...),
    current_user: User = Depends(get_current_active_user)
):
    """Preview a document file as PDF."""
    try:
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{DOC_QUERY_URL}/preview/",
                data={"filename": filename, "user_id": current_user.id, "session_id":chat_id}
            )
        response.raise_for_status()
        user_id = str(current_user.id)
        pdf_filename = filename.rsplit(".", 1)[0] + ".pdf"
        pdf_path = f"/host_temp/{user_id}/{chat_id}/{pdf_filename}"
        delete_file_task.delay(pdf_path)
        return StreamingResponse(
            content=response.aiter_bytes(),
            media_type=response.headers.get("content-type", "application/pdf"),
            headers={
                "Content-Disposition": response.headers.get("content-disposition", f'inline; filename="{pdf_filename}"')
            },
            status_code=response.status_code,
        )
    except httpx.RequestError:
        raise HTTPException(status_code=502, detail="AI Doc Query service is unreachable")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Preview failed: {str(e)}")
    
@router.get("/chats")
async def list_chats(current_user: User = Depends(get_current_active_user)):
    """List all document chats for the current user."""
    service = get_document_chat_service()
    chats = await service.list_user_chats(current_user.id)
    return make_json_serializable(chats)

@router.get("/{chat_id}")
async def read_chat(chat_id: str, current_user: User = Depends(get_current_active_user)):
    """Get a specific document chat by ID."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to view this chat")
    return make_json_serializable(chat)

class RenameRequest(BaseModel):
    name: str

@router.patch("/{chat_id}/rename")
async def rename_chat(
    chat_id: str,
    data: RenameRequest,
    current_user: User = Depends(get_current_active_user)
):
    """Rename a document chat session."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to modify this chat")
    await service.rename_chat(chat_id, data.name)
    return {"success": True, "chat_id": chat_id, "name": data.name}

@router.post("/create")
async def create_new_chat(
    chat_id: str = Form(None),
    current_user: User = Depends(get_current_active_user)
):
    """Create a new document chat session."""
    service = get_document_chat_service()
    
    if chat_id:
        existing_chat = await service.get_chat_by_id(chat_id)
        if existing_chat:

            # if existing_chat["user_id"] != str(current_user.id):
            #     raise HTTPException(status_code=403, detail="Not authorized to access this chat")
            await service.delete_empty_chat(chat_id)

    user_chats = await service.list_user_chats(current_user.id, limit=MAX_DOC_QUERY_CHATS_PER_USER + 1)
    if len(user_chats) >= MAX_DOC_QUERY_CHATS_PER_USER:
        raise HTTPException(
            status_code=400,
            detail="Chat limit reached. Please delete one of your old sessions to create a new chat."
        )

    new_chat_id = await service.create_chat(str(current_user.id))
    return {"chat_id": new_chat_id}


@router.get("/{chat_id}/summary")
async def get_chat_summary(
    chat_id: str,
    current_user: User = Depends(get_current_active_user)
):
    """Get summary and suggested questions for a specific chat session."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to view this chat")
    
    try:
        async with httpx.AsyncClient(timeout=60) as client:
            response = await client.get(f"{DOC_QUERY_URL}/session/{current_user.id}/{chat_id}/summary")
            response.raise_for_status()
            result = response.json()
        
        return make_json_serializable(result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get chat summary: {str(e)}")

@router.delete("/chats/{chat_id}")
async def delete_chat(chat_id: str, current_user: User = Depends(get_current_active_user)):
    """Delete one document chat and its related data."""
    service = get_document_chat_service()
    chat = await service.get_chat_by_id(chat_id)
    if not chat:
        raise HTTPException(status_code=404, detail="Chat not found")
    if chat["user_id"] != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized to delete this chat")

    try:
        clear_doc_query_session_data_task.delay(str(current_user.id), chat_id)
        await service.delete_chat(chat_id)
        return {"message": "Chat deleted successfully", "chat_id": chat_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to delete chat: {str(e)}")


@router.delete("/clear-history")
async def clear_chat_history(current_user: User = Depends(get_current_active_user)):
    """Clear all document chat history for the current user."""
    try:
        service = get_document_chat_service()
        user_chats = await service.list_user_chats(current_user.id, limit=1000)
        for chat in user_chats:
            chat_id = chat.get("chat_id")
            if chat_id:
                clear_doc_query_session_data_task.delay(str(current_user.id), chat_id)
        deleted_count = await service.delete_all_user_chats(str(current_user.id))
        return {"message": f"{deleted_count} chat(s) deleted."}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to clear chat history: {str(e)}")