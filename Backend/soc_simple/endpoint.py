"""API endpoints for SOC Simple service."""
from fastapi import APIRouter, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
import os
import json
import base64
import traceback
import uuid
import httpx
import time
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
from schemas.soc import ChatMessage, SessionResponse, SOCData
from config import Config
from services.soc_service import SOCService, get_session
from utils.docx_generator import build_soc_doc

router = APIRouter()

# Document generation folder
SAVE_FOLDER = Config.SAVE_FOLDER

# Ensure the save folder exists (if not a file)
if os.path.exists(SAVE_FOLDER) and not os.path.isdir(SAVE_FOLDER):
    raise RuntimeError(f"{SAVE_FOLDER} exists but is not a directory")
os.makedirs(SAVE_FOLDER, exist_ok=True)

soc_service = SOCService()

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
    execution_time: float | None = None,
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


def _format_soc_conversation(session_data: dict) -> str:
    """Format SOC Simple conversation history as markdown Q&A pairs."""
    history = session_data.get("conversation_history", [])
    if not history:
        return "No conversation history available."

    lines = []
    pending_question = None
    for entry in history:
        if isinstance(entry, dict):
            if "system_response" in entry and entry["system_response"]:
                pending_question = entry["system_response"]
            if "user_input" in entry and entry["user_input"]:
                q = pending_question or "Title"
                lines.append(f"**Q:** {q}  ")
                lines.append(f"**A:** {entry['user_input']}\n")
                pending_question = None
    return "\n".join(lines) if lines else "No Q&A pairs recorded."


def _format_soc_answer(session_data: dict, final_output: dict) -> str:
    """Format SOC Simple generated output as markdown."""
    extracted = session_data.get("extracted_data")
    title = "N/A"
    comprehensive = ""
    if extracted:
        if hasattr(extracted, "title"):
            title = extracted.title or "N/A"
            comprehensive = extracted.comprehensive_answer or ""
        elif isinstance(extracted, dict):
            title = extracted.get("title", "N/A")
            comprehensive = extracted.get("comprehensive_answer", "")

    parts = [
        f"**SOC Document Generated**",
        f"**Title:** {title}\n",
        f"**Extracted Fields:**",
        f"- **Title:** {title}",
    ]
    if comprehensive:
        parts.append(f"- **Comprehensive Answer:** {comprehensive}")

    if final_output:
        parts.append(f"\n**Generated Sections:**")
        sections = [
            ("Introduction", "introduction_content"),
            ("Proposal", "proposal_content"),
            ("Justification", "justification_content"),
            ("Financial Effect", "financial_content"),
            ("Summary", "summary_content"),
        ]
        for label, key in sections:
            section = final_output.get(key)
            if section and isinstance(section, dict):
                points = section.get("points", [])
                if points and isinstance(points, list):
                    section_parts = []
                    for pt in points:
                        if isinstance(pt, dict):
                            pt_text = pt.get("text", "")
                            pt_num = pt.get("number", "")
                            if pt_text:
                                section_parts.append(f"{pt_num}. {pt_text}" if pt_num else pt_text)
                            for sp in pt.get("subpoints", []):
                                if isinstance(sp, dict) and sp.get("text"):
                                    sp_num = sp.get("number", "")
                                    section_parts.append(f"  {sp_num}. {sp['text']}" if sp_num else f"  {sp['text']}")
                    parts.append(f"### {label}\n" + "\n".join(section_parts) + "\n")

    return "\n".join(parts)


def cleanup_old_files(folder: str, days: int = 7) -> None:
    """Delete generated files older than the given number of days."""
    try:
        cutoff = datetime.now() - timedelta(days=days)
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            if not os.path.isfile(path):
                continue
            try:
                mtime = datetime.fromtimestamp(os.path.getmtime(path))
                if mtime < cutoff:
                    os.remove(path)
            except Exception:
                # Best-effort cleanup; ignore individual file errors
                continue
    except Exception:
        # Avoid impacting main flow if cleanup fails
        pass


@router.post("/start-session")
async def start_session():
    """Start a new SOC generation session."""
    session_id = str(uuid.uuid4())
    
    # Get initial questions from the service
    from services.soc_service import get_next_questions
    initial_questions = get_next_questions({"data": {}})
    
    return JSONResponse(
        content={
            "session_id": session_id,
            "message": "Hello! I'll help you generate a SOC document. Please provide the details.",
            "data_collected": {},
            "next_questions": initial_questions,
            "is_complete": False,
        }
    )


