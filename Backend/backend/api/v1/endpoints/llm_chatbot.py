from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, status, Request
from pydantic import BaseModel
import httpx
import os
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from fastapi.responses import StreamingResponse
from typing import List, Optional
router = APIRouter()


LLM_CHATBOT_URL = os.getenv("LLM_CHATBOT_URL", "http://host.docker.internal:8010")

LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")


@router.get("/models/")
async def get_models():
    """Return available models"""
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.get(f"{LLM_CHATBOT_URL}/api/models")
        response.raise_for_status()
        result = response.json()
    return result


@router.post("/new_chat", status_code=status.HTTP_201_CREATED)
async def new_chat(current_user: User = Depends(get_current_active_user)):
    user_id = str(current_user.id)
    print(user_id)
    async with httpx.AsyncClient(timeout=600) as client:
        print(LLM_CHATBOT_URL)
        response = await client.post(f"{LLM_CHATBOT_URL}/api/new_chat?user_id={user_id}")
        response.raise_for_status()
        result = response.json()
    return result
class QueryRequest(BaseModel):
    chat_id: str
    model: str
    prompt: str
    image: Optional[str] = None  # Kept for backward compatibility

async def log_request(user_id, service_name, request_data, response_data):
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(LOGGER_URL, json={
                    "user_id": user_id,
                    "service_name": service_name,
                    "request": request_data,
                    "response": response_data,
                })
    except Exception as e:
            print("Logger failed:", e)


@router.post("/query")
async def query_rag(
    request: Request,
    current_user: User = Depends(get_current_active_user)
):
    """Forward query request with optional image attachments to llm_chatbot service"""
    try:
        # Parse multipart form data manually to avoid binary data encoding errors
        form_data = await request.form()
        
        chat_id = form_data.get('chat_id')
        model = form_data.get('model')
        prompt = form_data.get('prompt')
        
        if not chat_id or not model or not prompt:
            raise HTTPException(
                status_code=400,
                detail="Missing required fields: chat_id, model, prompt"
            )
        
        # Get images from form data (can be multiple)
        images = form_data.getlist('images')
        
        # Create form data to forward to llm_chatbot service
        forward_data = {
            'chat_id': chat_id,
            'model': model,
            'prompt': prompt,
            'user_id': str(current_user.id),
        }
        
        # Prepare files for multipart forwarding if images present
        files = None
        if images:
            files = [('images', (img.filename, await img.read(), img.content_type)) for img in images]
        
        async with httpx.AsyncClient(timeout=6000) as client:
            response = await client.post(
                f"{LLM_CHATBOT_URL}/api/query",
                data=forward_data,
                files=files
            )
            response.raise_for_status()
            result = response.json()
        
        await log_request(
            user_id=str(current_user.id),
            service_name="llm_chatbot",
            request_data={"prompt": prompt, "images_count": len(images) if images else 0},
            response_data={"answer": result.get("answer")},
        )
         
        return result
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in query_rag: {e}")
        raise HTTPException(
            status_code=400,
            detail=f"Error processing request: {str(e)}"
        )

   

@router.get("/history/")
async def get_user_history(current_user: User = Depends(get_current_active_user)):
    user_id = str(current_user.id)
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.get(f"{LLM_CHATBOT_URL}/api/history?user_id={user_id}")
        response.raise_for_status()
        result = response.json()
    return result
@router.delete("/delete/")
async def get_user_history(chat_id: str, current_user: User = Depends(get_current_active_user)):
    user_id = str(current_user.id)
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.delete(f"{LLM_CHATBOT_URL}/api/chat_sessions/{chat_id}")
        response.raise_for_status()
        result = response.json()
    return result


class RenameRequest(BaseModel):
    chat_id: str
    name: str


@router.patch("/rename/")
async def rename_chat(data: RenameRequest, current_user: User = Depends(get_current_active_user)):
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.patch(
            f"{LLM_CHATBOT_URL}/api/chat_sessions/{data.chat_id}/rename",
            json={"name": data.name},
        )
        response.raise_for_status()
        return response.json()

@router.post("/chat-admin/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    """Upload PDF documents to the chatbot"""
    files_data = [(
        "files", (file.filename, await file.read(), file.content_type)
    ) for file in files]
    
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.post(f"{LLM_CHATBOT_URL}/api/upload", files=files_data)
        response.raise_for_status()
        return response.json()

# streaming 
@router.post("/query/stream")
async def query_rag_stream(
    request: Request,
    current_user: User = Depends(get_current_active_user)
):
    """Stream query response token-by-token with optional image attachments"""
    try:
        # Parse multipart form data manually
        form_data = await request.form()
        
        chat_id = form_data.get('chat_id')
        model = form_data.get('model')
        prompt = form_data.get('prompt')
        
        if not chat_id or not model or not prompt:
            raise HTTPException(
                status_code=400,
                detail="Missing required fields: chat_id, model, prompt"
            )
        
        # Get images from form data (can be multiple)
        images = form_data.getlist('images')
        
        # Create form data to forward to llm_chatbot service
        forward_data = {
            'chat_id': chat_id,
            'model': model,
            'prompt': prompt,
            'user_id': str(current_user.id),
        }
        
        # Prepare files for multipart forwarding if images present
        files = None
        if images:
            files = [('images', (img.filename, await img.read(), img.content_type)) for img in images]
        
        async def iter_sse():
            try:
                async with httpx.AsyncClient(timeout=None) as client:
                    async with client.stream(
                        "POST",
                        f"{LLM_CHATBOT_URL}/api/query/stream",
                        data=forward_data,
                        files=files
                    ) as resp:
                        resp.raise_for_status()
                        async for chunk in resp.aiter_bytes():
                            yield chunk
            except Exception as e:
                print(f"Stream error: {e}")
                yield f'event: error\ndata: {{"error": "{str(e)}"}}\n\n'
        
        return StreamingResponse(
            iter_sse(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        print(f"Error in query_rag_stream: {e}")
        async def error_gen():
            yield f'event: error\ndata: {{"error": "{str(e)}"}}\n\n'
        return StreamingResponse(
            error_gen(),
            media_type="text/event-stream",
            status_code=400
        )



@router.delete("/chat-admin/documents/{filename}")
async def delete_document(filename: str):
    """Delete a document from the chatbot"""
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.delete(f"{LLM_CHATBOT_URL}/api/documents/{filename}")
        response.raise_for_status()
        return response.json()


@router.get("/chat-admin/documents")
async def list_documents():
    """List all documents in the chatbot"""
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.get(f"{LLM_CHATBOT_URL}/api/documents")
        response.raise_for_status()
        return response.json()


@router.get("/chat-admin/documents/{filename}/download")
async def download_document(filename: str):
    """Download a document from the chatbot"""
    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.get(f"{LLM_CHATBOT_URL}/api/documents/{filename}/download")
        response.raise_for_status()
        
        # Return the file content as a streaming response
        return StreamingResponse(
            iter([response.content]),
            media_type='application/pdf',
            headers={"Content-Disposition": f"attachment; filename={filename}"}
        )
