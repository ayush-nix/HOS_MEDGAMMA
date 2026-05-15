import os
import shutil
import tempfile
import json
import base64
import asyncio
import requests
import httpx

from fastapi import UploadFile, File, HTTPException, Request, BackgroundTasks
from fastapi.responses import FileResponse, PlainTextResponse, JSONResponse
from fastapi_offline import FastAPIOffline
from fastapi.middleware.cors import CORSMiddleware
from langchain_community.chat_models import ChatOllama
from langchain_core.messages import HumanMessage

from final_ocr import process_document


app = FastAPIOffline()

origins = [
    "http://localhost",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

OCR_URL = "http://152.160.6.33:8017/extract" #change
OLLAMA_BASE_URL = "http://172.17.0.1:11434"
LLM_MODEL = "llama3.1:8b"
LLM_CLEAN_TIMEOUT_SECONDS = 300

ALLOWED_EXTENSIONS = {
    ".pdf", ".txt", ".doc", ".docx",
    ".jpg", ".jpeg", ".png"
}

# ── Logging Helpers ────────────────────────────────────────────
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")
_logger_client = None


def _get_logger_client():
    global _logger_client
    if _logger_client is None:
        _logger_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    return _logger_client


def _extract_user_id(request: Request) -> str:
    token = request.cookies.get("access_token")
    if not token:
        return "anonymous"
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return str(payload.get("sub", "anonymous"))
    except Exception:
        return "anonymous"


def _truncate_to_words(text: str, max_words: int = 500) -> str:
    """Truncate text to a maximum number of words."""
    words = text.split()
    if len(words) <= max_words:
        return text
    return " ".join(words[:max_words]) + f"\n\n... (truncated, {len(words)} total words)"


def _format_file_size(size_bytes: int) -> str:
    """Format file size in human-readable form."""
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / (1024 * 1024):.1f} MB"


async def _log_request(user_id: str, service_name: str, request_data: str, response_data: str):
    try:
        await _get_logger_client().post(LOGGER_URL, json={
            "user_id": str(user_id),
            "service_name": service_name,
            "request": request_data,
            "response": response_data,
        })
    except Exception:
        pass


from langchain_core.messages import SystemMessage, HumanMessage
# Assuming ChatOllama and constants are imported elsewhere

def _clean_ocr_text_with_llm(extracted_text: str) -> str:
    llm = ChatOllama(model=LLM_MODEL, base_url=OLLAMA_BASE_URL, temperature=0)
    
    # SystemMessage gives the LLM its strict persona and rules
    system_instruction = """You are an expert text reconstruction engine. Your task is to comprehensively clean and restore OCR-extracted text.

CRITICAL INSTRUCTIONS:
1. Fix Broken Formatting: Remove arbitrary line breaks in the middle of sentences and stitch them back into coherent paragraphs. 
2. Correct OCR Misreads: Fix incorrectly recognized words based on the context of the sentence (e.g., "1" to "l", "rn" to "m").
3. Rebuild Structure: If you detect lists, bullet points, or headings that got jumbled, format them cleanly using standard Markdown.
4. Content Integrity: Do not change the author's meaning. Do not summarize or omit information.
5. No Yapping: Output ONLY the cleaned text. Do not include any conversational filler, introductory remarks, or explanations.
6. No Contextual Invention: Strictly reconstruct ONLY the words present in the source. Do not add boilerplate text, introductory sentences, or transition phrases (e.g., "We are pleased to...") to make the text sound more professional. If the input is a list of fragments, the output must remain a list of fragments."""

    # HumanMessage passes the actual data wrapped in delimiters
    human_payload = f"Clean the following OCR text:\n\n---\n{extracted_text}\n---"
    
    # Pass both messages to the model
    messages = [
        SystemMessage(content=system_instruction),
        HumanMessage(content=human_payload)
    ]
    
    cleaned_response = llm.invoke(messages)
    
    # Optional: strip() removes any accidental leading/trailing whitespace the LLM might generate
    return str(cleaned_response.content).strip()

