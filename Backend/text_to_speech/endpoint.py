from fastapi import APIRouter, Form
from fastapi.responses import FileResponse, JSONResponse
from pathlib import Path
import uuid
import threading
import time
from tts_service import TTSService
import structlog

logger = structlog.get_logger()

router = APIRouter()
tts_service = TTSService()

OUTPUT_DIR = Path("output")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def delete_file_after_delay(path: Path, delay_seconds: int = 60):
    def delayed_delete():
        time.sleep(delay_seconds)
        try:
            if path.exists():
                path.unlink()
                logger.info("Deleted file after delay", path=str(path))
        except Exception as e:
            logger.warning("File deletion failed", path=str(path), error=str(e))
    
    logger.info("Scheduled file deletion", path=str(path), delay_seconds=delay_seconds)
    threading.Thread(target=delayed_delete).start()


@router.post("/text-to-speech/", status_code=200)
async def text_to_speech(
    text: str = Form(...),
    voice: str = Form(..., description="Available voices: British Male, British Female, Indian Male, Indian Female"),
):
    try:
        if not text.strip():
            logger.info("Text validation failed: empty input", text=text, voice=voice)
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": "Text cannot be empty.",
                    "error": "EMPTY_TEXT"
                }
            )

        filename = f"tts_{uuid.uuid4().hex[:8]}.wav"
        output_path = OUTPUT_DIR / filename

        logger.info("Starting speech synthesis", text=text, voice=voice, output_path=str(output_path))
        try:
            tts_service.synthesize_speech(
                text=text,
                selected_voice=voice,
                output_path=str(output_path)
            )
        except Exception as tts_error:
            logger.error("Speech synthesis failed", error=str(tts_error), text=text, voice=voice)
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "message": str(tts_error),
                    "error": "TTS_SYNTHESIS_ERROR"
                }
            )

        if not output_path.exists():
            logger.error("Audio file generation failed", text=text, voice=voice, output_path=str(output_path))
            return JSONResponse(
                status_code=500,
                content={
                    "success": False,
                    "message": "Audio file was not generated successfully.",
                    "error": "FILE_GENERATION_ERROR"
                }
            )

        logger.info("Speech synthesis completed", output_file=str(output_path))
        delete_file_after_delay(output_path)

        return FileResponse(
            path=output_path,
            media_type="audio/wav",
            filename=filename
        )

    except Exception as e:
        logger.exception("Unexpected server error", error=str(e))
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": f"Internal server error: {str(e)}",
                "error": "TTS_SERVER_ERROR"
            }
        )
