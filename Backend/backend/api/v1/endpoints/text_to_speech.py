from fastapi import APIRouter, Form, Depends, BackgroundTasks
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from api.v1.utils.logging_helper import track_service_utilization
import httpx
import structlog

logger = structlog.get_logger()

router = APIRouter()

TTS_URL = "http://speech-to-text:8003/api/text-to-speech/"


@router.post("/text-to-speech/")
async def text_to_speech(
    text: str = Form(...),
    voice: str = Form(
        ...,
        description="Available voices: British Male, British Female, Indian Male, Indian Female",
    ),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: User = Depends(get_current_active_user)
):
    data = {"text": text, "voice": voice}
    async with track_service_utilization(
        service_name="text_to_speech",
        user_id=str(current_user.id),
        request_data={"text_length": len(text), "voice": voice},
        background_tasks=background_tasks
    ) as tracker:
        try:
            logger.info(
                "Proxying text-to-speech request", text=text[:100], voice=voice
            )  # Limit log size for large text

            async with httpx.AsyncClient() as client:
                response = await client.post(TTS_URL, data=data)

            logger.info(
                "Received response from TTS service", status_code=response.status_code
            )
            
            tracker.set_response({"status_code": response.status_code})
            return response.json()

        except httpx.RequestError as e:
            logger.exception("Failed to contact TTS service", error=str(e))
            tracker.set_response({"error": "TTS_SERVICE_UNAVAILABLE"})
            return {
                "success": False,
                "message": "Could not reach TTS service.",
                "error": "TTS_SERVICE_UNAVAILABLE",
            }

        except Exception as e:
            logger.exception("Unexpected error in TTS proxy", error=str(e))
            tracker.set_response({"error": "TTS_PROXY_ERROR"})
            return {
                "success": False,
                "message": f"Unexpected error: {str(e)}",
                "error": "TTS_PROXY_ERROR",
            }