# old ocr
@app.post("/old-ocr")
async def old_ocr(file: UploadFile = File(...), request: Request = None, background_tasks: BackgroundTasks = None):
    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        file_size = os.path.getsize(temp_path)
        file_ext = os.path.splitext(file.filename)[1].lower().lstrip(".")

        result = process_document(temp_path)
        os.remove(temp_path)

        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])

        md_path = result["output_files"].get("md")
        if not md_path or not os.path.exists(md_path):
            raise HTTPException(
                status_code=500,
                detail="Markdown file not generated."
            )

        # Log the request
        if request and background_tasks:
            user_id = _extract_user_id(request)
            total_pages = result.get("total_pages", "N/A")
            prompt_text = (
                f"**OCR Request**\n"
                f"**Filename:** {file.filename}\n"
                f"**File Type:** {file_ext.upper()}\n"
                f"**File Size:** {_format_file_size(file_size)}\n"
                f"**Pages:** {total_pages}"
            )
            with open(md_path, "r", encoding="utf-8", errors="replace") as f_md:
                extracted_text = f_md.read()
            answer_text = (
                f"**OCR Complete**\n"
                f"**Extracted Text:**\n---\n"
                f"{_truncate_to_words(extracted_text)}"
            )
            background_tasks.add_task(_log_request, user_id, "ocr", prompt_text, answer_text)

        return FileResponse(
            md_path,
            media_type="text/markdown",
            filename=os.path.basename(md_path),
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


def validate_file(filename: str):
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ext}"
        )


@app.post("/ocr", response_class=PlainTextResponse)
async def ocr(file: UploadFile = File(...), request: Request = None, background_tasks: BackgroundTasks = None):
    validate_file(file.filename)

    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        file_size = os.path.getsize(temp_path)
        file_ext = os.path.splitext(file.filename)[1].lower().lstrip(".")

        # Try remote OCR service first
        extracted_text = None
        try:
            with open(temp_path, "rb") as f:
                response = requests.post(
                    OCR_URL,
                    files={"file": (file.filename, f, file.content_type)},
                    timeout=120,
                )
            if response.status_code == 200:
                extracted_text = response.text
                print(f"✅ Remote OCR succeeded for {file.filename}")
            else:
                print(f"⚠️ Remote OCR returned {response.status_code}, falling back to pytesseract")
        except (requests.exceptions.ConnectionError, requests.exceptions.Timeout) as e:
            print(f"⚠️ Remote OCR unavailable ({e}), falling back to pytesseract")

        # Fallback: local pytesseract via process_document
        if extracted_text is None:
            try:
                result = process_document(temp_path, output_formats=["md"])
                if "error" in result:
                    raise HTTPException(status_code=500, detail=f"Fallback OCR failed: {result['error']}")

                md_path = result["output_files"].get("md")
                if not md_path or not os.path.exists(md_path):
                    raise HTTPException(status_code=500, detail="Fallback OCR: Markdown file not generated.")

                with open(md_path, "r", encoding="utf-8", errors="replace") as f_md:
                    extracted_text = f_md.read()

                # Clean up generated files
                for fmt_path in result.get("output_files", {}).values():
                    try:
                        if os.path.exists(fmt_path):
                            os.remove(fmt_path)
                    except Exception:
                        pass

                print(f"✅ Fallback pytesseract OCR succeeded for {file.filename}")
            except HTTPException:
                raise
            except Exception as e:
                raise HTTPException(status_code=500, detail=f"Fallback OCR failed: {str(e)}")

        # Run LLM cleaning in a worker thread so OCR request handling stays responsive.
        cleaned_text = ""
        try:
            cleaned_text = await asyncio.wait_for(
                asyncio.to_thread(_clean_ocr_text_with_llm, extracted_text),
                timeout=LLM_CLEAN_TIMEOUT_SECONDS,
            )
        except Exception as e:
            print(f"LLM cleaning failed: {type(e).__name__}: {e}")
            cleaned_text = extracted_text

        # Log the request
        if request and background_tasks:
            user_id = _extract_user_id(request)
            prompt_text = (
                f"**OCR Request**\n"
                f"**Filename:** {file.filename}\n"
                f"**File Type:** {file_ext.upper()}\n"
                f"**File Size:** {_format_file_size(file_size)}"
            )
            answer_text = (
                f"**OCR Complete**\n"
                f"**Extracted Text:**\n---\n"
                f"{_truncate_to_words(extracted_text)}"
            )
            background_tasks.add_task(_log_request, user_id, "ocr", prompt_text, answer_text)

        return JSONResponse(
            content={"ocr_text": extracted_text, "cleaned_text": cleaned_text},
        )

    except HTTPException:
        raise

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    finally:
        # Cleanup temp file
        try:
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass
