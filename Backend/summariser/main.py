from fastapi import UploadFile, File, Form
from fastapi.responses import JSONResponse
from typing import Optional
import os
import tempfile
import logging
import hashlib
import time
from fastapi.middleware.cors import CORSMiddleware
from fastapi_offline import FastAPIOffline

from summary import DocumentSummarizer  

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPIOffline()
summarizer = DocumentSummarizer()

# Cache: file content hash -> (timestamp, extracted text)
file_text_cache = {}
CACHE_TTL = 3600  # 1 hour in seconds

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

@app.post("/summarize/")
async def summarize(
    file: Optional[UploadFile] = File(None),
    text_input: Optional[str] = Form(None),
    user_prompt: str = Form("Summarize the content concisely."),
    word_count: int = Form(200, description="Target word count"),
):
    temp_path = None
    try:
        if file:
            logger.info(f"Received file for summarization: {file.filename}")
            file_bytes = await file.read()
            file_hash = hashlib.md5(file_bytes).hexdigest()

            if file_hash in file_text_cache:
                cached_time, cached_text = file_text_cache[file_hash]
                if time.time() - cached_time < CACHE_TTL:
                    logger.info(f"Cache HIT for file {file.filename} (hash: {file_hash})")
                    text_input = cached_text
                else:
                    logger.info(f"Cache EXPIRED for file {file.filename} (hash: {file_hash})")
                    del file_text_cache[file_hash]
                    with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as tmp:
                        tmp.write(file_bytes)
                        temp_path = tmp.name
            else:
                logger.info(f"Cache MISS for file {file.filename} (hash: {file_hash})")
                with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as tmp:
                    tmp.write(file_bytes)
                    temp_path = tmp.name
        elif text_input:
            logger.info(f"Received text input for summarization (length: {len(text_input)})")
        else:
            logger.warning("Summarize request received with neither file nor text_input")

        if temp_path:  
            summary = summarizer.generate_summary(
                document_path=temp_path,
                text_input=None,
                user_prompt=user_prompt,
                word_count=word_count,
                file_hash=file_hash,
                file_cache=file_text_cache,
            )
        elif text_input:  
            summary = summarizer.generate_summary(
                document_path=None,
                text_input=text_input,
                user_prompt=user_prompt,
                word_count=word_count,
            )
        else:  
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "error": "You must provide either a file or text input.",
                    "summary": ""
                }
            )

        logger.info("Summary generation completed successfully")
        return JSONResponse(content={"success": True, "summary": summary})

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
