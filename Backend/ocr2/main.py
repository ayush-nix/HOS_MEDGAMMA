import os
import shutil
import tempfile
from fastapi import UploadFile, File, HTTPException
from final_ocr import process_document
from fastapi_offline import FastAPIOffline
from fastapi.middleware.cors import CORSMiddleware

from fastapi.responses import FileResponse

app = FastAPIOffline()
# List of origins allowed to make requests
origins = [
    "http://localhost",
    "http://localhost:3000",  # e.g., React frontend
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,            # or ["*"] to allow all
    allow_credentials=True,
    allow_methods=["*"],              # or specify ["GET", "POST", ...]
    allow_headers=["*"],              # or specify ["Content-Type", "Authorization"]
)

@app.post("/ocr")
async def process_file(file: UploadFile = File(...)):
    try:
        with tempfile.NamedTemporaryFile(
            delete=False, suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        result = process_document(temp_path)

        os.remove(temp_path)

        if "error" in result:
            raise HTTPException(status_code=400, detail=result["error"])
        md_path = result["output_files"].get("md")
        if not md_path or not os.path.exists(md_path):
            raise HTTPException(status_code=500, detail="Markdown file not generated.")

        return FileResponse(
            md_path, media_type="text/markdown", filename=os.path.basename(md_path)
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
