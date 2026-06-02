from fastapi import FastAPI, UploadFile, File, Form, BackgroundTasks
from fastapi.responses import FileResponse, StreamingResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi import Request
from pdf2docx import Converter
from PIL import Image, ImageDraw, ImageFont
import json
import os
import uuid
import pikepdf
import shutil
import zipfile
import io
import fitz
import subprocess
from fastapi_offline import FastAPIOffline
from starlette.background import BackgroundTask

app = FastAPIOffline()
from pdf_ip_watermark import (
    build_ip_watermark_text,
    resolve_client_ip,
    watermark_pdf_to_temp_copy,
)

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


def _pdf_download_response(pdf_path: str, filename: str, request: Request):
    source_ip = resolve_client_ip(request)
    watermark_text = build_ip_watermark_text(source_ip)
    watermarked_pdf_path = watermark_pdf_to_temp_copy(pdf_path, watermark_text)
    return FileResponse(
        watermarked_pdf_path,
        filename=filename,
        media_type="application/pdf",
        background=BackgroundTask(os.remove, watermarked_pdf_path),
    )

@app.post("/convert/pdf-to-docx")
async def pdf_to_docx(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PDF file only."}
        )

    input_path = save_upload(file)
    output_path = input_path.replace(".pdf", ".docx")

    try:
        cv = Converter(input_path)
        cv.convert(output_path, start=0, end=None)
        cv.close()
        if background_tasks:
            background_tasks.add_task(os.remove, output_path)
        return FileResponse(
            output_path,
            filename=os.path.basename(output_path),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    finally:
        os.remove(input_path)


@app.post("/convert/docx-to-pdf")
async def docx_to_pdf_endpoint(file: UploadFile = File(...), background_tasks: BackgroundTasks = None, request: Request = None):
    allowedextension = (".docx", ".doc")
    if not file.filename.lower().endswith(allowedextension):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a DOCX file only."}
        )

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

        return _pdf_download_response(output_path, os.path.basename(output_path), request)
    
    except Exception as e:
        return JSONResponse(
            status_code=500,
            content={"error": f"Conversion from DOCX to PDF failed: {str(e)}"}
        )

    finally:
        if os.path.exists(input_path):
            os.remove(input_path)


@app.post("/pdf/compress")
async def compress_pdf(file: UploadFile = File(...), background_tasks: BackgroundTasks = None, request: Request = None):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PDF file only."}
        )
    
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
        
        response = _pdf_download_response(output_path, f"compressed_{file.filename}", request)
        response.headers["X-Original-Size"] = str(original_size)
        response.headers["X-Compressed-Size"] = str(compressed_size)
        response.headers["X-Compression-Ratio"] = f"{ratio:.2f}%"
        return response
    
    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)
        return {"error": f"Compression failed: {str(e)}"}
    
    finally:
        if os.path.exists(input_path):
            os.remove(input_path)
            
            
@app.post("/pdf/add-password")
async def add_password_pdf(file: UploadFile = File(...), password: str = Form(...), background_tasks: BackgroundTasks = None, request: Request = None):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PDF file only."}
        )
    
    input_path = save_upload(file)
    output_path = input_path.replace(".pdf", "_protected.pdf")
    watermarked_input_path = None

    try:
        source_ip = resolve_client_ip(request)
        watermark_text = build_ip_watermark_text(source_ip)
        watermarked_input_path = watermark_pdf_to_temp_copy(input_path, watermark_text)

        with pikepdf.open(watermarked_input_path) as pdf:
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
        return FileResponse(
            output_path,
            filename=os.path.basename(output_path),
            media_type="application/pdf",
        )

    finally:
        if watermarked_input_path and os.path.exists(watermarked_input_path):
            os.remove(watermarked_input_path)
        os.remove(input_path)


