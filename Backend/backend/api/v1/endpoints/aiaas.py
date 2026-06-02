"""
AIaaS (AI as a Service) endpoints.

Handles:
  - Request management (submit / approve / reject)
  - Chatbot widget (session creation, query forwarding, widget code generation)
  - Analysis report upload + status polling + download
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
from pathlib import Path
from typing import List, Optional

import httpx
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Request,
    UploadFile,
)
from fastapi.responses import FileResponse, HTMLResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel
from sqlalchemy import select, update, and_
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.auth.dependencies import get_current_active_user, admin_required
from api.v1.auth.models import User
from db.session import get_db
from db.aiaas_models import AIaaSRequest, AIaaSReport
from services.domain_service import get_domain_service
from services.category_service import get_category_service
from services.chat_service import get_sop_chat_service
from api.v1.utils.serializers import make_json_serializable
from services import notification_service

logger = logging.getLogger(__name__)
router = APIRouter()

from api.v1.utils.pdf_ip_watermark import (
    build_ip_watermark_text,
    resolve_client_ip,
    watermark_pdf_to_temp_copy,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SOP_COMPENDIUM_URL = os.getenv("SOP_COMPENDIUM_URL", "http://sop_compendium:8009")
AIAAS_UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "aiaas_uploads")
AIAAS_REPORTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))), "aiaas_reports")
WIDGET_TEMPLATE_PATH = os.path.join(os.path.dirname(__file__), "..", "templates", "aiaas_widget_template.html")
MAX_UPLOAD_SIZE = 100 * 1024 * 1024  # 100 MB

AIAAS_CATEGORY = "reqaiaas"
AIAAS_WELCOME_PROMPT_TEMPLATE = "Welcome to {website_name} bot, powered by EKAM AI."
AIAAS_CUSTOM_PROMPT = (
    "Answer strictly using the provided military documents; do not add assumptions, "
    "and respond in a concise, operationally clear, and security-conscious manner"
)

# Thread pool for blocking I/O (file writes, etc.)
_thread_pool = ThreadPoolExecutor(max_workers=4)

# Shared HTTP client for SOP compendium calls
_sop_http_client: httpx.AsyncClient | None = None

def _get_sop_client() -> httpx.AsyncClient:
    global _sop_http_client
    if _sop_http_client is None or _sop_http_client.is_closed:
        _sop_http_client = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=10, read=120, write=30, pool=10),
            limits=httpx.Limits(max_connections=20, max_keepalive_connections=10),
        )
    return _sop_http_client


# Ensure directories exist
os.makedirs(AIAAS_UPLOAD_DIR, exist_ok=True)
os.makedirs(AIAAS_REPORTS_DIR, exist_ok=True)

# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  PYDANTIC MODELS                                                       ║
# ╚══════════════════════════════════════════════════════════════════════════╝

class AIaaSRequestCreate(BaseModel):
    website_name: str
    purpose: str | None = None
    requested_features: List[str]  # ["chatbot"]


class AIaaSApproveRequest(BaseModel):
    approved_features: List[str]  # ["chatbot"]
    admin_notes: str | None = None


class AIaaSRejectRequest(BaseModel):
    admin_notes: str | None = None


class AIaaSCommentCreate(BaseModel):
    message: str


class AIaaSCommentCreate(BaseModel):
    message: str


class AIaaSAdminReply(BaseModel):
    message: str


class WidgetSessionRequest(BaseModel):
    domain: str


class WidgetQueryRequest(BaseModel):
    chat_id: str
    query: str
    domain: str


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  HELPER — WIDGET TOKEN LOOKUP                                          ║
# ╚══════════════════════════════════════════════════════════════════════════╝

async def _validate_widget_token(
    db: AsyncSession,
    token: str,
) -> AIaaSRequest:
    """Validate widget token and return the associated AIaaS request."""
    stmt = select(AIaaSRequest).where(
        and_(
            AIaaSRequest.widget_token == token,
            AIaaSRequest.status == "approved",
        )
    )
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=401, detail="Invalid or expired widget token")
    if not req.approved_features or "chatbot" not in req.approved_features:
        raise HTTPException(status_code=403, detail="Chatbot feature not approved for this request")
    return req


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  REQUEST MANAGEMENT                                                    ║
# ╚══════════════════════════════════════════════════════════════════════════╝

@router.post("/request")
async def submit_request(
    data: AIaaSRequestCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a new AIaaS chatbot request."""
    logger.info("AIaaS request submitted", extra={"user": str(current_user.id), "website": data.website_name})

    # Only chatbot requires a request — analysis is publicly available
    valid_features = {"chatbot"}
    if not set(data.requested_features).issubset(valid_features):
        raise HTTPException(status_code=400, detail=f"Invalid features. Must be subset of {valid_features}")

    # Check if domain name conflicts with a non-reqaiaas domain
    domain_service = get_domain_service()
    existing_domain = await domain_service.repository.get_by_name(data.website_name.strip())
    if existing_domain:
        cat = existing_domain.get("category", {})
        cat_name = cat.get("name", "") if isinstance(cat, dict) else str(cat)
        if cat_name != AIAAS_CATEGORY:
            raise HTTPException(
                status_code=409,
                detail="This name is already taken by an existing domain. Please use a different name.",
            )

    new_req = AIaaSRequest(
        requester_user_id=str(current_user.id),
        website_name=data.website_name,
        purpose=data.purpose,
        requested_features=data.requested_features,
        status="pending",
    )
    db.add(new_req)
    await db.commit()
    await db.refresh(new_req)

    # Notify admins about new AIaaS request
    try:
        await notification_service.notify_aiaas_request_submitted(
            db, new_req.id, str(current_user.id), data.website_name
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    return {"message": "Request submitted", "request_id": new_req.id, "status": "pending"}


@router.get("/requests")
async def list_all_requests(
    status: str | None = None,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin: list all AIaaS requests (optionally filter by status)."""
    stmt = select(AIaaSRequest).order_by(AIaaSRequest.created_at.desc())
    if status:
        stmt = stmt.where(AIaaSRequest.status == status)
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "requester_user_id": r.requester_user_id,
            "website_name": r.website_name,
            "purpose": r.purpose,
            "status": r.status,
            "requested_features": r.requested_features,
            "approved_features": r.approved_features,
            "admin_notes": r.admin_notes,
            "milbot_domain_name": r.milbot_domain_name,
            "conversation": r.conversation or [],
            "created_at": r.created_at.isoformat().replace("+00:00", "Z") if r.created_at else None,
            "updated_at": r.updated_at.isoformat().replace("+00:00", "Z") if r.updated_at else None,
        }
        for r in rows
    ]


@router.get("/my-requests")
async def list_my_requests(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """User: list own AIaaS requests."""
    stmt = (
        select(AIaaSRequest)
        .where(AIaaSRequest.requester_user_id == str(current_user.id))
        .order_by(AIaaSRequest.created_at.desc())
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "website_name": r.website_name,
            "purpose": r.purpose,
            "status": r.status,
            "requested_features": r.requested_features,
            "approved_features": r.approved_features,
            "admin_notes": r.admin_notes,
            "milbot_domain_name": r.milbot_domain_name,
            "widget_token": r.widget_token,
            "conversation": r.conversation or [],
            "created_at": r.created_at.isoformat().replace("+00:00", "Z") if r.created_at else None,
            "updated_at": r.updated_at.isoformat().replace("+00:00", "Z") if r.updated_at else None,
        }
        for r in rows
    ]


@router.patch("/requests/{request_id}/approve")
async def approve_request(
    request_id: int,
    data: AIaaSApproveRequest,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """
    Admin: approve an AIaaS request.
    - Creates a private MIL-Bot domain (category=reqaiaas, domain=website_name)
    - Assigns the requester as subadmin
    - Generates a widget token for chatbot access
    """
    logger.info("AIaaS approval initiated", extra={"request_id": request_id, "admin": str(current_user.id)})

    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Request is already {req.status}")

    valid_features = {"chatbot"}
    if not set(data.approved_features).issubset(valid_features):
        raise HTTPException(status_code=400, detail=f"Invalid features. Must be subset of {valid_features}")

    domain_name = req.website_name
    widget_token = None

    # If chatbot is approved → create MIL-Bot domain
    if "chatbot" in data.approved_features:
        domain_service = get_domain_service()
        category_service = get_category_service()

        # Ensure category exists
        if not await category_service.ensure_exists(AIAAS_CATEGORY):
            await category_service.create_category(AIAAS_CATEGORY)

        # Create the domain (private, with preset prompts)
        welcome = AIAAS_WELCOME_PROMPT_TEMPLATE.format(website_name=req.website_name)
        try:
            await domain_service.create_domain(
                name=domain_name,
                description=f"AIaaS chatbot for {req.website_name}",
                category=AIAAS_CATEGORY,
                custom_prompt=AIAAS_CUSTOM_PROMPT,
                welcome_prompt=welcome,
            )
        except ValueError as e:
            # Domain might already exist (re-approval scenario)
            if "already exists" in str(e).lower():
                logger.info("Domain already exists, reusing", extra={"domain": domain_name})
            else:
                raise HTTPException(status_code=400, detail=str(e))

        # Set domain as private
        try:
            await domain_service.repository.set_privacy(domain_name, is_private=True)
        except Exception as e:
            logger.warning("Could not set domain privacy", extra={"domain": domain_name, "error": str(e)})

        # Assign requester as subadmin
        try:
            await domain_service.repository.add_subadmin(domain_name, req.requester_user_id)
        except Exception as e:
            logger.warning("Could not assign subadmin", extra={"domain": domain_name, "error": str(e)})

        # Generate widget token
        widget_token = str(uuid.uuid4())

    # Update request in DB
    req.status = "approved"
    req.approved_features = data.approved_features
    req.admin_notes = data.admin_notes
    req.milbot_domain_name = domain_name
    req.widget_token = widget_token
    await db.commit()
    await db.refresh(req)

    # Notify user about approval
    try:
        await notification_service.notify_aiaas_approved(
            req.id, req.requester_user_id, req.website_name
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    logger.info("AIaaS request approved", extra={
        "request_id": request_id,
        "domain": domain_name,
        "features": data.approved_features,
    })

    return {
        "message": "Request approved",
        "request_id": req.id,
        "domain_name": domain_name,
        "approved_features": data.approved_features,
        "widget_token": widget_token,
    }


@router.patch("/requests/{request_id}/reject")
async def reject_request(
    request_id: int,
    data: AIaaSRejectRequest,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin: reject an AIaaS request."""
    logger.info("AIaaS rejection initiated", extra={"request_id": request_id})

    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != "pending":
        raise HTTPException(status_code=400, detail=f"Request is already {req.status}")

    req.status = "rejected"
    req.admin_notes = data.admin_notes
    await db.commit()

    # Notify user about rejection
    try:
        await notification_service.notify_aiaas_rejected(
            req.id, req.requester_user_id, data.admin_notes
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    return {"message": "Request rejected", "request_id": req.id}


@router.get("/users-access")
async def list_users_access(
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin: list all users who have approved AIaaS access with their features."""
    stmt = select(AIaaSRequest).where(
        AIaaSRequest.status == "approved"
    ).order_by(AIaaSRequest.updated_at.desc())
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "requester_user_id": r.requester_user_id,
            "website_name": r.website_name,
            "approved_features": r.approved_features,
            "milbot_domain_name": r.milbot_domain_name,
            "created_at": r.created_at.isoformat().replace("+00:00", "Z") if r.created_at else None,
            "updated_at": r.updated_at.isoformat().replace("+00:00", "Z") if r.updated_at else None,
        }
        for r in rows
    ]


@router.patch("/requests/{request_id}/revoke")
async def revoke_request(
    request_id: int,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin: revoke an approved AIaaS request."""
    logger.info("AIaaS revocation initiated", extra={"request_id": request_id})

    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != "approved":
        raise HTTPException(status_code=400, detail=f"Request is not approved (current: {req.status})")

    # If chatbot was approved, delete the associated MIL-Bot domain
    approved = req.approved_features or []
    if "chatbot" in approved and req.milbot_domain_name:
        try:
            domain_service = get_domain_service()
            await domain_service.delete_domain(req.milbot_domain_name)
            logger.info("MIL-Bot domain deleted on revoke", extra={
                "domain": req.milbot_domain_name, "request_id": request_id,
            })
        except Exception as e:
            logger.warning("Failed to delete MIL-Bot domain on revoke", extra={
                "domain": req.milbot_domain_name, "error": str(e),
            })

    req.status = "revoked"
    req.widget_token = None
    req.approved_features = None
    req.milbot_domain_name = None
    await db.commit()

    # Notify user about revocation
    try:
        await notification_service.notify_aiaas_revoked(
            req.id, req.requester_user_id
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    logger.info("AIaaS request revoked", extra={"request_id": request_id, "user": req.requester_user_id})
    return {"message": "Access revoked", "request_id": req.id}


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  REQUEST COMMENTS / THREAD                                             ║
# ╚══════════════════════════════════════════════════════════════════════════╝

@router.post("/requests/{request_id}/comment", status_code=201)
async def add_comment(
    request_id: int,
    data: AIaaSCommentCreate,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """User adds a comment / follow-up message to their own AIaaS request."""
    if not data.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.requester_user_id != str(current_user.id):
        raise HTTPException(status_code=403, detail="You can only comment on your own requests")

    from sqlalchemy.orm import attributes as sa_attributes
    conversation = list(req.conversation) if req.conversation else []
    conversation.append({
        "sender": "user",
        "message": data.message.strip(),
        "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
    })
    req.conversation = conversation
    sa_attributes.flag_modified(req, "conversation")
    await db.commit()
    await db.refresh(req)

    try:
        await notification_service.notify_aiaas_comment(
            db, req.id, str(current_user.id), req.website_name
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    return {"message": "Comment added", "conversation": req.conversation}


@router.post("/requests/{request_id}/admin-reply", status_code=201)
async def admin_reply(
    request_id: int,
    data: AIaaSAdminReply,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin adds a reply to an AIaaS request thread."""
    if not data.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")

    from sqlalchemy.orm import attributes as sa_attributes
    conversation = list(req.conversation) if req.conversation else []
    conversation.append({
        "sender": "admin",
        "message": data.message.strip(),
        "timestamp": datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S"),
    })
    req.conversation = conversation
    sa_attributes.flag_modified(req, "conversation")
    await db.commit()
    await db.refresh(req)

    try:
        await notification_service.notify_aiaas_admin_reply(
            req.id, req.requester_user_id, req.website_name
        )
    except Exception as e:
        logger.warning(f"Notification error: {e}")

    return {"message": "Reply added", "conversation": req.conversation}


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  CHATBOT — WIDGET CODE GENERATION                                     ║
# ╚══════════════════════════════════════════════════════════════════════════╝

async def _build_widget_code(req: AIaaSRequest) -> str:
    """Read the widget template and inject token + base URL."""
    loop = asyncio.get_event_loop()
    template_content = await loop.run_in_executor(
        _thread_pool,
        lambda: Path(WIDGET_TEMPLATE_PATH).read_text(encoding="utf-8"),
    )
    ekam_base_url = os.getenv("EKAM_BASE_URL", "https://ekam.army.mil")
    return (
        template_content
        .replace("{{WIDGET_TOKEN}}", req.widget_token)
        .replace("{{EKAM_BASE_URL}}", ekam_base_url)
    )


@router.get("/requests/{request_id}/widget-code")
async def admin_get_widget_code(
    request_id: int,
    current_user: User = Depends(admin_required),
    db: AsyncSession = Depends(get_db),
):
    """Admin: retrieve the embeddable widget code for any approved chatbot request."""
    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.status != "approved":
        raise HTTPException(status_code=400, detail="Request is not approved")
    if not req.widget_token or "chatbot" not in (req.approved_features or []):
        raise HTTPException(status_code=400, detail="Chatbot feature not approved or widget token missing")

    html_code = await _build_widget_code(req)
    return {"widget_code": html_code, "widget_token": req.widget_token}


@router.get("/chatbot/{request_id}/widget-code")
async def get_widget_code(
    request_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Generate the embeddable HTML widget code for a chatbot request (requester only)."""
    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.requester_user_id != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")
    if not req.widget_token or "chatbot" not in (req.approved_features or []):
        raise HTTPException(status_code=400, detail="Chatbot feature not approved or widget token missing")

    html_code = await _build_widget_code(req)
    return {"widget_code": html_code, "widget_token": req.widget_token}


@router.get("/domain/{domain_name}/widget-code")
async def get_widget_code_by_domain(
    domain_name: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Return the embeddable widget code for an AIaaS domain.
    Accessible by the original requester OR any subadmin of the domain.
    """
    # Find the approved AIaaS request for this domain
    stmt = select(AIaaSRequest).where(
        and_(
            AIaaSRequest.milbot_domain_name == domain_name,
            AIaaSRequest.status == "approved",
        )
    )
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="No approved AIaaS request found for this domain")
    if not req.widget_token or "chatbot" not in (req.approved_features or []):
        raise HTTPException(status_code=400, detail="Chatbot feature not approved or widget token missing")

    user_id = str(current_user.id)
    # Allow the original requester or any subadmin of the domain
    is_requester = req.requester_user_id == user_id
    if not is_requester:
        domain_service = get_domain_service()
        subadmins = await domain_service.repository.get_subadmins(domain_name)
        if user_id not in subadmins:
            raise HTTPException(status_code=403, detail="Not authorized")

    html_code = await _build_widget_code(req)
    return {"widget_code": html_code, "widget_token": req.widget_token}


# Strong reference set – prevents GC of in-flight AIaaS publish tasks
_aiaas_publish_tasks: set[asyncio.Task] = set()


@router.post("/chatbot/{request_id}/publish", status_code=202)
async def publish_chatbot(
    request_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Subadmin can publish the AIaaS MIL-Bot (unlike standard MIL-Bots)."""
    stmt = select(AIaaSRequest).where(AIaaSRequest.id == request_id)
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="Request not found")
    if req.requester_user_id != str(current_user.id):
        raise HTTPException(status_code=403, detail="Not authorized")
    if "chatbot" not in (req.approved_features or []):
        raise HTTPException(status_code=400, detail="Chatbot feature not approved")

    domain_name = req.milbot_domain_name
    if not domain_name:
        raise HTTPException(status_code=400, detail="No MIL-Bot domain associated")

    # Acquire publish lock (same pattern as admin panel publish)
    domain_service = get_domain_service()
    job_id = str(uuid.uuid4())
    acquired = await domain_service.try_start_publishing(domain_name, job_id)
    if not acquired:
        domain_doc = await domain_service.repository.get_by_name(domain_name)
        existing_job_id = domain_doc.get("publish_job_id", "") if domain_doc else ""
        existing_status = domain_doc.get("publish_status", "running") if domain_doc else "running"
        logger.warning("AIaaS publish already in progress", extra={"domain": domain_name, "existing_job_id": existing_job_id})
        raise HTTPException(
            status_code=409,
            detail="A publish is already in progress for this domain.",
        )

    # Spawn the background task with a strong reference
    task = asyncio.create_task(
        _run_aiaas_publish_job(domain_name, job_id),
        name=f"aiaas_publish:{domain_name}",
    )
    _aiaas_publish_tasks.add(task)
    task.add_done_callback(_aiaas_publish_tasks.discard)
    logger.info("AIaaS publish job queued", extra={"domain": domain_name, "job_id": job_id, "request_id": request_id})

    return {"job_id": job_id, "status": "queued", "domain": domain_name}


@router.post("/domain/{domain_name}/publish", status_code=202)
async def publish_chatbot_by_domain(
    domain_name: str,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """
    Publish an AIaaS MIL-Bot by domain name.
    Accessible by the original requester OR any subadmin of the domain.
    """
    stmt = select(AIaaSRequest).where(
        and_(
            AIaaSRequest.milbot_domain_name == domain_name,
            AIaaSRequest.status == "approved",
        )
    )
    result = await db.execute(stmt)
    req = result.scalar_one_or_none()
    if not req:
        raise HTTPException(status_code=404, detail="No approved AIaaS request found for this domain")
    if "chatbot" not in (req.approved_features or []):
        raise HTTPException(status_code=400, detail="Chatbot feature not approved")

    user_id = str(current_user.id)
    is_requester = req.requester_user_id == user_id
    if not is_requester:
        domain_service_check = get_domain_service()
        subadmins = await domain_service_check.repository.get_subadmins(domain_name)
        if user_id not in subadmins:
            raise HTTPException(status_code=403, detail="Not authorized")

    domain_service = get_domain_service()
    job_id = str(uuid.uuid4())
    acquired = await domain_service.try_start_publishing(domain_name, job_id)
    if not acquired:
        logger.warning("AIaaS publish already in progress", extra={"domain": domain_name})
        raise HTTPException(
            status_code=409,
            detail="A publish is already in progress for this domain.",
        )

    task = asyncio.create_task(
        _run_aiaas_publish_job(domain_name, job_id),
        name=f"aiaas_publish:{domain_name}",
    )
    _aiaas_publish_tasks.add(task)
    task.add_done_callback(_aiaas_publish_tasks.discard)
    logger.info("AIaaS publish job queued (by domain)", extra={"domain": domain_name, "job_id": job_id, "user": user_id})

    return {"job_id": job_id, "status": "queued", "domain": domain_name}


async def _run_aiaas_publish_job(domain_name: str, job_id: str):
    """Background task that performs the actual AIaaS publish work."""
    domain_service = get_domain_service()
    try:
        await domain_service.update_publish_status(domain_name, "running")
        logger.info("AIaaS publish job running", extra={"domain": domain_name, "job_id": job_id})

        client = _get_sop_client()
        response = await client.post(
            f"{SOP_COMPENDIUM_URL}/publish",
            data={"domain": domain_name},
            timeout=httpx.Timeout(connect=10, read=300, write=30, pool=10),
        )
        response.raise_for_status()
        result_data = response.json()

        # Mark domain as published (clears is_publishing, sets status=succeeded)
        await domain_service.mark_as_published(domain_name)
        logger.info("AIaaS publish job succeeded", extra={"domain": domain_name, "job_id": job_id})
    except Exception as e:
        try:
            await domain_service.clear_publishing(domain_name)
            await domain_service.update_publish_status(domain_name, "failed", error=str(e))
        except Exception:
            logger.critical(
                "FAILED to record AIaaS publish failure — domain may be stuck in is_publishing=True",
                extra={"domain": domain_name, "job_id": job_id},
                exc_info=True,
            )
        logger.exception("AIaaS publish job failed", extra={"domain": domain_name, "job_id": job_id, "error": str(e)})


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  CHATBOT — WIDGET CONFIG (PUBLIC, TOKEN-BASED)                        ║
# ╚══════════════════════════════════════════════════════════════════════════╝

@router.get("/widget/config")
async def get_widget_config(
    x_widget_token: str = Header(..., alias="X-Widget-Token"),
    db: AsyncSession = Depends(get_db),
):
    """
    Public endpoint: return widget configuration (bot name, domain, color)
    so the embeddable widget can self-configure using only its token.
    """
    req = await _validate_widget_token(db, x_widget_token)

    # Fetch optional welcome_prompt from MongoDB domain doc
    welcome_prompt = None
    domain_name = req.milbot_domain_name or req.website_name
    try:
        domain_service = get_domain_service()
        domain_doc = await domain_service.repository.get_by_name(domain_name)
        if domain_doc:
            welcome_prompt = domain_doc.get("welcome_prompt")
    except Exception as e:
        logger.warning("Could not fetch domain doc for widget config", extra={"error": str(e)})

    return {
        "bot_name": req.website_name,
        "domain": domain_name,
        "primary_color": "#4B5320",
        "welcome_prompt": welcome_prompt,
    }


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  CHATBOT — WIDGET ENDPOINTS (NO IAM — TOKEN-BASED)                    ║
# ╚══════════════════════════════════════════════════════════════════════════╝

@router.post("/widget/session")
async def create_widget_session(
    data: WidgetSessionRequest,
    x_widget_token: str = Header(..., alias="X-Widget-Token"),
    db: AsyncSession = Depends(get_db),
):
    """Create a chat session for the widget. Token-based auth (no IAM)."""
    req = await _validate_widget_token(db, x_widget_token)

    # Create a chat session using the SOP chat service
    service = get_sop_chat_service()
    chat_id = await service.create_chat(f"widget_{req.id}")

    logger.info("Widget session created", extra={"chat_id": chat_id, "request_id": req.id, "domain": data.domain})
    return {"chat_id": chat_id, "domain": req.milbot_domain_name}


@router.post("/widget/query")
async def widget_query(
    data: WidgetQueryRequest,
    x_widget_token: str = Header(..., alias="X-Widget-Token"),
    db: AsyncSession = Depends(get_db),
):
    """
    Query the MIL-Bot from the embedded widget. Token-based auth.
    Forwards the query internally to sop_compendium service (server-to-server).
    """
    req = await _validate_widget_token(db, x_widget_token)
    domain = req.milbot_domain_name or data.domain

    logger.info("Widget query", extra={"chat_id": data.chat_id, "domain": domain, "request_id": req.id})

    # Load chat history from MongoDB for context
    service = get_sop_chat_service()
    chat = await service.get_chat_by_id(data.chat_id)

    request_data = {
        "query": data.query,
        "domain": domain,
        "user_id": f"widget_{req.id}",
        "session_id": data.chat_id,
    }

    # Inject chat history for context
    if chat:
        mongo_history = chat.get("history", [])
        if mongo_history:
            import json as json_stdlib
            history_items = []
            for entry in mongo_history:
                if not isinstance(entry, dict):
                    continue
                q = entry.get("query")
                a = entry.get("answer")
                if q or a:
                    history_items.append(json_stdlib.dumps({"query": q or "", "answer": a or ""}))
            if history_items:
                request_data["history"] = history_items

    # Forward to SOP compendium service (server-to-server, no IAM needed)
    client = _get_sop_client()
    try:
        response = await client.post(
            f"{SOP_COMPENDIUM_URL}/query/",
            json=request_data,
            timeout=httpx.Timeout(connect=10, read=120, write=30, pool=10),
        )
        response.raise_for_status()
        result = response.json()
    except httpx.HTTPStatusError as e:
        logger.error("Widget query failed", extra={"error": str(e), "domain": domain})
        raise HTTPException(status_code=502, detail="AI service unavailable")
    except Exception as e:
        logger.exception("Widget query error", extra={"domain": domain})
        raise HTTPException(status_code=500, detail="Internal error")

    # Save to chat history in MongoDB
    try:
        history_entry = {
            "query": data.query,
            "answer": result.get("answer", ""),
            "domain": domain,
        }
        await service.add_to_history(data.chat_id, history_entry)
    except Exception as e:
        logger.warning("Could not save widget chat history", extra={"error": str(e)})

    # Strip source citations and follow-up questions from the answer text
    # (sop_compendium appends "Sources: ..." and "Possible follow-up questions:" to the answer string)
    answer = result.get("answer", "")
    for marker in ["\n\nSources: ", "\n\n**Possible follow-up questions:**"]:
        idx = answer.find(marker)
        if idx != -1:
            answer = answer[:idx]
    result["answer"] = answer
    result.pop("context", None)
    return {"answer": answer, "result": result}


# ╔══════════════════════════════════════════════════════════════════════════╗
# ║  ANALYSIS REPORTS                                                      ║
# ╚══════════════════════════════════════════════════════════════════════════╝

@router.post("/reports/upload")
async def upload_report_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Upload a data file for analysis. Dispatches a background job."""
    # Validate file type
    filename = file.filename or "unknown"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    allowed_types = {"csv", "json", "parquet", "xlsx", "xls"}
    if ext not in allowed_types:
        raise HTTPException(status_code=400, detail=f"File type '.{ext}' not allowed. Allowed: {allowed_types}")

    file_type = "excel" if ext in ("xlsx", "xls") else ext

    # Read and validate size
    content = await file.read()
    if len(content) > MAX_UPLOAD_SIZE:
        raise HTTPException(status_code=413, detail=f"File too large. Max {MAX_UPLOAD_SIZE // (1024*1024)}MB")

    # Save file using thread pool (blocking I/O)
    upload_dir = os.path.join(AIAAS_UPLOAD_DIR, str(current_user.id))
    os.makedirs(upload_dir, exist_ok=True)
    file_id = str(uuid.uuid4())
    saved_path = os.path.join(upload_dir, f"{file_id}.{ext}")

    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        _thread_pool,
        lambda: Path(saved_path).write_bytes(content),
    )

    # Create report record
    report = AIaaSReport(
        user_id=str(current_user.id),
        original_filename=filename,
        file_type=file_type,
        status="processing",
    )
    db.add(report)
    await db.commit()
    await db.refresh(report)

    # Dispatch background task via Celery
    from core.celery.tasks import generate_aiaas_report
    generate_aiaas_report.delay(report.id, saved_path, filename)

    logger.info("Report upload accepted", extra={
        "report_id": report.id,
        "upload_filename": filename,
        "user": str(current_user.id),
    })

    return {"message": "File uploaded, report generation started", "report_id": report.id, "status": "processing"}


@router.get("/reports")
async def list_reports(
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """List user's analysis reports."""
    stmt = (
        select(AIaaSReport)
        .where(AIaaSReport.user_id == str(current_user.id))
        .order_by(AIaaSReport.created_at.desc())
    )
    result = await db.execute(stmt)
    rows = result.scalars().all()
    return [
        {
            "id": r.id,
            "original_filename": r.original_filename,
            "file_type": r.file_type,
            "status": r.status,
            "error_message": r.error_message,
            "dataset_id": r.dataset_id,
            "created_at": r.created_at.isoformat().replace("+00:00", "Z") if r.created_at else None,
            "completed_at": r.completed_at.isoformat().replace("+00:00", "Z") if r.completed_at else None,
        }
        for r in rows
    ]


@router.get("/reports/{report_id}/status")
async def get_report_status(
    report_id: int,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Poll report generation status."""
    stmt = select(AIaaSReport).where(
        and_(AIaaSReport.id == report_id, AIaaSReport.user_id == str(current_user.id))
    )
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    return {
        "id": report.id,
        "status": report.status,
        "error_message": report.error_message,
        "dataset_id": report.dataset_id,
        "completed_at": report.completed_at.isoformat().replace("+00:00", "Z") if report.completed_at else None,
    }


@router.get("/reports/{report_id}/download")
async def download_report(
    report_id: int,
    request: Request,
    current_user: User = Depends(get_current_active_user),
    db: AsyncSession = Depends(get_db),
):
    """Download a completed analysis report."""
    stmt = select(AIaaSReport).where(
        and_(AIaaSReport.id == report_id, AIaaSReport.user_id == str(current_user.id))
    )
    result = await db.execute(stmt)
    report = result.scalar_one_or_none()
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    if report.status != "completed":
        raise HTTPException(status_code=400, detail=f"Report is still {report.status}")
    if not report.report_path or not os.path.exists(report.report_path):
        raise HTTPException(status_code=404, detail="Report file not found on disk")

    base_name = Path(report.original_filename).stem
    source_ip = resolve_client_ip(request)
    watermark_text = build_ip_watermark_text(source_ip)
    watermarked_path = watermark_pdf_to_temp_copy(report.report_path, watermark_text)
    return FileResponse(
        path=watermarked_path,
        filename=f"report_{base_name}.pdf",
        media_type="application/pdf",
        background=BackgroundTask(os.remove, watermarked_path),
    )