@router.post("/chat", response_model=SessionResponse)
async def chat(chat_message: ChatMessage):
    """Handle chat conversation for SOC generation."""
    result = soc_service.process_conversation(
        session_id=chat_message.session_id,
        user_prompt=chat_message.message
    )
    
    if result["status"] == "complete":
        return SessionResponse(
            session_id=chat_message.session_id,
            message="Perfect! Your SOC document has been generated successfully.",
            data_collected=result.get("final_output", {}),
            next_questions=[],
            is_complete=True,
        )
    else:
        return SessionResponse(
            session_id=chat_message.session_id,
            message="I've recorded your information. Let me ask the next question.",
            data_collected=result.get("final_output", {}),
            next_questions=result.get("questions_for_user", []),
            is_complete=False,
        )


@router.post("/generate-soc")
async def generate_soc(request_data: dict, request: Request = None, background_tasks: BackgroundTasks = None):
    """Generate SOC document from session data."""
    request_start_time = time.perf_counter()
    try:
        # Best-effort cleanup of old generated files to avoid disk bloat
        cleanup_old_files(SAVE_FOLDER, days=7)

        session_id = request_data.get("session_id")
        
        if not session_id:
            return JSONResponse(
                status_code=400,
                content={"error": "session_id is required"}
            )
        
        # Get session data
        session_data = get_session(session_id)
        if not session_data:
            return JSONResponse(
                status_code=404,
                content={"error": "Session not found"}
            )
        
        # Get final output data
        final_output = session_data.get("final_output", {})
        
        # Import SectionContent for nested structure
        from schemas.soc import SectionContent
        
        # Helper function to convert dict to SectionContent
        def to_section_content(data):
            if data and isinstance(data, dict):
                try:
                    return SectionContent(**data)
                except:
                    return None
            return None
        
        # Convert session data to SOCData format with nested structure
        soc_data = SOCData(
            session_id=session_id,
            title=final_output.get("title") or session_data.get("title", "STATEMENT OF CASE"),
            comprehensive_answer=final_output.get("comprehensive_answer") or session_data.get("comprehensive_answer", ""),
            user_introduction_answer=final_output.get("user_introduction_answer") or session_data.get("user_introduction_answer", ""),
            user_proposal_answer=final_output.get("user_proposal_answer") or session_data.get("user_proposal_answer", ""),
            user_justification_answer=final_output.get("user_justification_answer") or session_data.get("user_justification_answer", ""),
            user_financial_answer=final_output.get("user_financial_answer") or session_data.get("user_financial_answer", ""),
            user_summary_answer=final_output.get("user_summary_answer") or session_data.get("user_summary_answer", ""),
            introduction_content=to_section_content(final_output.get("introduction_content")),
            proposal_content=to_section_content(final_output.get("proposal_content")),
            justification_content=to_section_content(final_output.get("justification_content")),
            financial_content=to_section_content(final_output.get("financial_content")),
            summary_content=to_section_content(final_output.get("summary_content"))
        )
        
        # Generate DOCX
        file_path = build_soc_doc(soc_data)
        filename = os.path.basename(file_path)

        # Log the request
        if request and background_tasks:
            user_id = _extract_user_id(request)
            prompt_text = (
                f"**SOC Simple Generation**\n\n"
                f"**Questions & Answers:**\n---\n"
                f"{_format_soc_conversation(session_data)}"
            )
            answer_text = _format_soc_answer(session_data, final_output)
            background_tasks.add_task(
                _log_request,
                user_id,
                "soc_simple",
                prompt_text,
                answer_text,
                time.perf_counter() - request_start_time,
            )

        return FileResponse(
            path=file_path,
            filename=filename,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        )
    except Exception as e:
        tb_str = traceback.format_exc()
        print(f"ERROR during SOC generation: {e}\n{tb_str}")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to generate SOC: {str(e)}"}
        )


@router.get("/session/{session_id}")
async def get_session_info(session_id: str):
    """Get session information."""
    session_data = get_session(session_id)
    if not session_data:
        raise HTTPException(status_code=404, detail="Session not found")
    
    return JSONResponse(
        content={
            "session_id": session_id,
            "data_collected": session_data.get("extracted_data", {}).dict() if hasattr(session_data.get("extracted_data"), "dict") else {},
            "is_complete": len(session_data.get("missing_fields", [])) == 0,
        }
    )


@router.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Delete a session."""
    from services.soc_service import SESSIONS
    if session_id in SESSIONS:
        del SESSIONS[session_id]
        return JSONResponse(content={"message": "Session deleted"})
    raise HTTPException(status_code=404, detail="Session not found")
