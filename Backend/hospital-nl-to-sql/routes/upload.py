import logging
import os
import uuid
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile

from auth import require_hospital_admin
from config import UPLOAD_DIR
from database import is_file_processed, mark_file_as_processed
from models.models import User

logger = logging.getLogger("medical")
router = APIRouter(prefix="/admin", tags=["upload"])

# ── Pipeline (optional) ────────────────────────────────────────
try:
    from data_cleaning_pipeline import run_pipeline_for_files
    PIPELINE_AVAILABLE = True
    logger.info("Data cleaning pipeline loaded successfully")
except ImportError as e:
    PIPELINE_AVAILABLE = False
    logger.warning(f"Data cleaning pipeline not available: {e}")

    def run_pipeline_for_files(files):
        return {
            "status": "partial",
            "rows_processed": 0,
            "message": f"Files saved but pipeline not available. Files: {files}",
            "audit_logs": ["Pipeline module not available"],
        }


@router.post("/upload")
async def hospital_admin_upload(
    files: List[UploadFile] = File(...),
    current_user: User = Depends(require_hospital_admin),
):
    """Upload Excel documents for hospital data ingestion (admin only)"""
    saved_paths = []

    try:
        print(f"Received {len(files)} files for hospital upload")
        processed_files = []
        for file in files:
            if not file.filename.endswith((".xlsx", ".xls")):
                raise HTTPException(
                    status_code=400,
                    detail=f"{file.filename} is not an Excel file (.xlsx or .xls)",
                )

            if await is_file_processed(file.filename):
                logger.warning(
                    f"File {file.filename} has already been ingested. Skipping."
                )
                continue

            unique_name = f"{uuid.uuid4()}_{file.filename}"
            file_path = UPLOAD_DIR / unique_name

            with open(file_path, "wb") as f:
                content = await file.read()
                f.write(content)
            saved_paths.append(str(file_path))
            processed_files.append(file.filename)
            print(f"Saved to: {file_path}")

        if not saved_paths:
            return {
                "success": True,
                "message": "All uploaded files were already processed. No new data ingested.",
                "processing_result": {"status": "skipped", "rows_processed": 0},
            }

        if PIPELINE_AVAILABLE:
            result = run_pipeline_for_files(saved_paths)
            print(f"Hospital ingestion complete: {result}")

            rows_per_file = (
                result.get("rows_processed", 0) // len(processed_files)
                if processed_files
                else 0
            )
            for fname in processed_files:
                await mark_file_as_processed(fname, rows_per_file, str(current_user.id))
        else:
            result = {
                "status": "partial",
                "rows_processed": 0,
                "message": "Files saved but pipeline not available",
                "audit_logs": ["Pipeline module not imported"],
            }

        return {
            "success": True,
            "message": (
                f"Ingested {len(processed_files)} new files. "
                f"{len(files) - len(processed_files)} duplicates skipped."
            ),
            "processing_result": result,
        }

    except Exception as e:
        print(f"ERROR in hospital upload: {type(e).__name__}: {str(e)}")
        import traceback

        traceback.print_exc()

        for path in saved_paths:
            if os.path.exists(path):
                os.remove(path)

        logger.error(f"Hospital upload failed: {type(e).__name__}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="File processing failed. Please try again.")
