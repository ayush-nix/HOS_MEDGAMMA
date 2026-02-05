from fastapi import APIRouter, UploadFile, File
import httpx
import structlog

logger = structlog.get_logger()
router = APIRouter()
SPEECH_SERVICE_URL = "http://localhost:8002/api/speech-to-text/"


@router.post("/speech-to-text/")
async def speech_to_text(file: UploadFile = File(...)):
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

        return response.json()

    except httpx.RequestError as e:
        logger.exception("Failed to contact speech service", error=str(e))
        return {
            "success": False,
            "message": "Could not reach speech service.",
            "error": "SPEECH_SERVICE_UNAVAILABLE",
        }

    except Exception as e:
        logger.exception("Unexpected proxy error", error=str(e))
        return {
            "success": False,
            "message": f"Unexpected proxy error: {str(e)}",
            "error": "PROXY_ERROR",
        }
