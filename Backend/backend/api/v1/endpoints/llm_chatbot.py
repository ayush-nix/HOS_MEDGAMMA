from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, status
from pydantic import BaseModel
import httpx
import os
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from fastapi.responses import StreamingResponse
from typing import List
router = APIRouter()


LLM_CHATBOT_URL = os.getenv("LLM_CHATBOT_URL", "http://host.docker.internal:8009")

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
    data: QueryRequest,
    current_user: User = Depends(get_current_active_user)
):
    payload = data.model_dump()
    payload["user_id"] = str(current_user.id)
    async with httpx.AsyncClient(timeout=6000) as client:
        response = await client.post(
            f"{LLM_CHATBOT_URL}/api/query",
            json=payload
        )
        response.raise_for_status()
        result = response.json()
    # return result
    await log_request(
        user_id=str(current_user.id),
        service_name="llm_chatbot",
        request_data={"prompt": data.prompt},
        response_data={"answer": result.get("answer")},
    )

    return result

   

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
    data: QueryRequest,
    current_user: User = Depends(get_current_active_user)
):
    payload = data.model_dump()
    payload["user_id"] = str(current_user.id)
    async def iter_sse():
        async with httpx.AsyncClient(timeout=None) as client:
            async with client.stream(
                "POST",
                f"{LLM_CHATBOT_URL}/api/query/stream",
                json=payload,
            ) as resp:
                resp.raise_for_status()
                async for chunk in resp.aiter_bytes():
                    yield chunk
    return StreamingResponse(
        iter_sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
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











