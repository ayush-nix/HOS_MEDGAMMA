from fastapi import UploadFile, File, Form
from fastapi.responses import JSONResponse
from typing import Optional
import os
import shutil
import tempfile
from fastapi.middleware.cors import CORSMiddleware
from fastapi_offline import FastAPIOffline

from summary import DocumentSummarizer  

app = FastAPIOffline()
summarizer = DocumentSummarizer()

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
    num_paragraphs: int = Form(2, description="Target number of paragraphs"),
):
    
    temp_path = None
    try:
        if file:
            with tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(file.filename)[1]) as tmp:
                shutil.copyfileobj(file.file, tmp)
                temp_path = tmp.name

        if temp_path:  
            summary = summarizer.generate_summary(
                document_path=temp_path,
                text_input=None,
                user_prompt=user_prompt,
                word_count=word_count,
                num_paragraphs=num_paragraphs,
            )
        elif text_input:  
            summary = summarizer.generate_summary(
                document_path=None,
                text_input=text_input,
                user_prompt=user_prompt,
                word_count=word_count,
                num_paragraphs=num_paragraphs,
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

        return JSONResponse(content={"success": True, "summary": summary})

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)
