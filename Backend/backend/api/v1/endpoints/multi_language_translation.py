from fastapi import APIRouter, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import JSONResponse
import httpx
import structlog
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User

logger = structlog.get_logger()

router = APIRouter()

MLT_TRANSLATE_TEXT_URL = "http://multi_language_translation:8003/translate-text/"
MLT_TRANSLATE_FILE_URL = "http://multi_language_translation:8003/translate-file/"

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


@router.post("/translate-text")
async def mlt_translate_text(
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

        await log_request(
            user_id=str(current_user.id),
            service_name="multi-language-translation",
            request_data=text,
            response_data=result.get("data").get("translated_text")
        )

        return JSONResponse(
            status_code=response.status_code,
            content=response.json(),
        )

    except Exception as e:
        logger.exception("Translate-text proxy failed", error=str(e))
        
        await log_request(
            user_id=str(current_user.id),
            service_name="multi-language-translation",
            request_data=text,
            response_data=f"Translate Text failed: {str(e)}"
        )
        
        raise HTTPException(
            status_code=500,
            detail=f"Translate Text failed: {str(e)}",
        )


@router.post("/translate-file")
async def mlt_translate_file(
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

        async with httpx.AsyncClient(timeout=120) as client:
            response = await client.post(
                MLT_TRANSLATE_FILE_URL,
                data=form_data,
                files=files,
            )

        logger.info(
            "Received translate-file response",
            status_code=response.status_code,
        )

        if response.status_code != 200:
            logger.warning(
                "Translate-file failed",
                status_code=response.status_code,
                error=response.text,
            )

        result = response.json()

        await log_request(
            user_id=str(current_user.id),
            service_name="multi-language-translation",
            request_data=file.filename,
            response_data=result.get("data").get("translated_text")
        )
        
        return JSONResponse(
            status_code=response.status_code,
            content=response.json(),
        )

    except Exception as e:
        logger.exception("Translate-file proxy failed", error=str(e))
        
        await log_request(
            user_id=str(current_user.id),
            service_name="multi-language-translation",
            request_data=file.filename,
            response_data=f"Translate File failed: {str(e)}"
        )
        
        raise HTTPException(
            status_code=500,
            detail=f"Translate File failed: {str(e)}",
        )