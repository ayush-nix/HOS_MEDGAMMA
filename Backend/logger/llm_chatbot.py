from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, status
from pydantic import BaseModel
import httpx
import os
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from fastapi.responses import StreamingResponse
from typing import List
import asyncio

router = APIRouter()

LLM_CHATBOT_URL = os.getenv("LLM_CHATBOT_URL", "http://host.docker.internal:8001")
LOGGER_URL = "http://host.docker.internal:9000/log"

@router.get("/models/")
async def get_models():
    """Return available models"""
    async with httpx.AsyncClient(timeout=60) as client:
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
    answer = None
    async with httpx.AsyncClient(timeout=60) as client:
        try:
            response = await client.post(
                f"{LLM_CHATBOT_URL}/api/query",
                json=data.model_dump()
            )
            response.raise_for_status()
            result = response.json()
            answer = result.get("answer")
        except Exception as e:
            answer_text = "LLM service temporarily unavailable. Please try again."            

    await log_request(
        user_id=str(current_user.id),
        service_name="llm_chatbot",
        request_data={"prompt": data.prompt},
        response_data={"answer": answer},
    )

    return result


@router.get("/history/")
async def get_user_history(current_user: User = Depends(get_current_active_user)):
    print('hello')
    user_id = str(current_user.id)
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.get(f"{LLM_CHATBOT_URL}/api/history?user_id={user_id}")
        response.raise_for_status()
        result = response.json()
    return result


@router.delete("/delete/")
async def get_user_history(chat_id: str, current_user: User = Depends(get_current_active_user)):
    user_id = str(current_user.id)
    async with httpx.AsyncClient(timeout=60) as client:
        response = await client.delete(f"{LLM_CHATBOT_URL}/api/chat_sessions/{chat_id}")
        response.raise_for_status()
        result = response.json()
    return result
