from fastapi import APIRouter, UploadFile, File, Form, Depends, BackgroundTasks
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from api.v1.utils.logging_helper import track_service_utilization
import httpx
import structlog

logger = structlog.get_logger()
router = APIRouter()
SPEECH_SERVICE_URL = "http://speech-to-text:8002/api/speech-to-text/"


@router.post("/speech-to-text/")
async def speech_to_text(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = BackgroundTasks(),
    current_user: User = Depends(get_current_active_user)
):
    async with track_service_utilization(
        service_name="speech_to_text",
        user_id=str(current_user.id),
        request_data={"filename": file.filename, "content_type": file.content_type},
        background_tasks=background_tasks
    ) as tracker:
        try:
            logger.info(
                "Proxying request to speech service",
                filename=file.filename,
                content_type=file.content_type,
            )

            async with httpx.AsyncClient() as client:
                files = {"file": (file.filename, await file.read(), file.content_type)}
                response = await client.post(SPEECH_SERVICE_URL, files=files)

            logger.info(
                "Received response from speech service", status_code=response.status_code
            )
            
            tracker.set_response({"status_code": response.status_code})
            return response.json()

        except httpx.RequestError as e:
            logger.exception("Failed to contact speech service", error=str(e))
            tracker.set_response({"error": "SPEECH_SERVICE_UNAVAILABLE"})
            return {
                "success": False,
                "message": "Could not reach speech service.",
                "error": "SPEECH_SERVICE_UNAVAILABLE",
            }

        except Exception as e:
            logger.exception("Unexpected proxy error", error=str(e))
            tracker.set_response({"error": "PROXY_ERROR"})
            return {
                "success": False,
                "message": f"Unexpected proxy error: {str(e)}",
                "error": "PROXY_ERROR",
            }