@app.post("/pdf/watermark")
async def add_watermark_pdf(file: UploadFile = File(...), text: str = Form(...), background_tasks: BackgroundTasks = None, request: Request = None):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PDF file only."}
        )
    
    input_path = save_upload(file)
    output_path = input_path.replace(".pdf", "_watermarked.pdf")

    try:
        doc = fitz.open(input_path)
        # Cache for watermark docs by (width, height, text)
        wm_cache = {}
        
        for page in doc:
            rect = page.rect
            cache_key = (rect.width, rect.height, text)
            
            if cache_key not in wm_cache:
                fontsize = rect.width / 10
                center = fitz.Point(rect.width / 2, rect.height / 2)
                # Estimate text width (Helvetica avg char width ≈ 0.6 × fontsize)
                text_width = len(text) * fontsize * 0.6
                start = fitz.Point(center.x - text_width / 2, center.y + fontsize / 2)
                
                wm_doc = fitz.open()
                wm_page = wm_doc.new_page(width=rect.width, height=rect.height)
                wm_page.insert_text(
                    start,
                    text,
                    fontsize=fontsize,
                    fontname="helv",
                    color=(0.5, 0.5, 0.5),
                    fill_opacity=0.3,
                    morph=(center, fitz.Matrix(45)),
                )
                wm_cache[cache_key] = wm_doc
            
            page.show_pdf_page(rect, wm_cache[cache_key], 0, overlay=True)

        doc.save(output_path)
        doc.close()
        # Close all cached wm docs
        for wm in wm_cache.values():
            wm.close()

        if background_tasks:
            background_tasks.add_task(os.remove, output_path)
        return _pdf_download_response(output_path, os.path.basename(output_path), request)
    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)
        return JSONResponse(status_code=500, content={"error": f"Failed to add watermark: {str(e)}"})
    finally:
        if os.path.exists(input_path):
            os.remove(input_path)


@app.post("/pdf/organize")
async def organize_pdf(
    files: list[UploadFile] = File(...),
    instructions: str = Form(...),
    background_tasks: BackgroundTasks = None,
    request: Request = None,
):
    # Validate all files are PDFs
    invalid_files = [f.filename for f in files if not f.filename.lower().endswith(".pdf")]
    if invalid_files:
        return JSONResponse(
            status_code=400,
            content={
                "error": f"Invalid file type(s) detected. Please upload PDF files only. Invalid files: {', '.join(invalid_files)}"
            }
        )
    
    saved_files = [save_upload(file) for file in files]
    output_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_organized.pdf")
    source_docs = []
    organized_doc = None

    try:
        try:
            organize_instructions = json.loads(instructions)
        except json.JSONDecodeError:
            return JSONResponse(
                status_code=400,
                content={"error": "Invalid organize instructions payload."}
            )

        if not isinstance(organize_instructions, list) or not organize_instructions:
            return JSONResponse(
                status_code=400,
                content={"error": "No organize instructions were provided."}
            )

        source_docs = [fitz.open(path) for path in saved_files]
        organized_doc = fitz.open()

        for item in organize_instructions:
            if not isinstance(item, dict):
                return JSONResponse(
                    status_code=400,
                    content={"error": "Each organize instruction must be an object."}
                )

            file_idx = item.get("fileIdx")
            page_idx = item.get("pageIdx")
            rotation = item.get("rotation", 0)

            if not isinstance(file_idx, int) or file_idx < 0 or file_idx >= len(source_docs):
                return JSONResponse(
                    status_code=400,
                    content={"error": f"Invalid source file index: {file_idx}."}
                )

            if not isinstance(page_idx, int) or page_idx < 0 or page_idx >= source_docs[file_idx].page_count:
                return JSONResponse(
                    status_code=400,
                    content={"error": f"Invalid page index: {page_idx}."}
                )

            try:
                normalized_rotation = int(rotation) % 360
            except (TypeError, ValueError):
                return JSONResponse(
                    status_code=400,
                    content={"error": f"Invalid page rotation: {rotation}."}
                )

            if normalized_rotation not in (0, 90, 180, 270):
                return JSONResponse(
                    status_code=400,
                    content={"error": "Page rotation must be one of 0, 90, 180, or 270 degrees."}
                )

            organized_doc.insert_pdf(source_docs[file_idx], from_page=page_idx, to_page=page_idx)

            if normalized_rotation:
                inserted_page = organized_doc.load_page(organized_doc.page_count - 1)
                inserted_page.set_rotation(normalized_rotation)

        if organized_doc.page_count == 0:
            return JSONResponse(
                status_code=400,
                content={"error": "No pages were added to the organized PDF."}
            )

        organized_doc.save(output_path, garbage=3, deflate=True)

        if background_tasks:
            background_tasks.add_task(os.remove, output_path)

        return _pdf_download_response(output_path, "organized.pdf", request)

    except Exception as e:
        if os.path.exists(output_path):
            os.remove(output_path)

        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to organize PDF: {str(e)}"}
        )

    finally:
        if organized_doc is not None:
            organized_doc.close()

        for doc in source_docs:
            doc.close()

        for file_path in saved_files:
            if os.path.exists(file_path):
                os.remove(file_path)


