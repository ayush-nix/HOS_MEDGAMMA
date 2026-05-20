from fastapi import APIRouter, Depends, Query, HTTPException, Path, UploadFile, File, Form, Request
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import desc, func
from sqlalchemy.orm import attributes
from db.session import get_db  
from api.v1.auth.dependencies import get_current_active_user, admin_required
from api.v1.auth.models import User, Feedback  
from api.v1.auth.schemas import FeedbackCreate, FeedbackUpdate, FeedbackReply
from zoneinfo import ZoneInfo
from typing import Optional, List
from datetime import datetime
import os
import uuid
import shutil
from services import notification_service
from api.v1.utils.pdf_ip_watermark import (
    build_ip_watermark_text,
    resolve_client_ip,
    watermark_pdf_bytes,
)

IST = ZoneInfo("Asia/Kolkata")

# Directory for storing feedback attachments
FEEDBACK_ATTACHMENTS_DIR = "feedback_attachments"
os.makedirs(FEEDBACK_ATTACHMENTS_DIR, exist_ok=True)

router = APIRouter(prefix="/feedback")

def save_uploaded_file(file: UploadFile, feedback_id: int) -> str:
    """Save uploaded file and return the stored filename."""
    # Generate unique filename
    file_ext = os.path.splitext(file.filename)[1] if file.filename else ""
    unique_filename = f"{uuid.uuid4()}{file_ext}"
    file_path = os.path.join(FEEDBACK_ATTACHMENTS_DIR, str(feedback_id), unique_filename)
    
    # Create feedback-specific directory
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    # Save file
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    return unique_filename

def delete_feedback_attachments(feedback_id: int):
    """Delete all attachment files for a specific feedback."""
    feedback_dir = os.path.join(FEEDBACK_ATTACHMENTS_DIR, str(feedback_id))
    if os.path.exists(feedback_dir):
        try:
            shutil.rmtree(feedback_dir)
            return True
        except Exception as e:
            print(f"Error deleting attachments for feedback {feedback_id}: {str(e)}")
            return False
    return True

