"""API endpoints for document generator service."""
import os
import json
import base64
import httpx
import time
from typing import Optional
from fastapi import APIRouter, Form, UploadFile, File, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse, Response

from services.soc_service import get_soc_service
from services.document_service import get_document_service
from utils.file_utils import sanitize_filename


router = APIRouter()

# ── Logging Helpers ────────────────────────────────────────────
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")
_logger_client = None


def _get_logger_client():
    global _logger_client
    if _logger_client is None:
        _logger_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    return _logger_client


def _extract_user_id(request: Request) -> str:
    token = request.cookies.get("access_token")
    if not token:
        return "anonymous"
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return str(payload.get("sub", "anonymous"))
    except Exception:
        return "anonymous"


async def _log_request(
    user_id: str,
    service_name: str,
    request_data: str,
    response_data: str,
    execution_time: Optional[float] = None,
):
    try:
        await _get_logger_client().post(LOGGER_URL, json={
            "user_id": str(user_id),
            "service_name": service_name,
            "request": request_data,
            "response": response_data,
            "execution_time": execution_time,
        })
    except Exception:
        pass


def _format_conversation_history(conversation_history: list) -> str:
    """Format conversation history as markdown Q&A pairs."""
    if not conversation_history:
        return "No Q&A pairs recorded."

    lines = []
    pending_question = None

    for entry in conversation_history:
        if not isinstance(entry, dict):
            continue

        system_msg = entry.get("system_response")
        user_msg = entry.get("user_input")

        # Keep only real questions/prompts as pending question
        if system_msg and isinstance(system_msg, str):
            low = system_msg.strip().lower()
            if "?" in system_msg or low.startswith("please provide") or low.startswith("what is"):
                pending_question = system_msg.strip()

        if user_msg and isinstance(user_msg, str) and user_msg.strip():
            q = pending_question or "Please provide the initial information or details for your Statement of Case."
            # Two trailing spaces force a markdown hard line break in log viewers.
            lines.append(f"**Q:** {q}  ")
            lines.append(f"**A:** {user_msg.strip()}\n")
            pending_question = None

    return "\n".join(lines) if lines else "No Q&A pairs recorded."


def _format_final_output(final_output: dict, heading: str, file_type: str) -> str:
    """Format generated SoC output for logger answer field."""
    final_output = final_output or {}

    extracted_lines = []
    field_map = [
        ("Initiating Unit", "initiating_unit"),
        ("Item Name", "item_name"),
        ("Procurement Authority", "procurement_authority"),
        ("Heading", "heading"),
        ("Grant", "grant"),
    ]
    for label, key in field_map:
        val = final_output.get(key)
        if val:
            extracted_lines.append(f"- **{label}:** {val}")

    if not extracted_lines:
        extracted_lines.append("- No extracted fields available.")

    generated_lines = []
    broad_purpose = final_output.get("broad_purpose")
    if broad_purpose:
        generated_lines.append(f"### Broad Purpose\n{broad_purpose}")

    dj = final_output.get("detailed_justification") or {}
    if isinstance(dj, dict) and dj:
        generated_lines.append("### Detailed Justification")
        dj_map = [
            ("Background", "background"),
            ("Objectives", "objectives"),
            ("Scope", "scope"),
            ("Timeline", "timeline"),
            ("Benefits Envisaged", "benefits_envisaged"),
        ]
        for label, key in dj_map:
            val = dj.get(key)
            if val:
                generated_lines.append(f"- **{label}:** {val}")

    if not generated_lines:
        generated_lines.append("No generated answer content available.")

    return (
        f"**Extracted Fields:**\n"
        f"{chr(10).join(extracted_lines)}\n\n"
        f"**Answer Generated:**\n"
        f"{chr(10).join(generated_lines)}"
    )


@router.post("/soc/session", summary="Generate Statement of Case (SoC) with Session Management")
async def soc_session(
    session_id: str = Form(...),
    user_prompt: str = Form(...),
    doc_file: Optional[UploadFile] = File(None),
    file_type: Optional[str] = Form("pdf"),
    request: Request = None,
    background_tasks: BackgroundTasks = None,
):
    """
    Session-based endpoint to generate Statement of Case (SoC).
    
    1. Takes session_id to maintain conversation state
    2. First call: extracts info from user prompt and optional document
    3. Returns missing fields/questions if needed
    4. Subsequent calls: accepts user answers to missing fields
    5. Generates final SoC document when all fields are complete
    """
    request_start_time = time.perf_counter()
    soc_service = get_soc_service()
    
    # Process conversation
    llm_response = soc_service.process_conversation(session_id, user_prompt, doc_file)
    
    if llm_response.get('status') == 'complete':
        # Grab session data BEFORE clearing (needed for logging)
        session_state = soc_service.get_session(session_id)
        conversation_history = session_state.get("conversation_history", []) if session_state else []

        document_service = get_document_service()
        converted_doc, heading = await document_service.generate_soc_document(
            llm_response, 
            file_type=file_type
        )

        if converted_doc is None:
            raise HTTPException(status_code=500, detail="Error during document generation.")
        
        safe_heading = sanitize_filename(heading)

        # Log before clearing session
        if request and background_tasks:
            user_id = _extract_user_id(request)
            prompt_text = (
                f"**SOC Document Generation**\n\n"
                f"**Questions & Answers:**\n---\n"
                f"{_format_conversation_history(conversation_history)}"
            )
            answer_text = _format_final_output(
                llm_response.get("final_output", {}), heading, file_type
            )
            background_tasks.add_task(
                _log_request,
                user_id,
                "doc_generator",
                prompt_text,
                answer_text,
                time.perf_counter() - request_start_time,
            )
        
        # Clear session after completion
        soc_service.clear_session(session_id)
        
        if file_type.lower() != "pdf":
            media_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            file_extension = "docx"
        else:
            media_type = "application/pdf"
            file_extension = "pdf"

        return Response(
            status_code=200,
            content=converted_doc.read(),
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename={safe_heading}.{file_extension}",
                "X-Status": "complete",
            }
        )
    
    if llm_response.get('status') == 'error':
        return JSONResponse(
            content=llm_response,
            status_code=400,
            headers={"X-Status": "error"}
        )
    
    if llm_response.get('status') == 'needs_input':
        return JSONResponse(
            content=llm_response,
            headers={"X-Status": "needs_input"},
            status_code=200
        )


@router.post("/soc/session/new", summary="Generate New Session ID")
async def new_session():
    """Generate a new session ID for SoC generation."""
    soc_service = get_soc_service()
    session_id = soc_service.generate_session_id()
    return JSONResponse(content={"session_id": session_id}, status_code=200)


@router.post("/soc/start-session", summary="Start New SOC Session with Greeting")
async def start_soc_session():
    """Start a new SOC session with initial greeting and question."""
    soc_service = get_soc_service()
    session_id = soc_service.generate_session_id()
    
    return JSONResponse(
        content={
            "session_id": session_id,
            "message": "Hello! I'll help you generate a SOC. Please provide the details.",
            "next_questions": ["Please provide the initial information or details for your Statement of Case."],
            "is_complete": False,
        },
        status_code=200
    )