@app.post("/pdf/merge")
async def merge_pdfs(files: list[UploadFile] = File(...), background_tasks: BackgroundTasks = None, request: Request = None):
    # Validate all files are PDFs
    invalid_files = [f.filename for f in files if not f.filename.lower().endswith(".pdf")]
    if invalid_files:
        return JSONResponse(
            status_code=400,
            content={
                "error": f"Invalid file type(s) detected. Please upload PDF files only. Invalid files: {', '.join(invalid_files)}"
            }
        )
    
    saved_files = [save_upload(f) for f in files]
    output_path = os.path.join(UPLOAD_DIR, f"{uuid.uuid4()}_merged.pdf")

    try:
        merged = pikepdf.Pdf.new()
        protected_files = []
        
        for idx, pdf_path in enumerate(saved_files):
            filename = files[idx].filename
            try:
                # Try opening the PDF normally first
                with pikepdf.open(pdf_path) as src:
                    merged.pages.extend(src.pages)
            except pikepdf.PasswordError:
                # File is password-protected
                protected_files.append(filename)
            except Exception as e:
                # Other errors while processing
                for f in saved_files:
                    if os.path.exists(f):
                        os.remove(f)
                return JSONResponse(
                    status_code=400,
                    content={
                        "error": f"Error processing PDF '{filename}': {str(e)}"
                    }
                )
        
        # If any files were protected, return error
        if protected_files:
            for f in saved_files:
                if os.path.exists(f):
                    os.remove(f)
            
            protected_list = ", ".join(protected_files)
            return JSONResponse(
                status_code=400,
                content={
                    "error": f"Cannot merge: The following PDF(s) are password-protected: {protected_list}. Please remove password protection from these files and try again.",
                    "protected_files": protected_files
                }
            )
        
        # Save merged PDF
        merged.save(output_path)

        if background_tasks:
            background_tasks.add_task(os.remove, output_path)
        
        return _pdf_download_response(output_path, "merged.pdf", request)
    
    except Exception as e:
        # Catch any unexpected errors
        for f in saved_files:
            if os.path.exists(f):
                os.remove(f)
        return JSONResponse(
            status_code=500,
            content={
                "error": f"Merge operation failed: {str(e)}"
            }
        )
    finally:
        for f in saved_files:
            if os.path.exists(f):
                os.remove(f)


@app.post("/convert/pdf-to-jpeg")
async def pdf_to_jpg_zip(file: UploadFile = File(...), background_tasks: BackgroundTasks = None):
    if not file.filename.lower().endswith(".pdf"):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PDF file only."}
        )
    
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
async def images_to_pdf(files: list[UploadFile] = File(...), background_tasks: BackgroundTasks = None, request: Request = None):
    # Validate all files are supported image formats
    supported_extensions = ('.jpg', '.jpeg', '.png', '.gif', '.bmp', '.webp')
    invalid_files = [f.filename for f in files if not f.filename.lower().endswith(supported_extensions)]
    if invalid_files:
        return JSONResponse(
            status_code=400,
            content={
                "error": f"Invalid file type(s) detected. Please upload image files only (JPG, JPEG, PNG, GIF, BMP, WebP). Invalid files: {', '.join(invalid_files)}"
            }
        )
    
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
        return _pdf_download_response(output_path, "images.pdf", request)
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
async def convert_ppt(file: UploadFile = File(...), background_tasks: BackgroundTasks = None, request: Request = None):
    if not (file.filename.lower().endswith(".pptx") or file.filename.lower().endswith(".ppt")):
        return JSONResponse(
            status_code=400,
            content={"error": "Invalid file type. Please upload a PPT or PPTX file only."}
        )

    input_path = save_upload(file)
    output_pdf_path = os.path.splitext(input_path)[0] + ".pdf"

    try:
        ppt_to_pdf_libreoffice(input_path, UPLOAD_DIR)
        if not os.path.exists(output_pdf_path):
            return {"error": "Conversion failed. Check LibreOffice installation."}

        background_tasks.add_task(os.remove, output_pdf_path)
        return _pdf_download_response(output_pdf_path, os.path.basename(output_pdf_path), request)
    finally:
        os.remove(input_path)
