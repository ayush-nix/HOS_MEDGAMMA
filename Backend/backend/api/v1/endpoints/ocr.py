"""
OCR Proxy Endpoint with Analytics Tracking

This module provides a proxy to the OCR service with response time tracking
for the analytics dashboard.
"""

import os
import httpx
import shutil
import tempfile
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from fastapi.responses import PlainTextResponse, JSONResponse
from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from api.v1.utils.logging_helper import track_service_utilization

router = APIRouter()

OCR_SERVICE_URL = os.getenv("OCR_SERVICE_URL", "http://ocr:8010/ocr")

ALLOWED_EXTENSIONS = {
    ".pdf", ".txt", ".doc", ".docx",
    ".jpg", ".jpeg", ".png"
}


def validate_file(filename: str):
    """Validate file extension."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ext}. Allowed: {', '.join(ALLOWED_EXTENSIONS)}"
        )


@router.post("/ocr")
async def ocr_proxy(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user)
):
    """
    Proxy OCR request to OCR service with analytics tracking.
    
    - Tracks response time
    - Logs service utilization
    - Returns extracted text as markdown
    """
    validate_file(file.filename)

    try:
        # Save uploaded file temporarily
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=os.path.splitext(file.filename)[1]
        ) as tmp:
            temp_path = tmp.name
            shutil.copyfileobj(file.file, tmp)

        async with track_service_utilization(
            service_name="ocr",
            user_id=str(current_user.id),
            request_data={"filename": file.filename, "content_type": file.content_type},
            background_tasks=background_tasks
        ) as tracker:
            # Forward to OCR service
            async with httpx.AsyncClient(timeout=300.0) as client:
                with open(temp_path, "rb") as f:
                    files = {"file": (file.filename, f, file.content_type)}
                    response = await client.post(
                        OCR_SERVICE_URL,
                        files=files,
                        timeout=300.0
                    )
            
            if response.status_code != 200:
                raise HTTPException(
                    status_code=502,
                    detail=f"OCR service failed: {response.text}"
                )
            
            # Track successful response
            tracker.set_response({
                "status_code": response.status_code,
                "content_length": len(response.text)
            })
            
            # Return the OCR result (JSON with ocr_text and cleaned_text)
            try:
                result = response.json()
                return JSONResponse(content=result)
            except Exception:
                return PlainTextResponse(
                    content=response.text,
                    media_type="text/markdown",
                )

    except httpx.RequestError as e:
        raise HTTPException(status_code=503, detail=f"OCR service unavailable: {str(e)}")
    
    except HTTPException:
        raise
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OCR processing failed: {str(e)}")
    
    finally:
        # Cleanup temp file
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except:
            pass
