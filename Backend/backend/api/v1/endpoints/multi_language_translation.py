from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends, BackgroundTasks
from fastapi.responses import JSONResponse
import httpx
import structlog
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User

from api.v1.utils.logging_helper import track_service_utilization

logger = structlog.get_logger()

router = APIRouter()

MLT_TRANSLATE_TEXT_URL = "http://multi_language_translation:8003/translate-text/"
MLT_TRANSLATE_FILE_URL = "http://multi_language_translation:8003/translate-file/"


@router.post("/translate-text")
async def mlt_translate_text(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
    text: str = Form(...),
    src_lang: str | None = Form(None),
    tgt_lang: str = Form(...),
):
    payload = {
        "text": text,
        "tgt_lang": tgt_lang,
    }

    if src_lang:
        payload["src_lang"] = src_lang

    try:
        logger.info(
            "Proxying translate-text request",
            text_preview=text[:100],
            src_lang=src_lang or "auto-detect",
            tgt_lang=tgt_lang,
        )

        async with track_service_utilization(
            service_name="multi-language-translation",
            user_id=str(current_user.id),
            request_data=text,
            background_tasks=background_tasks
        ) as tracker:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    MLT_TRANSLATE_TEXT_URL,
                    data=payload,
                )

            logger.info(
                "Received translate-text response",
                status_code=response.status_code,
            )
            
            result = response.json()
            tracker.set_response(result.get("data", {}).get("translated_text", "Success"))

            return JSONResponse(
                status_code=response.status_code,
                content=response.json(),
            )

    except Exception as e:
        logger.exception("Translate-text proxy failed", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Translate Text failed: {str(e)}",
        )


@router.post("/translate-file")
async def mlt_translate_file(
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
    file: UploadFile = File(...),
    src_lang: str | None = Form(None),
    tgt_lang: str = Form(...),
):

    try:
        logger.info(
            "Proxying translate-file request",
            filename=file.filename,
            src_lang=src_lang or "auto-detect",
            tgt_lang=tgt_lang,
        )

        form_data = {"tgt_lang": tgt_lang}
        if src_lang:
            form_data["src_lang"] = src_lang

        files = {
            "file": (
                file.filename,
                file.file, 
                file.content_type,
            )
        }

        async with track_service_utilization(
            service_name="multi-language-translation-file",
            user_id=str(current_user.id),
            request_data=file.filename,
            background_tasks=background_tasks
        ) as tracker:
            async with httpx.AsyncClient(timeout=300.0) as client:
                response = await client.post(
                    MLT_TRANSLATE_FILE_URL,
                    data=form_data,
                    files=files,
                )

            logger.info(
                "Received translate-file response",
                status_code=response.status_code,
            )

            result = response.json()
            tracker.set_response(result.get("data", {}).get("translated_text", "Success"))
            
            return JSONResponse(
                status_code=response.status_code,
                content=response.json(),
            )
    except Exception as e:
        logger.exception("Translate-file proxy failed", error=str(e))
        raise HTTPException(
            status_code=500,
            detail=f"Translate File failed: {str(e)}",
        )