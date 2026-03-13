from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
from pdf2docx import Converter
from PIL import Image, ImageDraw, ImageFont
import os
import uuid
import pikepdf
import shutil
import zipfile
import io
import fitz
import subprocess
from fastapi_offline import FastAPIOffline

app = FastAPIOffline()

# CORS
origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)


def save_upload(file: UploadFile) -> str:
    path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_{file.filename}")
    with open(path, "wb") as f:
        shutil.copyfileobj(file.file, f)
    return path

@app.post("/convert/pdf-to-docx")
async def pdf_to_docx(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not file.filename.endswith(".pdf"):
        return {"error": "Only PDF files are supported."}

    input_path = save_upload(file)
    output_path = input_path.replace(".pdf", ".docx")

    try:
        cv = Converter(input_path)
        cv.convert(output_path, start=0, end=None)
        cv.close()

        background_tasks.add_task(os.remove, output_path)
        return FileResponse(
            output_path,
            filename=os.path.basename(output_path),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    finally:
        os.remove(input_path)


@app.post("/convert/docx-to-pdf")
async def docx_to_pdf_endpoint(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not file.filename.endswith(".docx"):
        return {"error": "Only DOCX files are supported."}

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    input_path = os.path.join(UPLOAD_DIR, file.filename)
    output_path = input_path.replace(".docx", ".pdf")

    with open(input_path, "wb") as f:
        f.write(file.file.read())

    try:
        subprocess.run([
            "soffice",
            "--headless",
            "--convert-to", "pdf",
            "--outdir", os.path.dirname(input_path),
            input_path
        ], check=True)

        background_tasks.add_task(os.remove, output_path)

        return FileResponse(output_path, filename=os.path.basename(output_path), media_type="application/pdf")
    
    except:
        return {"error": "Conversion from docx to PDF failed"}

    finally:
        os.remove(input_path)


@app.post("/pdf/compress")
async def compress_pdf(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not file.filename.lower().endswith(".pdf"):
        return {"error": "Only PDF files are supported."}
    
    input_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}.pdf")
    output_path = input_path.replace(".pdf", "_compressed.pdf")
    
    with open(input_path, "wb") as f:
        f.write(await file.read())
    
    try:
        gs_command = [
            "gs",
            "-sDEVICE=pdfwrite",
            "-dCompatibilityLevel=1.4",
            "-dPDFSETTINGS=/ebook",  # Lowered to 72 DPI for max compression
            "-dNOPAUSE", "-dQUIET", "-dBATCH",
            "-dColorImageResolution=72",
            "-dGrayImageResolution=72",
            "-dMonoImageResolution=72",
            "-dDownsampleColorImages=true",
            "-dDownsampleGrayImages=true",
            "-dDownsampleMonoImages=true",
            "-dAutoFilterColorImages=false",
            "-dColorImageFilter=/DCTEncode", # Force JPEG
            "-dAutoFilterGrayImages=false",
            "-dGrayImageFilter=/DCTEncode", # Force JPEG
            "-dJPEGQ=75", # Quality factor (1-100), 75 is a good sweet spot
            f"-sOutputFile={output_path}",
            input_path
        ]
        
        result = subprocess.run(gs_command, capture_output=True, text=True)
        
        if result.returncode != 0:
            return {"error": f"Compression failed: {result.stderr}"}

        original_size = os.path.getsize(input_path)
        compressed_size = os.path.getsize(output_path)
        
        if compressed_size >= original_size:
            shutil.copyfile(input_path, output_path)
            compressed_size = original_size
            
        ratio = (1 - compressed_size / original_size) * 100 if original_size else 0

        background_tasks.add_task(os.remove, output_path)
        
        return FileResponse(
            path=output_path,
            filename=f"compressed_{file.filename}",
            media_type="application/pdf",
            headers={
                "X-Original-Size": str(original_size),
                "X-Compressed-Size": str(compressed_size),
                "X-Compression-Ratio": f"{ratio:.2f}%"
            },
        )
    
    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)
        return {"error": f"Compression failed: {str(e)}"}
    
    finally:
        if os.path.exists(input_path):
            os.remove(input_path)
            
            
@app.post("/pdf/add-password")
async def add_password_pdf(file: UploadFile = File(...), password: str = Form(...), background_tasks: BackgroundTasks = None):
    input_path = save_upload(file)
    output_path = input_path.replace(".pdf", "_protected.pdf")

    try:
        with pikepdf.open(input_path) as pdf:
            pdf.save(
                output_path,
                encryption=pikepdf.Encryption(
                    owner=password,
                    user=password,
                    R=6,
                    allow=pikepdf.Permissions(extract=False, print_lowres=False, print_highres=False)
                )
            )

        background_tasks.add_task(os.remove, output_path)
        return FileResponse(output_path, filename=os.path.basename(output_path), media_type="application/pdf")
    finally:
        os.remove(input_path)


@app.post("/pdf/merge")
async def merge_pdfs(files: list[UploadFile] = File(...), background_tasks: BackgroundTasks = None):
    saved_files = [save_upload(f) for f in files]
    output_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_merged.pdf")

    try:
        merged = pikepdf.Pdf.new()
        for pdf_path in saved_files:
            with pikepdf.open(pdf_path) as src:
                merged.pages.extend(src.pages)
        merged.save(output_path)

        background_tasks.add_task(os.remove, output_path)
        return FileResponse(output_path, filename="merged.pdf", media_type="application/pdf")
    finally:
        for f in saved_files:
            os.remove(f)


@app.post("/convert/pdf-to-jpeg")
async def pdf_to_jpg_zip(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    input_path = save_upload(file)
    zip_buffer = io.BytesIO()

    with fitz.open(input_path) as doc:
        with zipfile.ZipFile(zip_buffer, "w") as zip_file:
            for page_num in range(len(doc)):
                page = doc.load_page(page_num)
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
                img_bytes = pix.tobytes("jpeg")
                zip_file.writestr(f"page_{page_num + 1}.jpg", img_bytes)

    zip_buffer.seek(0)

    if background_tasks:
        background_tasks.add_task(os.remove, input_path)

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="images.zip"'}
    )


@app.post("/convert/jpeg-to-pdf")
async def images_to_pdf(files: list[UploadFile] = File(...), background_tasks: BackgroundTasks = None):
    saved_files = [save_upload(f) for f in files]
    output_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_images.pdf")

    try:
        images = []
        for file_path in saved_files:
            img = Image.open(file_path)
            if img.mode in ("RGBA", "P"):
                img = img.convert("RGB")
            images.append(img)
        first_image, *rest_images = images
        first_image.save(output_path, save_all=True, append_images=rest_images)

        background_tasks.add_task(os.remove, output_path)
        return FileResponse(output_path, filename="images.pdf", media_type="application/pdf")
    finally:
        for f in saved_files:
            os.remove(f)


def ppt_to_pdf_libreoffice(input_path: str, output_dir: str):
    subprocess.run([
        "libreoffice", "--headless",
        "--convert-to", "pdf",
        "--outdir", output_dir,
        input_path
    ], check=True)


@app.post("/convert/ppt-to-pdf")
async def convert_ppt(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not (file.filename.lower().endswith(".pptx") or file.filename.lower().endswith(".ppt")):
        return {"error": "Only .pptx or .ppt files are supported"}

    input_path = save_upload(file)
    output_pdf_path = os.path.splitext(input_path)[0] + ".pdf"

    try:
        ppt_to_pdf_libreoffice(input_path, UPLOAD_DIR)
        if not os.path.exists(output_pdf_path):
            return {"error": "Conversion failed. Check LibreOffice installation."}

        background_tasks.add_task(os.remove, output_pdf_path)
        return FileResponse(output_pdf_path, filename=os.path.basename(output_pdf_path), media_type="application/pdf")
    finally:
        os.remove(input_path)