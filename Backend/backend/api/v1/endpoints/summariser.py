from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, status, BackgroundTasks
from typing import Optional
import httpx
import os
import logging
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from api.v1.utils.logging_helper import track_service_utilization

router = APIRouter()

# Set up logging
logger = logging.getLogger(__name__)

SUMMARISER_URL = "http://summarizer:8007"

            
@router.post("/summarise")
async def summarize_proxy(
    file: Optional[UploadFile] = File(None),
    text_input: Optional[str] = Form(None),
    user_prompt: str = Form("Summarize the content concisely."),
    word_count: int = Form(200),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: User = Depends(get_current_active_user),
):
    if not file and not text_input:
        logger.warning(f"Summarize request failed: No file or text input provided by user {current_user.id}")
        raise HTTPException(
            status_code=400,
            detail="You must provide either a file or text input.",
        )

    logger.info(f"Summarize request received from user {current_user.id}. Prompt: {user_prompt[:50]}...")

    async with track_service_utilization(
        service_name="summariser",
        user_id=str(current_user.id),
        request_data={
            "word_count": word_count,
            "prompt": user_prompt,
            "has_file": file is not None,
            "has_text_input": text_input is not None
        },
        background_tasks=background_tasks
    ) as tracker:
        data = {
            "user_prompt": user_prompt,
            "word_count": str(word_count),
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
            try:
                logger.info(f"Proxying request to summariser service: {SUMMARISER_URL}/summarize/")
                response = await client.post(
                    f"{SUMMARISER_URL}/summarize/",
                    data=data,
                    files=files,
                )
            except Exception as e:
                logger.error(f"Failed to connect to summariser service: {e}")
                tracker.set_response({"error": "SERVICE_UNAVAILABLE"})
                raise HTTPException(
                    status_code=500,
                    detail="Could not reach summarizer service",
                )

        if response.status_code != 200:
            logger.error(f"Summariser service returned error {response.status_code}: {response.text}")
            tracker.set_response({"error": f"HTTP_{response.status_code}"})
            raise HTTPException(
                status_code=response.status_code,
                detail=response.text,
            )

        result = response.json()
        logger.info(f"Summarization successful for user {current_user.id}")
        
        tracker.set_response({"summary_length": len(result.get("summary", ""))})
        return result