@router.post("/submit")
async def create_feedback(
    service_name: str = Form(...),
    message: str = Form(...),
    files: Optional[List[UploadFile]] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Create new feedback with optional file attachments."""
    feedback = Feedback(
        user_id=str(current_user.id),
        service_name=service_name,
        message=message,
    )

    db.add(feedback)
    await db.commit()
    await db.refresh(feedback)

    # Handle file uploads if any
    attachments = []
    if files:
        for file in files:
            if file.filename:
                stored_filename = save_uploaded_file(file, feedback.id)
                attachments.append({
                    "filename": file.filename,
                    "stored_filename": stored_filename,
                    "content_type": file.content_type or "application/octet-stream"
                })
    
    # Store attachments in conversation if any files were uploaded
    if attachments:
        feedback.conversation = [{
            "sender": "user",
            "message": message,
            "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
            "attachments": attachments
        }]
        attributes.flag_modified(feedback, "conversation")
        await db.commit()
        await db.refresh(feedback)

    # Notify admins about new feedback
    try:
        await notification_service.notify_feedback_submitted(
            db, feedback.id, str(current_user.id), service_name
        )
    except Exception as e:
        print(f"Notification error: {e}")

    return {
        "id": feedback.id,
        "message": "Feedback submitted successfully",
    }


@router.get("/get")
async def show_feedback(
    service: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    offset: Optional[int] = Query(None),
    limit: Optional[int] = Query(None)
):
    query = select(Feedback).order_by(desc(Feedback.created_at))

    if service:
        query = query.where(Feedback.service_name == service)
    
    if status:
        query = query.where(Feedback.status == status)
    
    
    if limit is not None:
        query = query.limit(limit)
        if offset is not None:
            query = query.offset(offset)
    # query = query.order_by(desc(Feedback.created_at)).offset(offset).limit(limit)

    result = await db.execute(query)
    fb = result.scalars().all()

    formatted_fb = [
        {
            "id": log.id,
            "user_id": log.user_id,
            "service_name": log.service_name,
            "message": log.message,
            "status": log.status or "Received",
            "conversation": log.conversation or [],
            "created_at": log.created_at.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for log in fb
    ]

    # Sort by most recent activity: last conversation message timestamp, or created_at if no conversation
    def get_last_activity_timestamp(item):
        conv = item.get("conversation")
        if isinstance(conv, list) and len(conv) > 0:
            last_message = conv[-1]
            if isinstance(last_message, dict):
                return last_message.get("timestamp", item["created_at"])
        return item["created_at"]
    
    formatted_fb.sort(key=get_last_activity_timestamp, reverse=True)

    return {"feedback": formatted_fb}


@router.put("/{feedback_id}/status")
async def update_feedback_status(
    feedback_id: int = Path(..., description="Feedback ID"),
    status: str = Form(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(admin_required)
):
    """Admin updates only the feedback status without adding a reply."""
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    feedback = result.scalar_one_or_none()
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    # Enforce status transition rules
    current_status = (feedback.status or "Received").strip()
    requested_status = (status or current_status).strip()

    allowed_transitions = {
        "Received": {"Received", "In Progress", "Resolved"},
        "In Progress": {"In Progress", "Resolved"},
        "Resolved": {"Resolved"},
    }
    if current_status not in allowed_transitions:
        current_status = "Received"
    if requested_status not in allowed_transitions[current_status]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status transition: '{current_status}' -> '{requested_status}'",
        )

    feedback.status = requested_status
    await db.commit()
    await db.refresh(feedback)
    
    # Notify user about status change
    try:
        await notification_service.notify_feedback_status_change(
            feedback.id, requested_status, feedback.user_id
        )
    except Exception as e:
        print(f"Notification error: {e}")
    
    return {
        "id": feedback.id,
        "status": feedback.status,
        "message": "Status updated successfully"
    }


@router.put("/{feedback_id}")
async def update_feedback(
    feedback_id: int = Path(..., description="Feedback ID"),
    status: str = Form(...),
    message: str = Form(...),
    files: Optional[List[UploadFile]] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(admin_required)
):
    """Admin updates feedback status and adds a reply with optional file attachments."""
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    feedback = result.scalar_one_or_none()
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    # Enforce status transition rules:
    # - "In Progress" should NOT be able to change to "Received"
    # - "Received" can change to "In Progress" or "Resolved"
    current_status = (feedback.status or "Received").strip()
    requested_status = (status or current_status).strip()

    allowed_transitions = {
        "Received": {"Received", "In Progress", "Resolved"},
        "In Progress": {"In Progress", "Resolved"},
        "Resolved": {"Resolved"},
    }
    if current_status not in allowed_transitions:
        # Normalize any unexpected historical values
        current_status = "Received"
    if requested_status not in allowed_transitions[current_status]:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status transition: '{current_status}' -> '{requested_status}'",
        )

    feedback.status = requested_status
    
    # Handle file uploads
    attachments = []
    if files:
        for file in files:
            if file.filename:
                stored_filename = save_uploaded_file(file, feedback_id)
                attachments.append({
                    "filename": file.filename,
                    "stored_filename": stored_filename,
                    "content_type": file.content_type or "application/octet-stream"
                })
    
    # Add admin reply to conversation
    # Create a new list to ensure SQLAlchemy detects the change
    conversation = list(feedback.conversation) if feedback.conversation else []
    conversation.append({
        "sender": "admin",
        "message": message,
        "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
        "attachments": attachments if attachments else None
    })
    feedback.conversation = conversation
    # Explicitly mark the field as modified for JSON fields
    attributes.flag_modified(feedback, "conversation")
    
    await db.commit()
    await db.refresh(feedback)
    
    # Notify user about admin reply
    try:
        await notification_service.notify_feedback_reply(
            feedback.id, "admin", str(current_user.id), feedback.user_id
        )
    except Exception as e:
        print(f"Notification error: {e}")
    
    return {
        "id": feedback.id,
        "status": feedback.status,
        "conversation": feedback.conversation,
        "message": "Feedback updated successfully"
    }


@router.post("/{feedback_id}/reply")
async def reply_to_feedback(
    feedback_id: int = Path(..., description="Feedback ID"),
    message: str = Form(...),
    files: Optional[List[UploadFile]] = File(None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """User replies to their own feedback with optional file attachments."""
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    feedback = result.scalar_one_or_none()
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    # Check if user owns this feedback
    if str(feedback.user_id) != str(current_user.id):
        raise HTTPException(status_code=403, detail="You can only reply to your own feedback")
    
    # Handle file uploads
    attachments = []
    if files:
        for file in files:
            if file.filename:
                stored_filename = save_uploaded_file(file, feedback_id)
                attachments.append({
                    "filename": file.filename,
                    "stored_filename": stored_filename,
                    "content_type": file.content_type or "application/octet-stream"
                })
    
    # Add user reply to conversation
    # Create a new list to ensure SQLAlchemy detects the change
    conversation = list(feedback.conversation) if feedback.conversation else []
    conversation.append({
        "sender": "user",
        "message": message,
        "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
        "attachments": attachments if attachments else None
    })
    feedback.conversation = conversation
    # Explicitly mark the field as modified for JSON fields
    attributes.flag_modified(feedback, "conversation")
    
    await db.commit()
    await db.refresh(feedback)
    
    # Notify admins about user reply
    try:
        await notification_service.notify_feedback_reply(
            feedback.id, "user", str(current_user.id), "admin", db
        )
    except Exception as e:
        print(f"Notification error: {e}")
    
    return {
        "id": feedback.id,
        "conversation": feedback.conversation,
        "message": "Reply added successfully"
    }


@router.get("/my-feedback")
async def get_my_feedback(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    limit: int = 20,
    offset: int = 0
):
    """Get current user's own feedback."""
    query = select(Feedback).where(
        Feedback.user_id == str(current_user.id)
    ).order_by(desc(Feedback.created_at)).offset(offset).limit(limit)
    
    result = await db.execute(query)
    fb = result.scalars().all()
    
    formatted_fb = [
        {
            "id": log.id,
            "service_name": log.service_name,
            "message": log.message,
            "status": log.status or "Received",
            "conversation": log.conversation or [],
            "created_at": log.created_at.astimezone(IST).strftime("%Y-%m-%d %H:%M:%S"),
        }
        for log in fb
    ]
    
    # Sort by most recent activity: last conversation message timestamp, or created_at if no conversation
    def get_last_activity_timestamp(item):
        conv = item.get("conversation")
        if isinstance(conv, list) and len(conv) > 0:
            last_message = conv[-1]
            if isinstance(last_message, dict):
                return last_message.get("timestamp", item["created_at"])
        return item["created_at"]
    
    formatted_fb.sort(key=get_last_activity_timestamp, reverse=True)
    
    return {"feedback": formatted_fb}


@router.get("/{feedback_id}/attachments/{stored_filename}")
async def download_attachment(
    feedback_id: int = Path(..., description="Feedback ID"),
    stored_filename: str = Path(..., description="Stored filename"),
    request: Request = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user)
):
    """Download a feedback attachment."""
    result = await db.execute(select(Feedback).where(Feedback.id == feedback_id))
    feedback = result.scalar_one_or_none()
    
    if not feedback:
        raise HTTPException(status_code=404, detail="Feedback not found")
    
    # Check if user owns this feedback or is admin
    if str(feedback.user_id) != str(current_user.id) and not current_user.is_admin():
        raise HTTPException(status_code=403, detail="Not authorized to access this attachment")
    
    # Find the attachment in conversation
    attachment_info = None
    if feedback.conversation:
        for msg in feedback.conversation:
            if msg.get("attachments"):
                for att in msg["attachments"]:
                    if att.get("stored_filename") == stored_filename:
                        attachment_info = att
                        break
            if attachment_info:
                break
    
    if not attachment_info:
        raise HTTPException(status_code=404, detail="Attachment not found")
    
    file_path = os.path.join(FEEDBACK_ATTACHMENTS_DIR, str(feedback_id), stored_filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found on server")

    download_name = attachment_info.get("filename", stored_filename)
    content_type = attachment_info.get("content_type", "application/octet-stream")

    if download_name.lower().endswith(".pdf"):
        with open(file_path, "rb") as pdf_file:
            source_ip = resolve_client_ip(request)
            watermark_text = build_ip_watermark_text(source_ip)
            watermarked_pdf = watermark_pdf_bytes(pdf_file.read(), watermark_text)
        return StreamingResponse(
            iter([watermarked_pdf]),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{download_name}"'},
        )
    
    return FileResponse(
        file_path,
        filename=download_name,
        media_type=content_type
    )
