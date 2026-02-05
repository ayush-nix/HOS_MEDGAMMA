from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, status
from typing import Optional
import httpx
import os

from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User

router = APIRouter()

SUMMARISER_URL = "http://summarizer:8007"

LOGGER_URL = "http://logger:9000/log"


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
            
            
@router.post("/summarise")
async def summarize_proxy(
    file: Optional[UploadFile] = File(None),
    text_input: Optional[str] = Form(None),
    user_prompt: str = Form("Summarize the content concisely."),
    word_count: int = Form(200),
    num_paragraphs: int = Form(2),
    current_user: User = Depends(get_current_active_user),
):
    if not file and not text_input:
        raise HTTPException(
            status_code=400,
            detail="You must provide either a file or text input.",
        )

    data = {
        "user_prompt": user_prompt,
        "word_count": str(word_count),
        "num_paragraphs": str(num_paragraphs),
    }

    if text_input:
        data["text_input"] = text_input

    files = None
    if file and file.filename:
        files = [
            (
                "file",
                (file.filename, await file.read(), file.content_type),
            )
        ]

    async with httpx.AsyncClient(timeout=600) as client:
        response = await client.post(
            f"{SUMMARISER_URL}/summarize/",
            data=data,
            files=files,
        )

    if response.status_code != 200:
        raise HTTPException(
            status_code=response.status_code,
            detail=response.text,
        )

    result = response.json()
    
    await log_request(
        user_id=str(current_user.id),
        service_name="summariser",
        request_data={
            "word_count": word_count,
            "prompt": user_prompt
        },
        response_data= result.get("summary"),
    )
    
    return result