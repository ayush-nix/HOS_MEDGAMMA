from fastapi import UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse
from translation_service import TranslationService
from pathlib import Path
import shutil
import uuid
import logging
import structlog
from fastapi.middleware.cors import CORSMiddleware
from fastapi_offline import FastAPIOffline

# Configure logging to show in Docker logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)-8s] %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
    handlers=[logging.StreamHandler()]  # Output to stdout (Docker captures this)
)

# Configure structlog to use standard logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
    ],
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

app = FastAPIOffline()
translator = TranslationService()
# CORS
origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
UPLOAD_DIR = Path("input_files")
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

languages = {
    # Core 4 Languages
    "English": "en",
    "Hindi": "hi",
    "Urdu": "ur",
    "Chinese": "zh",

    # Extended Indian Languages
    "Tamil": "ta",
    "Malayalam": "ml",
    "Marathi": "mr",
    "Bengali": "bn",
    "Telugu": "te",
    "Gujarati": "gu",
    "Kannada": "kn",
    "Punjabi": "pa",
}


@app.get("/health", status_code=200)
async def health_check():
    """Health check endpoint"""
    return {"status": "healthy", "service": "multi_language_translation"}


@app.post("/translate-text/", status_code=200)
async def translate_text(
    text: str = Form(...),
    src_lang: str = Form(
        None,
        description="Source language (auto-detect if not provided). Available: " + ", ".join(languages.keys()),
    ),
    tgt_lang: str = Form(
        ...,
        description="Target language. Available: " + ", ".join(languages.keys()),
    ),
):
    try:
        src_lang_code = languages.get(src_lang) if src_lang else None
        tgt_lang_code = languages.get(tgt_lang, "en")

        logger.info(
            "Text translation started",
            text=text[:100],
            src_lang=src_lang_code if src_lang_code else "auto-detect",
            tgt_lang=tgt_lang_code,
        )

        result = translator.translate_text(
            text, src_lang=src_lang_code, tgt_lang=tgt_lang_code
        )
        if result.get("status") == "error":
            logger.warning("Text translation failed", error=result["error"])
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": result["error"],
                    "error": "TRANSLATION_ERROR",
                },
            )

        # Log detection info if available
        if "detection_info" in result:
            logger.info(
                "Language detected",
                detected_lang=result["detection_info"]["detected_language"],
                confidence=result["detection_info"]["detection_confidence"],
            )

        logger.info(
            "Text translation successful",
            translated_text=result.get("translated_text", "")[:100],
        )
        return JSONResponse(
            status_code=200,
            content={
                "success": True,
                "message": "Text translated successfully.",
                "data": {"translated_text": result.get("translated_text", "")},
            },
        )
    except Exception as e:
        logger.exception("Text translation exception", error=str(e))
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": f"Translation failed: {str(e)}",
                "error": "TEXT_TRANSLATION_EXCEPTION",
            },
        )


def cleanup_files(*file_paths):
    """Clean up temporary files."""
    for path in file_paths:
        try:
            if path and isinstance(path, (str, Path)):
                path = Path(path)
                if path.exists():
                    path.unlink()
                    logger.info("Temporary file deleted", path=str(path))
        except Exception as cleanup_error:
            logger.warning(
                "Failed to delete temporary file",
                path=str(path),
                error=str(cleanup_error),
            )


@app.post("/translate-file/", status_code=200)
async def translate_file(
    file: UploadFile = File(...),
    src_lang: str = Form(
        None,
        description="Source language (auto-detect if not provided). Available: " + ", ".join(languages.keys()),
    ),
    tgt_lang: str = Form(
        ...,
        description="Target language. Available: " + ", ".join(languages.keys()),
    ),
):
    input_filename = f"{uuid.uuid4().hex}_{file.filename}"
    input_path = UPLOAD_DIR / input_filename
    output_path = input_path.with_stem(input_path.stem + "_translated.txt")

    try:
        src_lang_code = languages.get(src_lang) if src_lang else None
        tgt_lang_code = languages.get(tgt_lang, "en")

        logger.info(
            "File translation started",
            input_file=str(input_path),
            src_lang=src_lang_code if src_lang_code else "auto-detect",
            tgt_lang=tgt_lang_code,
        )

        with open(input_path, "wb") as f:
            shutil.copyfileobj(file.file, f)

        result = translator.translate_file(
            str(input_path),
            str(output_path),
            src_lang=src_lang_code,
            tgt_lang=tgt_lang_code,
        )

        if result.get("status") == "error":
            logger.warning("File translation error", error=result["error"])
            raise HTTPException(status_code=400, detail=result["error"])

        logger.info("File translation result", result=result)

        final_output_path = Path(result.get("output_file") or output_path)
        if not final_output_path.exists():
            logger.error(
                "Translated output file not found", path=str(final_output_path)
            )
            raise HTTPException(status_code=500, detail="Translated file missing.")

        with open(final_output_path, "r", encoding="utf-8") as f:
            translated_text = f.read().strip()

        logger.info("File translation successful", output_file=str(final_output_path))
        logger.info("translated Text ", translated_text=translated_text)
        return {
            "success": True,
            "message": "Translation completed successfully.",
            "data": {"translated_text": translated_text},
        }

    except Exception as e:
        logger.exception("File translation exception", error=str(e))
        return JSONResponse(
            status_code=500,
            content={
                "success": False,
                "message": f"Translation failed: {str(e)}",
                "error": "TRANSLATION_EXCEPTION",
            },
        )

    finally:
        cleanup_files(
            input_path,
            output_path,
            result.get("output_file", "") if "result" in locals() else None,
        )