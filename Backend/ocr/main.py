import os
import shutil
import tempfile
import requests

from fastapi import UploadFile, File, HTTPException
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi_offline import FastAPIOffline
from fastapi.middleware.cors import CORSMiddleware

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

ALLOWED_EXTENSIONS = {
    ".pdf", ".txt", ".doc", ".docx",
    ".jpg", ".jpeg", ".png"
}

# old ocr
@app.post("/old-ocr")
async def old_ocr(file: UploadFile = File(...)):
    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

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
async def ocr(file: UploadFile = File(...)):
    validate_file(file.filename)

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        with open(temp_path, "rb") as f:
            response = requests.post(
                OCR_URL,
                files={"file": (file.filename, f, file.content_type)},
            )

        os.remove(temp_path)

        if response.status_code != 200:
            raise HTTPException(
                status_code=502,
                detail=f"OCR failed: {response.text}"
            )

        return PlainTextResponse(
            content=response.text,
            media_type="text/markdown", 
        )

    except requests.exceptions.RequestException as e:
        raise HTTPException(status_code=503, detail=str(e))

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
