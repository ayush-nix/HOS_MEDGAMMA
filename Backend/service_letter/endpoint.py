from fastapi import APIRouter, HTTPException, Form, Depends, UploadFile, File, Request, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any, Tuple
import uuid
import os
import io
import base64
import httpx
from datetime import datetime, timedelta
import re
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_LINE_SPACING
from docx.shared import Pt, Inches
from docx.oxml.ns import qn
from config import Config
import json
import traceback
import time
from services.sender_service import get_sender_service
from schemas.sender import SenderInfo
from auth_dependency import get_current_user_id

# Import ChatOllama instead of Ollama
try:
    from langchain_community.chat_models import ChatOllama
    _OLLAMA_AVAILABLE = True
except Exception:
    _OLLAMA_AVAILABLE = False

router = APIRouter()

# ── Centralized Logging Helpers ────────────────────────────────
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")
_logger_client = None


def _get_logger_client():
    global _logger_client
    if _logger_client is None:
        _logger_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    return _logger_client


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


def _format_qa_pairs(qa_pairs: list) -> str:
    """Format Q&A pairs as markdown."""
    if not qa_pairs:
        return "No Q&A pairs recorded."
    lines = []
    for qa in qa_pairs:
        if isinstance(qa, dict):
            q = qa.get("question", "User input")
            a = qa.get("answer", "")
            lines.append(f"**Q:** {q}  ")
            lines.append(f"**A:** {a}\n")
    return "\n".join(lines) if lines else "No Q&A pairs recorded."


def _format_content_blocks(blocks: list, max_blocks: int = 50) -> str:
    """Format content blocks as markdown, including table support."""
    if not blocks:
        return "No content blocks."
    parts = []
    for block in blocks[:max_blocks]:
        if isinstance(block, dict):
            btype = block.get("type", "unknown")
            number = block.get("number", "")

            if btype == "table":
                # Render as a proper markdown table
                headers = block.get("headers", [])
                rows = block.get("rows", [])
                if headers:
                    parts.append(f"### {number}. Table")
                    header_row = "| " + " | ".join(str(h) for h in headers) + " |"
                    separator = "| " + " | ".join("---" for _ in headers) + " |"
                    parts.append(header_row)
                    parts.append(separator)
                    for row in rows:
                        row_str = "| " + " | ".join(str(cell) for cell in row) + " |"
                        parts.append(row_str)
                    parts.append("")
            else:
                text = block.get("text", "")
                parts.append(f"### {number}. {btype.replace('_', ' ').title()}\n{text}\n")
    if len(blocks) > max_blocks:
        parts.append(f"... and {len(blocks) - max_blocks} more blocks")
    return "\n".join(parts)


def _format_extracted_fields(session_data: dict) -> str:
    """Format extracted session data fields as markdown."""
    parts = []
    if session_data.get("title"):
        parts.append(f"- **Title:** {session_data['title']}")
    if session_data.get("file_reference"):
        parts.append(f"- **File Reference:** {session_data['file_reference']}")
    addr = session_data.get("addressee_1", [])
    if addr and isinstance(addr, list):
        parts.append(f"- **Addressee:** {', '.join(str(a) for a in addr)}")
    if session_data.get("additional_details") and session_data["additional_details"] != "none":
        parts.append(f"- **Additional Details:** {session_data['additional_details']}")
    return "\n".join(parts) if parts else "No fields extracted."


# --- Enhanced Logging Helper ---
def print_bordered(text: str, title: str = ""):
    """Prints text inside a bordered box for clear logging."""
    lines = str(text).split('\n')
    max_len = max(len(line) for line in lines) if lines else 0
    if title:
        max_len = max(max_len, len(title) + 2)

    border = f"+{'=' * (max_len + 2)}+"
    
    print(border)
    if title:
        print(f"| {title.center(max_len)} |")
        print(f"+{'-' * (max_len + 2)}+")
        
    for line in lines:
        print(f"| {line.ljust(max_len)} |")
    print(border)

# In-memory session storage
sessions = {}

# Document generation folder
SAVE_FOLDER = Config.SAVE_FOLDER
os.makedirs(SAVE_FOLDER, exist_ok=True)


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


# Pydantic models
class ChatMessage(BaseModel):
    message: str
    session_id: str
    batch_answers: Optional[Dict[str, str]] = None  # {question: answer} for batch mode


class ServiceLetterData(BaseModel):
    session_id: str
    # Header Section
    telephone: Optional[str] = None

    # Address Section
    sender_address: Optional[List[str]] = None
    file_reference: Optional[str] = None
    date: Optional[str] = None
    addressee_1: Optional[List[str]] = None
    addressee_2: Optional[List[str]] = None

    # Content Section
    title: Optional[str] = None
    subject: Optional[str] = None
    topic: Optional[str] = None
    is_personal_application: Optional[bool] = False
    salutation: Optional[str] = "Dear Sir/Madam"
    main_content: Optional[Dict[str, Any]] = None

    # Signatory Section
    signatory_name: Optional[str] = None
    signatory_rank: Optional[str] = None
    signatory_appointment: Optional[str] = None
    for_or_ic: Optional[str] = "For"

    # Additional Sections
    addressee_3: Optional[List[str]] = None
    addressee_4: Optional[List[str]] = None


class SessionResponse(BaseModel):
    session_id: str
    message: str
    data_collected: Dict[str, Any]
    next_questions: List[str]
    is_complete: bool


# Helper functions
def get_session(session_id: str) -> Dict[str, Any]:
    if session_id not in sessions:
        # Auto-populate date from system
        from datetime import datetime
        current_date = datetime.now().strftime("%d-%m-%Y")
        
        sessions[session_id] = {
            "data": {
                "date": current_date  # Auto-populate date from system
            },
            "conversation_history": [],
            "qa_pairs": [],  # Raw {question, answer} pairs — extracted at generation time
            "required_fields": [
                "title",
                "file_reference",
                "addressee_1",
            ],
        }
    else:
        # Ensure date is always set (auto-populate if missing)
        if not sessions[session_id]["data"].get("date"):
            from datetime import datetime
            sessions[session_id]["data"]["date"] = datetime.now().strftime("%d-%m-%Y")
    return sessions[session_id]


def _maybe_llm_generate(prompt: str, use_json_format: bool = False) -> str:
    """Invokes the LLM and correctly extracts the string content from the response."""
    if not _OLLAMA_AVAILABLE:
        return ""
    try:
        model_kwargs = {}
        if use_json_format:
            model_kwargs['format'] = 'json'
        
        llm = ChatOllama(
            model=os.environ.get('OLLAMA_MODEL', 'gpt-oss:20b'),
            base_url=os.environ.get('OLLAMA_BASE_URL', 'http://host.docker.internal:11434'),
            num_ctx=32000,
            **model_kwargs
        )
        response = llm.invoke(prompt)
        return response.content.strip()
    except Exception as e:
        print_bordered(f"ERROR calling LLM: {e}", "LLM INVOCATION ERROR")
        return ""


def classify_modification(modification_request: str, previous_blocks: list) -> str:
    """Classify a user modification as INCREMENTAL, RESHAPE, or FULL_REGEN.
    
    Uses LLM classification for all cases.
    - INCREMENTAL: change/add/remove ONE specific block, preserve everything else
    - RESHAPE: reorganize existing content into a new structure (e.g., different # of points)
    - FULL_REGEN: discard everything and start fresh
    """
    if _OLLAMA_AVAILABLE:
        classify_prompt = f"""You are classifying a user's modification request for a formal letter.

The letter currently has {len(previous_blocks)} content blocks.

User's request: "{modification_request}"

Classify this request as exactly ONE of:

INCREMENTAL — user wants to change, add, or remove ONE specific thing without touching the rest.
Examples: "add a point about X", "change point 3 to mention Y", "remove point 5", "add 7.2 subpoint", "mention the CO's name in point 2", "add a table between points 4 and 5"

RESHAPE — user wants to change the STRUCTURE or COUNT of points, but keep the existing content.
Examples: "make 9 points", "split point 3 into two", "add 2 more points", "make point 6 have 3 subpoints", "flatten the structure", "no subpoints", "make it more detailed with more points"

FULL_REGEN — user wants to discard everything and start fresh.
Examples: "start over", "rewrite the whole letter", "redo from scratch", "completely change the content"

Reply with ONLY the single word: INCREMENTAL, RESHAPE, or FULL_REGEN"""

        resp = _maybe_llm_generate(classify_prompt)
        resp_upper = resp.strip().upper() if resp else ""
        
        if "FULL_REGEN" in resp_upper:
            print_bordered(f"Classification: FULL_REGEN (LLM)", "CLASSIFY")
            return "FULL_REGEN"
        elif "RESHAPE" in resp_upper:
            print_bordered(f"Classification: RESHAPE (LLM)", "CLASSIFY")
            return "RESHAPE"
        elif "INCREMENTAL" in resp_upper:
            print_bordered(f"Classification: INCREMENTAL (LLM)", "CLASSIFY")
            return "INCREMENTAL"
    
    # Default: INCREMENTAL is safest (preserves content)
    print_bordered(f"Classification: INCREMENTAL (default fallback)", "CLASSIFY")
    return "INCREMENTAL"




def _split_address_intelligently(address_text: str) -> List[str]:
    """Intelligently split address text into natural lines (variable length, not limited to 2)."""
    if not address_text or not address_text.strip():
        return []
    
    # Clean the address
    address_text = address_text.strip()
    
    # If it's already split by newlines, use those
    if '\n' in address_text:
        lines = [line.strip() for line in address_text.split('\n') if line.strip()]
        return lines  # Return ALL lines
    
    # If it contains common separators, split by them
    separators = [', and ', ' and ', ', ', ' - ', ' / ']
    for sep in separators:
        if sep in address_text:
            parts = [part.strip() for part in address_text.split(sep) if part.strip()]
            if len(parts) >= 2:
                return parts  # Return ALL parts
    
    # If it's a single long line, try to split at natural break points
    words = address_text.split()
    if len(words) > 6:  # If more than 6 words, split into ~3 line chunks
        chunk_size = max(2, len(words) // 3)
        lines = []
        for i in range(0, len(words), chunk_size):
            lines.append(' '.join(words[i:i+chunk_size]))
        return lines
    elif len(words) > 3:
        mid_point = len(words) // 2
        return [' '.join(words[:mid_point]), ' '.join(words[mid_point:])]
    
    # If it's short, just return as single line
    return [address_text]


def _addresses_are_equal(addr1: List[str], addr2: List[str]) -> bool:
    """Compare two address lists exactly (case-insensitive, whitespace-stripped)."""
    if not addr1 or not addr2:
        return False
    # Normalize: lowercase, strip whitespace, remove empty lines
    norm1 = [line.strip().lower() for line in addr1 if line.strip()]
    norm2 = [line.strip().lower() for line in addr2 if line.strip()]
    if not norm1 or not norm2:
        return False
    return norm1 == norm2


def _address_already_exists(new_addr: List[str], session_data: Dict[str, Any]) -> bool:
    """Check if a given address already exists in any addressee_N field."""
    for key, val in session_data.items():
        if key.startswith("addressee_") and isinstance(val, list):
            if _addresses_are_equal(new_addr, val):
                return True
    return False


def get_next_questions(session_data: Dict[str, Any]) -> List[str]:
    """Get ALL remaining questions at once (batch mode)."""
    data = session_data["data"]

    # Priority order for asking questions
    # Note: telephone, sender_address, signatory_name, signatory_rank, signatory_appointment
    # are now fetched from database, not asked via chat
    # Note: date is auto-populated from system, not asked
    question_priority = [
        ("title", "What is the main topic or subject of the letter?"),
        ("file_reference", "What is the file reference number?"),
        ("addressee_1", "What is the primary recipient's address?"),
    ]
    
    # Ensure date is set (auto-populate if missing)
    if not data.get("date"):
        from datetime import datetime
        data["date"] = datetime.now().strftime("%d-%m-%Y")
    
    # Collect ALL missing field questions
    questions = []
    for field, question in question_priority:
        field_value = data.get(field)
        # Treat "none" as a valid value (user declined, but field is filled)
        if isinstance(field_value, str) and field_value.lower().strip() == "none":
            continue  # Field is filled with "none", move to next
        if not field_value:
            questions.append(question)
    
    # Ask for additional details at the very end - after all required fields are collected
    all_required_filled = all(
        data.get(field)
        for field, _ in question_priority
    )
    
    additional_details_value = data.get("additional_details")
    has_additional_details = additional_details_value and not (isinstance(additional_details_value, str) and additional_details_value.lower().strip() == "none")
    if all_required_filled and not has_additional_details and "_additional_details_asked" not in data:
        questions.append("Would you like to provide any additional information or specific details about the topic that should be included in the letter? (optional - you can say 'no' or 'skip' if not needed)")
    
    return questions  # Return ALL remaining questions


def missing_fields(data: Dict[str, Any], required_fields: List[str]) -> List[str]:
    """Get missing required fields. Treat 'none' as a valid value (field is filled)."""
    missing = []
    for field in required_fields:
        field_value = data.get(field)
        # If field is "none" (string), it's considered filled (user declined)
        if isinstance(field_value, str) and field_value.lower().strip() == "none":
            continue  # Field is filled with "none"
        if not field_value:
            missing.append(field)
    return missing


def is_data_complete(session_data: Dict[str, Any]) -> bool:
    return len(missing_fields(session_data["data"], session_data["required_fields"])) == 0


# Document generation functions
def _new_service_doc() -> Document:
    doc = Document()
    section = doc.sections[0]

    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.5)
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)

    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    style.font.size = Pt(12)

    return doc


def build_service_letter_doc(data: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]]]:
    """Builds the service letter .docx file."""
    doc = _new_service_doc()
    section = doc.sections[0]

    # Header/footer classification
    # Header and footer removed as per requirement

    p = doc.add_paragraph("")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    content_width = section.page_width - section.left_margin - section.right_margin
    colon_tab = Inches(1.2)
    right_tab = content_width - Inches(0.05)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(12)

    ts = p.paragraph_format.tab_stops
    ts.add_tab_stop(colon_tab)
    ts.add_tab_stop(right_tab, alignment=WD_TAB_ALIGNMENT.RIGHT)

    p.add_run("Tele")
    p.add_run(":")
    p.add_run(f" {data.get('telephone', '')}")

    p = doc.add_paragraph("")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    sender_address = data.get("sender_address", [])
    for line in sender_address:
        p = doc.add_paragraph(line)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    # Ensure file reference is always treated as a string (LLM may return int)
    raw_file_ref = data.get("file_reference", "")
    if raw_file_ref is None:
        raw_file_ref = ""
    file_ref = str(raw_file_ref).rstrip(" .")
    date_str = data.get("date", "") or ""
    p = doc.add_paragraph(f"{file_ref} dt {date_str}")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    # Collect all recipients dynamically
    all_recipients = []
    recipient_keys = [key for key in data.keys() if key.startswith("addressee_") and key != "addressee_1"]
    recipient_keys.sort(key=lambda x: int(x.split("_")[1]) if x.split("_")[1].isdigit() else 999)
    
    # Add primary recipient
    addressee_1 = data.get("addressee_1", [])
    if addressee_1:
        all_recipients.append(addressee_1)
    
    # Add additional recipients
    for key in recipient_keys:
        recipient = data.get(key, [])
        if recipient:
            all_recipients.append(recipient)
    
    # Show first 2 recipients after file reference
    for i, recipient in enumerate(all_recipients[:2]):
        for line in recipient:
            p = doc.add_paragraph(line)
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
        
        if i < len(all_recipients[:2]) - 1:  # Add spacing between recipients
            p = doc.add_paragraph("")
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph("")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    title = data.get("title") or data.get("subject") or data.get("topic")
    if not title:
        title = "SUBJECT TITLE"
    else:
        title = title.strip()
    if data.get("is_personal_application"):
        title = f"PERSONAL APPLICATION: {title}"
    tp = doc.add_paragraph()
    tp.paragraph_format.space_before = Pt(0)
    tp.paragraph_format.space_after = Pt(0)
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = tp.add_run(title.upper())
    tr.bold = True

    p = doc.add_paragraph("")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph(data.get("salutation", "Dear Sir/Madam"))
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph("")
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    main_content = data.get("main_content", {}) or {}

    # Support new flexible content_blocks format
    content_blocks = main_content.get("content_blocks", [])

    if not content_blocks:
        # Check for legacy format (paragraph_1, sub_paragraphs, paragraph_2)
        para1 = (main_content.get("paragraph_1") or "").strip()
        subs = main_content.get("sub_paragraphs", [])
        para2 = (main_content.get("paragraph_2") or "").strip()
        
        if para1 and subs and para2:
            # Convert legacy format to content_blocks
            content_blocks.append({"type": "paragraph", "number": "1", "text": para1})
            for idx, sub in enumerate(subs, 1):
                content_blocks.append({"type": "sub_paragraph", "number": f"1.{idx}", "text": sub})
            content_blocks.append({"type": "paragraph", "number": "2", "text": para2})

    if not content_blocks:
        topic = data.get("title") or data.get("subject") or data.get("topic") or ""
        additional_details_raw = data.get("additional_details", "")
        # Only use additional_details if it's not "none"
        additional_details = ""
        if additional_details_raw and isinstance(additional_details_raw, str) and additional_details_raw.lower().strip() != "none":
            additional_details = additional_details_raw.strip()
        
        # Check if we have previous content_blocks for modification
        previous_blocks = data.get("_last_content_blocks", [])
        modification_request = data.get("_modification_request", "")
        
        # --- 3-MODE CLASSIFICATION ---
        mod_mode = None
        if previous_blocks and modification_request and _OLLAMA_AVAILABLE:
            mod_mode = classify_modification(modification_request, previous_blocks)
        
        # --- MODE 1: INCREMENTAL EDIT ---
        if mod_mode == "INCREMENTAL" and previous_blocks:
            print_bordered(f"INCREMENTAL: '{modification_request}'", "EDIT MODE")
            
            edit_prompt = f"""You are editing an existing military service letter. The user wants a SPECIFIC change.

CURRENT CONTENT BLOCKS (this is the existing letter content — preserve ALL of it except where the user asks for changes):
{json.dumps(previous_blocks, indent=2)}

USER'S MODIFICATION REQUEST:
"{modification_request}"

INSTRUCTIONS:
1. Apply ONLY the requested change. Do NOT rewrite, remove, or modify any other blocks.
2. If the user asks to ADD a new point/block, insert it at the correct position and keep everything else exactly the same.
3. If the user asks to MODIFY a specific point, change only that point's text.
4. If the user asks to DELETE something, remove only that block.
5. Preserve ALL existing tables, paragraphs, and sub_paragraphs that the user did NOT mention.
6. Keep the same numbering scheme. If inserting a new block, adjust numbering of subsequent blocks if needed.
7. Each block must have: "type" ("paragraph", "sub_paragraph", or "table"), "number", and "text" (or "headers"/"rows" for tables).
8. Return the COMPLETE content_blocks array (all blocks, modified and unmodified) as valid JSON.

CRITICAL TABLE RULES:
9. When a table is being MOVED (not modified), copy its "headers" and "rows" arrays EXACTLY as they appear in the input — do NOT summarise, truncate, or omit any rows.
10. When a table already exists and the user did NOT ask to change the table content, reproduce every single row of data unchanged.

NUMBERING CLARIFICATION (VERY IMPORTANT):
11. "First point" or "point 1" = the block numbered "1" (top-level). "Second point" or "point 2" = block numbered "2" (top-level). "Third point" = block "3", etc.
12. Sub-points like "1.1", "1.2", "2.1" are NOT "second point" or "third point". They are sub-points of their parent. "1.2" is the second sub-point of point 1, NOT "the second point".
13. If the user says "before second point", that means BEFORE the block with number "2", NOT before "1.2".

Return ONLY valid JSON with key: content_blocks (array of block objects)"""

            resp = _maybe_llm_generate(edit_prompt, use_json_format=True)
            try:
                js = json.loads(resp) if resp else {}
                content_blocks = js.get("content_blocks", [])
                if content_blocks:
                    print_bordered(f"Incremental edit: {len(content_blocks)} blocks (was {len(previous_blocks)})", "EDIT RESULT")
            except Exception as e:
                print_bordered(f"Incremental edit failed: {e}, falling back to reshape", "EDIT FALLBACK")
                mod_mode = "RESHAPE"  # fall back to reshape
        
        # --- MODE 2: RESHAPE (reorganize existing content into new structure) ---
        if mod_mode == "RESHAPE" and previous_blocks:
            print_bordered(f"RESHAPE: '{modification_request}'", "RESHAPE MODE")
            
            reshape_prompt = f"""You are restructuring an existing military service letter. The user wants a DIFFERENT STRUCTURE but the same core content.

CURRENT CONTENT BLOCKS (this is the existing letter content — use this as source material):
{json.dumps(previous_blocks, indent=2)}

USER'S RESTRUCTURING REQUEST:
"{modification_request}"

INSTRUCTIONS:
1. Reorganize and redistribute the EXISTING content into the new structure requested by the user.
2. Expand content naturally from the existing paragraphs to fill new points — do NOT invent completely unrelated content.
3. NEVER use placeholder text like "Text.", "[content here]", or generic filler. Every point must have a real, substantive sentence derived from or related to the existing content.
4. Preserve ALL existing tables unless the user explicitly asked to remove them. When preserving a table, copy its "headers" and "rows" arrays EXACTLY — do NOT summarise, truncate, or omit any rows.
5. If the user asks for more points than current content supports, elaborate on existing themes — add detail, split compound sentences into separate points, add procedural steps, etc.
6. Maintain military formal tone throughout. Write in third-person impersonal voice.
7. Each block must have: "type" ("paragraph", "sub_paragraph", or "table"), "number", and "text" (or "headers"/"rows" for tables).
8. Return the COMPLETE restructured content_blocks array as valid JSON.

NUMBERING CLARIFICATION (VERY IMPORTANT):
9. "First point" or "point 1" = the block numbered "1" (top-level). "Second point" or "point 2" = block numbered "2" (top-level). "Third point" = block "3", etc.
10. Sub-points like "1.1", "1.2", "2.1" are NOT "second point" or "third point". They are sub-points of their parent.
11. If the user says "before second point", that means BEFORE the block with number "2", NOT before "1.2".

Return ONLY valid JSON with key: content_blocks (array of block objects)"""

            resp = _maybe_llm_generate(reshape_prompt, use_json_format=True)
            try:
                js = json.loads(resp) if resp else {}
                content_blocks = js.get("content_blocks", [])
                if content_blocks:
                    print_bordered(f"Reshape: {len(content_blocks)} blocks (was {len(previous_blocks)})", "RESHAPE RESULT")
            except Exception as e:
                print_bordered(f"Reshape failed: {e}, falling back to full regen", "RESHAPE FALLBACK")
                content_blocks = []
                # Fall through to full generation below
        
        # --- MODE 3: FULL_REGEN (only when user explicitly wants to discard everything) ---
        if mod_mode == "FULL_REGEN" and modification_request:
            print_bordered(f"FULL REGEN: '{modification_request}'", "FULL REGEN MODE")
            # Use ONLY the modification request, not accumulated additional_details
            additional_details = modification_request
        
        # --- FULL GENERATION MODE: Generate from scratch ---
        if not content_blocks:
            # DO NOT include sender information from MongoDB in LLM context
            context = f"""
            Subject: {topic}
            To: {', '.join(data.get('addressee_1', []))}
            Reference: {data.get('file_reference', '')}
            """
            
            if additional_details:
                context += f"\n            Additional Information: {additional_details}"

            # Detect formatting instructions from additional_details
            formatting_instruction = ""
            if additional_details:
                format_keywords = ["sub-point", "subpoint", "numbering", "roman", "alphabet", "(a)", "(b)", "(i)", "(ii)", "bullet", "format"]
                has_format_request = any(kw in additional_details.lower() for kw in format_keywords)
                if has_format_request:
                    formatting_instruction = f"""
FORMATTING OVERRIDE FROM USER: The user has specified custom formatting preferences in their additional details.
Follow their formatting instructions for numbering/labeling of content blocks.
User said: "{additional_details}"
"""

            # Detect table request from additional_details
            table_instruction = ""
            if additional_details:
                table_keywords = ["table", "tabular", "columns", "rows"]
                has_table_request = any(kw in additional_details.lower() for kw in table_keywords)
                if has_table_request:
                    table_instruction = """
TABLE SUPPORT: The user has requested a table. Include a content block with type "table".
The table block should have:
- "type": "table"
- "headers": array of column header strings
- "rows": array of arrays (each inner array is one row of data)
Fill the table using information already available in the letter context above (topic, file reference, addressee, additional details, etc.).
Only leave a cell empty if no relevant information is available for it. Do NOT invent data that has no basis in the context.
If the user explicitly asks for an empty table or a blank template, then leave the rows empty.
"""

            if _OLLAMA_AVAILABLE and topic:
                # Only mention table type if user explicitly requested one
                type_options = '"paragraph" or "sub_paragraph"'
                table_block_schema = ""
                if table_instruction:
                    type_options = '"paragraph", "sub_paragraph", or "table"'
                    table_block_schema = """
                For table type blocks:
                - "type": "table"
                - "headers": array of column header strings
                - "rows": array of arrays (each inner array is one row)
                """
                
                prompt = f"""Generate formal military service letter content for the following topic:
                Topic: {topic}
                Context: {context}
                {f'Additional Details Provided: {additional_details}' if additional_details else ''}

                Generate content as a JSON object with a "content_blocks" array.
                Each block is an object with:
                - "type": one of {type_options}
                - "number": the numbering label (e.g., "1", "1.1", "1.1.1", "2", "2.1", "3", or custom like "(a)", "(b)")
                - "text": the paragraph text (for paragraph/sub_paragraph types)
                {table_block_schema}
                
                DEFAULT STRUCTURE (use this unless user specifies otherwise):
                - Block 1 (number "1"): Opening paragraph (2-3 sentences) referencing previous communication or establishing purpose
                - Blocks 1.1, 1.2 (sub_paragraphs): Specific details or requirements
                - Block 2 (number "2"): Closing paragraph (1-2 sentences) with action required or conclusion
                
                You may generate MORE blocks if the topic requires it (e.g., 1, 1.1, 1.2, 1.3, 2, 2.1, 2.2, 3).
                Use as many sub-levels as needed (1.1.1, 1.1.2, etc.)
                
                {formatting_instruction}
                {table_instruction}
                
                CRITICAL: Do NOT include any tables unless the user explicitly asked for one.
                
                Make it formal, specific to the topic, and follow military correspondence style.
                Write entirely in a formal third-person, impersonal voice. Do not use first-person pronouns like "I", "we", "our", or "us"; prefer constructions such as "it is proposed that", "it is requested that", or "the unit proposes that".
                {"Incorporate the additional details provided above into the content naturally." if additional_details else ""}
                
                CRITICAL: Generate real, substantive military content for EVERY point. NEVER use placeholder text like "Text.", "[content here]", or generic filler. Each point must contain a full, professional sentence relevant to the topic.
                
                Return ONLY valid JSON with key: content_blocks (array of block objects)"""

            resp = _maybe_llm_generate(prompt, use_json_format=True)
            try:
                import json as _json
                js = _json.loads(resp) if resp else {}
                content_blocks = js.get("content_blocks", [])
                # Also check for legacy format in response
                if not content_blocks:
                    p1 = js.get("paragraph_1", "")
                    sp = js.get("sub_paragraphs", [])
                    p2 = js.get("paragraph_2", "")
                    if p1:
                        content_blocks.append({"type": "paragraph", "number": "1", "text": p1})
                    for idx, sub in enumerate(sp, 1):
                        content_blocks.append({"type": "sub_paragraph", "number": f"1.{idx}", "text": sub})
                    if p2:
                        content_blocks.append({"type": "paragraph", "number": "2", "text": p2})
            except Exception:
                pass

        # Fallback if LLM failed or not available
        if not content_blocks:
            if "procurement" in topic.lower():
                content_blocks = [
                    {"type": "paragraph", "number": "1", "text": f"With reference to the requirement for {topic}, approval is sought for initiating the procurement process as per laid down procedures."},
                    {"type": "sub_paragraph", "number": "1.1", "text": "The procurement is essential for operational requirements and falls within the allocated budget"},
                    {"type": "sub_paragraph", "number": "1.2", "text": "All technical specifications have been vetted by the concerned department and meet the required standards"},
                    {"type": "paragraph", "number": "2", "text": "You are requested to accord approval for the procurement at the earliest to avoid operational delays."},
                ]
            elif "leave" in topic.lower() or "application" in topic.lower():
                content_blocks = [
                    {"type": "paragraph", "number": "1", "text": f"The undersigned wishes to apply for {topic} as per the provisions of leave rules applicable to service personnel."},
                    {"type": "sub_paragraph", "number": "1.1", "text": "The leave is requested for personal reasons and all pending duties will be completed before proceeding"},
                    {"type": "sub_paragraph", "number": "1.2", "text": "Necessary arrangements have been made for handling responsibilities during the absence period"},
                    {"type": "paragraph", "number": "2", "text": "Your kind approval for the same is solicited."},
                ]
            elif "transfer" in topic.lower() or "posting" in topic.lower():
                content_blocks = [
                    {"type": "paragraph", "number": "1", "text": f"Reference the ongoing posting cycle, this letter pertains to {topic}."},
                    {"type": "sub_paragraph", "number": "1.1", "text": "The transfer is being requested keeping in view the organizational requirements and personal circumstances"},
                    {"type": "sub_paragraph", "number": "1.2", "text": "All formalities related to the current posting have been completed and clearance obtained"},
                    {"type": "paragraph", "number": "2", "text": "An early decision in this matter would be highly appreciated."},
                ]
            else:
                content_blocks = [
                    {"type": "paragraph", "number": "1", "text": f"This letter is in reference to {topic}. The matter requires your attention and necessary action."},
                    {"type": "sub_paragraph", "number": "1.1", "text": "All relevant documentation and supporting materials have been compiled and are attached herewith"},
                    {"type": "sub_paragraph", "number": "1.2", "text": "The matter has been reviewed at the appropriate level and meets all regulatory requirements"},
                    {"type": "paragraph", "number": "2", "text": "You are requested to examine the matter and provide necessary direction for further action."},
                ]

    # Render content_blocks into the document
    prev_block_type = None
    for block in content_blocks:
        # Guard: LLM may return strings instead of dicts
        if isinstance(block, str):
            block = {"type": "paragraph", "number": "", "text": block}
        if not isinstance(block, dict):
            continue
        block_type = block.get("type", "paragraph")
        number = block.get("number", "")
        text = block.get("text", "").strip() if block.get("text") else ""
        
        if block_type == "table":
            # Render a table
            headers = block.get("headers", [])
            rows = block.get("rows", [])
            if headers:
                # Add spacing before table
                p = doc.add_paragraph("")
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
                
                num_cols = len(headers)
                table = doc.add_table(rows=1 + len(rows), cols=num_cols)
                table.style = 'Table Grid'
                
                # Indent the table to align with text content (past the number label)
                # Base offset of 0.5" accounts for the number label + tab
                level = number.count('.') if number else 0
                indent_emu = Inches(level * 0.5 + 0.5)
                
                from docx.oxml.ns import qn
                from lxml import etree
                tbl = table._tbl
                tbl_pr = tbl.tblPr if tbl.tblPr is not None else tbl._add_tblPr()
                tbl_ind = tbl_pr.find(qn('w:tblInd'))
                if tbl_ind is None:
                    tbl_ind = etree.SubElement(tbl_pr, qn('w:tblInd'))
                tbl_ind.set(qn('w:w'), str(int(indent_emu / 12700 * 20)))
                tbl_ind.set(qn('w:type'), 'dxa')
                
                # Constrain table width to fit within page margins
                available_width = content_width - indent_emu
                available_width_twips = int(available_width / 12700 * 20)
                
                # Set explicit total table width (prevents Word from auto-expanding)
                tbl_w = tbl_pr.find(qn('w:tblW'))
                if tbl_w is None:
                    tbl_w = etree.SubElement(tbl_pr, qn('w:tblW'))
                tbl_w.set(qn('w:w'), str(available_width_twips))
                tbl_w.set(qn('w:type'), 'dxa')
                
                # Force fixed table layout (prevents content from stretching columns)
                tbl_layout = tbl_pr.find(qn('w:tblLayout'))
                if tbl_layout is None:
                    tbl_layout = etree.SubElement(tbl_pr, qn('w:tblLayout'))
                tbl_layout.set(qn('w:type'), 'fixed')
                
                # Distribute column widths evenly within the constrained width
                col_width = available_width // num_cols
                for col_idx in range(num_cols):
                    for row in table.rows:
                        row.cells[col_idx].width = col_width
                
                # Disable autofit so the explicit widths are respected
                table.autofit = False
                
                # Set headers
                for i, header in enumerate(headers):
                    cell = table.rows[0].cells[i]
                    cell.text = str(header)
                    for paragraph in cell.paragraphs:
                        for run in paragraph.runs:
                            run.bold = True
                            run.font.size = Pt(11)
                
                # Set rows
                for row_idx, row_data in enumerate(rows):
                    for col_idx, cell_val in enumerate(row_data):
                        if col_idx < num_cols:
                            cell = table.rows[row_idx + 1].cells[col_idx]
                            cell.text = str(cell_val) if cell_val else ""
                            for paragraph in cell.paragraphs:
                                for run in paragraph.runs:
                                    run.font.size = Pt(11)
                
                # Add spacing after table
                p = doc.add_paragraph("")
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
        else:
            # Paragraph or sub_paragraph
            if text and text.lower().startswith("subject:"):
                text = text.split(":", 1)[1].strip()
            
            # Determine indentation level from the number
            # "1" = level 0, "1.1" = level 1, "1.1.1" = level 2, etc.
            level = number.count('.') if number else 0
            
            # Add vertical spacing before each block (except first)
            if prev_block_type is not None:
                p = doc.add_paragraph("")
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
            
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            
            if level > 0:
                p.paragraph_format.left_indent = Inches(0.5 * level)
            
            label = f"{number}.\t" if number else ""
            p.add_run(f"{label}{text}")
        
        prev_block_type = block_type

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    signatory_name = data.get("signatory_name", "")
    signatory_rank = data.get("signatory_rank", "")
    signatory_appointment = data.get("signatory_appointment", "")

    if signatory_name:
        p = doc.add_paragraph("")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p = doc.add_paragraph(f"({signatory_name})")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p = doc.add_paragraph(signatory_rank)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p = doc.add_paragraph(signatory_appointment)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    # Show remaining recipients (3rd and beyond) in "Copy to" section
    remaining_recipients = all_recipients[2:] if len(all_recipients) > 2 else []
    
    if remaining_recipients:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        run = p.add_run("Copy to")
        run.bold = True
        p.add_run(":-")

        p = doc.add_paragraph("")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

        for recipient in remaining_recipients:
            for line in recipient:
                p = doc.add_paragraph(line)
                p.paragraph_format.space_before = Pt(0)
                p.paragraph_format.space_after = Pt(0)
            
            # Add spacing between recipients
            p = doc.add_paragraph("")
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)

    out_path = os.path.join(
        SAVE_FOLDER, f"SERVICE_LETTER_{datetime.now().strftime('%Y%m%d_%H%M%S')}.docx"
    )
    doc.save(out_path)
    return out_path, content_blocks


# API Endpoints
@router.post("/start-session")
async def start_session():
    session_id = str(uuid.uuid4())
    session = get_session(session_id)
    
    print_bordered(f"NEW SESSION STARTED: {session_id}", "SESSION START")
    print_bordered(f"Required fields: {session['required_fields']}", "REQUIRED FIELDS")
    
    next_questions = get_next_questions(session)
    print_bordered(f"Initial questions: {next_questions}", "INITIAL QUESTIONS")

    return JSONResponse(
        content={
            "session_id": session_id,
            "message": "Hello! I'll help you generate a service letter. Please provide the details.",
            "data_collected": {},
            "next_questions": next_questions,
            "is_complete": False,
        }
    )


def is_sender_info_complete(sender_info: Optional[Dict[str, Any]]) -> bool:
    """Check if sender information is complete and valid."""
    if not sender_info:
        return False
    
    # Check all required fields
    required_fields = ['name', 'rank', 'appointment', 'phone_number', 'address']
    for field in required_fields:
        value = sender_info.get(field)
        if not value:
            return False
        # Address should be a list with at least one non-empty string
        if field == 'address':
            if not isinstance(value, list) or len(value) == 0:
                return False
            if not any(line.strip() for line in value):
                return False
    
    return True


@router.post("/chat", response_model=SessionResponse)
async def chat(chat_message: ChatMessage, user_id: str = Depends(get_current_user_id)):
    # Check if sender info is complete before allowing chat
    sender_service = get_sender_service()
    sender_info = await sender_service.get_sender_by_user_id(user_id)
    
    if not is_sender_info_complete(sender_info):
        missing_sender_fields = []
        if not sender_info:
            missing_sender_fields = ['name', 'rank', 'appointment', 'phone_number', 'address']
        else:
            if not sender_info.get('name'):
                missing_sender_fields.append('name')
            if not sender_info.get('rank'):
                missing_sender_fields.append('rank')
            if not sender_info.get('appointment'):
                missing_sender_fields.append('appointment')
            if not sender_info.get('phone_number'):
                missing_sender_fields.append('phone_number')
            if not sender_info.get('address') or not any(sender_info.get('address', [])):
                missing_sender_fields.append('address')
        
        error_message = (
            "Please fill in your sender information first before starting the chat. "
            f"Missing fields: {', '.join(missing_sender_fields)}. "
            "You can find the sender information form in the sidebar."
        )
        
        return SessionResponse(
            session_id=chat_message.session_id,
            message=error_message,
            data_collected={},
            next_questions=[],
            is_complete=False,
        )
    
    session = get_session(chat_message.session_id)
    session["conversation_history"].append({"user": chat_message.message})
    
    # Log incoming message
    print_bordered(f"INCOMING MESSAGE: '{chat_message.message}'", "CHAT INPUT")
    print_bordered(f"Session ID: {chat_message.session_id}", "SESSION INFO")
    
    # --- STORE RAW Q&A PAIR, NO EXTRACTION ---
    
    if not chat_message.message.strip():
        # Empty message — frontend just wants the first question
        next_questions = get_next_questions(session)
        return SessionResponse(
            session_id=chat_message.session_id,
            message="Hello! I'll help you generate a service letter. Let me ask you some questions.",
            data_collected=session["data"],
            next_questions=next_questions,
            is_complete=False,
        )
    
    # Get the current question being answered
    current_questions = get_next_questions(session)
    current_question = current_questions[0] if current_questions else None
    message = chat_message.message.strip()
    
    # Store raw Q&A pair
    session["qa_pairs"].append({
        "question": current_question or "User modification request",
        "answer": message
    })
    
    print_bordered(f"Stored Q&A: Q='{current_question}' A='{message}'", "QA STORED")
    
    if not current_question:
        # All questions already answered — this is a modification/feedback message
        print_bordered(f"Post-completion feedback: '{message}'", "FEEDBACK")
        return SessionResponse(
            session_id=chat_message.session_id,
            message=f"Got it! I'll incorporate: \"{message}\". You can generate the letter again.",
            data_collected=session["data"],
            next_questions=[],
            is_complete=True,
        )
    
    # Mark field as answered (placeholder so get_next_questions advances)
    q_lower = current_question.lower()
    if "additional" in q_lower:
        session["data"]["_additional_details_asked"] = True
        session["data"]["additional_details"] = "_answered"
    elif "topic" in q_lower or "subject" in q_lower:
        session["data"]["title"] = "_answered"
    elif "file reference" in q_lower:
        session["data"]["file_reference"] = "_answered"
    elif "recipient" in q_lower or "addressee" in q_lower:
        session["data"]["addressee_1"] = ["_answered"]
    
    # Check if all questions are now answered
    next_questions = get_next_questions(session)
    
    if next_questions:
        return SessionResponse(
            session_id=chat_message.session_id,
            message="Got it!",
            data_collected=session["data"],
            next_questions=next_questions,
            is_complete=False,
        )
    
    # All questions answered
    print_bordered("All questions answered", "COMPLETE")
    return SessionResponse(
        session_id=chat_message.session_id,
        message="All information collected!",
        data_collected=session["data"],
        next_questions=[],
        is_complete=True,
    )


@router.post("/generate-letter")
async def generate_letter(
    service_data: ServiceLetterData,
    user_id: int = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    request_start_time = time.perf_counter()
    # Best-effort cleanup of old generated files to avoid disk bloat
    cleanup_old_files(SAVE_FOLDER, days=7)

    session = get_session(service_data.session_id)
    session["data"].update(service_data.dict(exclude_unset=True, exclude={"session_id"}))

    # Ensure date is set (auto-populate from system if missing)
    if not session["data"].get("date"):
        from datetime import datetime
        session["data"]["date"] = datetime.now().strftime("%d-%m-%Y")

    # Fetch sender information from database for the current user
    sender_service = get_sender_service()
    sender_info = await sender_service.get_sender_by_user_id(str(user_id))
    
    if sender_info:
        # Override sender fields with data from DB
        session["data"]["telephone"] = sender_info.get("phone_number", session["data"].get("telephone"))
        session["data"]["sender_address"] = sender_info.get("address", session["data"].get("sender_address"))
        session["data"]["signatory_name"] = sender_info.get("name", session["data"].get("signatory_name"))
        session["data"]["signatory_rank"] = sender_info.get("rank", session["data"].get("signatory_rank"))
        session["data"]["signatory_appointment"] = sender_info.get("appointment", session["data"].get("signatory_appointment"))
        print_bordered(f"Using sender data from DB for user {user_id}: {json.dumps(sender_info, indent=2)}", "SENDER DATA FROM DB")
    else:
        print_bordered(f"No sender information found for user {user_id}", "NO SENDER DATA")

    # --- SINGLE LLM CALL: Extract structured fields from all Q&A pairs ---
    qa_pairs = session.get("qa_pairs", [])
    if qa_pairs and _OLLAMA_AVAILABLE:
        qa_text = "\n".join([f"Q: {qa['question']}\nA: {qa['answer']}" for qa in qa_pairs])
        extraction_prompt = f"""Extract structured data from these question-answer pairs into JSON.

{qa_text}

Return a JSON object with these keys:
{{
  "title": "<subject/topic of the letter>",
  "file_reference": "<the reference number/code only, not the surrounding words>",
  "addressee_1": ["<line 1 of address>", "<line 2>", ...],
  "additional_details": "<extra info and any user modification requests, combined. Use 'none' if user declined and no modifications>"
}}

IMPORTANT:
- Extract ONLY the actual values, strip away conversational filler.
  Example: if user said "the file reference is ABC/123/G", return "ABC/123/G" NOT "the file reference is ABC/123/G".
- If the user's answer does not contain a concrete, usable value for a field (e.g., they said something vague, delegated it like "you decide", or gave a non-answer), then GENERATE an appropriate value based on the available context from other Q&A pairs. Never return a non-value phrase as the field value.
- For addressee_1, split the address into separate lines. Each line is one array element.
- If user said "no", "skip", "none" for additional details AND there are no modification requests, return "none".
- If there are "User modification request" entries, include their content in additional_details (e.g., "make more subpoints").
- Return ONLY valid JSON, no other text."""

        resp = _maybe_llm_generate(extraction_prompt, use_json_format=True)
        try:
            extracted = json.loads(resp) if resp else {}
            if extracted.get("title"):
                session["data"]["title"] = extracted["title"]
            if extracted.get("file_reference"):
                session["data"]["file_reference"] = extracted["file_reference"]
            if extracted.get("addressee_1"):
                addr = extracted["addressee_1"]
                if isinstance(addr, str):
                    addr = _split_address_intelligently(addr)
                session["data"]["addressee_1"] = addr
            if extracted.get("additional_details"):
                session["data"]["additional_details"] = extracted["additional_details"]
            print_bordered(json.dumps(extracted, indent=2), "EXTRACTED FROM QA PAIRS")
        except (json.JSONDecodeError, TypeError) as e:
            print_bordered(f"LLM extraction failed: {e}", "EXTRACTION ERROR")

    if not is_data_complete(session):
        missing = get_next_questions(session)
        return JSONResponse(
            status_code=400,
            content={"error": "Incomplete data.", "missing_fields": missing}
        )
    
    # --- Incremental modification support ---
    # Pass previous content_blocks so build_service_letter_doc can use edit mode
    if session.get("_last_content_blocks"):
        session["data"]["_last_content_blocks"] = session["_last_content_blocks"]
    
    # Find the latest modification request (last Q&A pair with question=None)
    modification_request = ""
    for qa in reversed(qa_pairs):
        if qa["question"] == "User modification request":
            modification_request = qa["answer"]
            break
    if modification_request and session.get("_last_content_blocks"):
        session["data"]["_modification_request"] = modification_request
    
    try:
        file_path, final_blocks = build_service_letter_doc(session["data"])
        session["generated_file"] = file_path
        # Store generated content_blocks for future incremental editing
        if final_blocks:
            session["_last_content_blocks"] = final_blocks
        # Clean up temporary keys from data
        session["data"].pop("_last_content_blocks", None)
        session["data"].pop("_modification_request", None)
        filename = os.path.basename(file_path)

        # Log the request
        if background_tasks:
            prompt_text = (
                f"**Service Letter Generation**\n\n"
                f"**Questions & Answers:**\n---\n"
                f"{_format_qa_pairs(qa_pairs)}"
            )
            answer_text = (
                f"**Service Letter Generated**\n\n"
                f"**Extracted Fields:**\n"
                f"{_format_extracted_fields(session['data'])}\n\n"
                f"**Generated Content ({len(final_blocks) if final_blocks else 0} blocks):**\n"
                f"{_format_content_blocks(final_blocks) if final_blocks else 'No content blocks.'}"
            )
            background_tasks.add_task(
                _log_request,
                str(user_id),
                "service_letter",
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
        print_bordered(f"ERROR during letter generation: {e}\n{tb_str}", "GENERATION FAILED")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to generate letter: {str(e)}"}
        )


@router.get("/download/{session_id}")
async def download_letter(session_id: str):
    session = get_session(session_id)
    file_path = session.get("generated_file")
    if not file_path or not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found.")
    
    return FileResponse(
        path=file_path,
        filename=os.path.basename(file_path),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )


@router.get("/download-pdf/{session_id}")
async def download_letter_as_pdf(session_id: str):
    """Convert the generated DOCX to PDF using LibreOffice and return it."""
    import subprocess
    
    session = get_session(session_id)
    docx_path = session.get("generated_file")
    
    if not docx_path or not os.path.exists(docx_path):
        raise HTTPException(status_code=404, detail="DOCX file not found. Please generate the letter first.")
    
    # Determine PDF output path
    pdf_path = docx_path.replace(".docx", ".pdf")
    
    # Check if PDF already exists (cached)
    if not os.path.exists(pdf_path):
        try:
            # Convert using LibreOffice headless
            result = subprocess.run(
                [
                    "soffice",
                    "--headless",
                    "--convert-to", "pdf",
                    "--outdir", os.path.dirname(docx_path),
                    docx_path
                ],
                capture_output=True,
                text=True,
                timeout=60  # 60 second timeout
            )
            
            if result.returncode != 0:
                print_bordered(f"LibreOffice conversion failed: {result.stderr}", "PDF CONVERSION ERROR")
                raise HTTPException(
                    status_code=500, 
                    detail=f"PDF conversion failed: {result.stderr or 'Unknown error'}"
                )
            
            # Verify PDF was created
            if not os.path.exists(pdf_path):
                raise HTTPException(
                    status_code=500, 
                    detail="PDF conversion completed but file not found."
                )
                
            print_bordered(f"Successfully converted to PDF: {pdf_path}", "PDF CONVERSION SUCCESS")
            
        except subprocess.TimeoutExpired:
            raise HTTPException(status_code=500, detail="PDF conversion timed out.")
        except FileNotFoundError:
            raise HTTPException(
                status_code=500, 
                detail="LibreOffice not found. Please ensure 'soffice' is installed and in PATH."
            )
        except Exception as e:
            print_bordered(f"PDF conversion error: {str(e)}", "PDF CONVERSION ERROR")
            raise HTTPException(status_code=500, detail=f"PDF conversion failed: {str(e)}")
    
    # Store PDF path in session for future downloads
    session["generated_pdf_file"] = pdf_path
    
    return FileResponse(
        path=pdf_path,
        filename=os.path.basename(pdf_path),
        media_type="application/pdf"
    )


@router.get("/session/{session_id}")
async def get_session_data(session_id: str):
    if session_id not in sessions:
        raise HTTPException(status_code=404, detail="Session not found")
    session = get_session(session_id)
    return JSONResponse(
        content={
            "session_id": session_id,
            "data_collected": session["data"],
            "is_complete": is_data_complete(session),
            "conversation_history": session["conversation_history"],
        }
    )


@router.delete("/session/{session_id}")
async def delete_session(session_id: str):
    if session_id in sessions:
        del sessions[session_id]
        return JSONResponse(content={"message": "Session deleted"})
    raise HTTPException(status_code=404, detail="Session not found")


@router.post("/sender-info")
async def create_sender_info(
    name: str = Form(...),
    rank: str = Form(...),
    appointment: str = Form(...),
    phone_number: str = Form(...),
    address: str = Form(...),
    user_id: int = Depends(get_current_user_id)
):
    """Create or update sender information from form data."""
    try:
        sender_service = get_sender_service()
        
        # Split address into lines (split by newline or comma)
        address_lines = [line.strip() for line in address.replace('\n', ',').split(',') if line.strip()]
        if len(address_lines) == 0:
            address_lines = [address]
        elif len(address_lines) == 1:
            # If single line, try to split intelligently
            address_lines = _split_address_intelligently(address_lines[0])
        
        # Create sender info object with user_id
        sender_info = SenderInfo(
            user_id=str(user_id),
            name=name,
            rank=rank,
            appointment=appointment,
            phone_number=phone_number,
            fax_number="",  # Deprecated
            email="",       # Deprecated
            address=address_lines
        )
        
        sender_id = await sender_service.create_sender(sender_info)
        
        # Convert to dict with JSON-compatible serialization (handles datetime automatically)
        sender_info_dict = sender_info.model_dump(mode='json')
        
        return JSONResponse(
            content={
                "message": "Sender information saved successfully",
                "sender_id": sender_id,
                "user_id": str(user_id),
                "sender_info": sender_info_dict
            }
        )
    except Exception as e:
        tb_str = traceback.format_exc()
        print_bordered(f"ERROR saving sender info: {e}\n{tb_str}", "SAVE SENDER INFO FAILED")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to save sender information: {str(e)}"}
        )


@router.get("/sender-info/latest")
async def get_latest_sender_info(user_id: int = Depends(get_current_user_id)):
    """Get the most recently created sender information for the current user."""
    try:
        sender_service = get_sender_service()
        sender_info = await sender_service.get_sender_by_user_id(str(user_id))
        
        if not sender_info:
            return JSONResponse(
                status_code=404,
                content={"error": f"No sender information found for user {user_id}"}
            )
        
        return JSONResponse(content=sender_info)
    except Exception as e:
        tb_str = traceback.format_exc()
        print_bordered(f"ERROR fetching sender info: {e}\n{tb_str}", "FETCH SENDER INFO FAILED")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to fetch sender information: {str(e)}"}
        )


@router.get("/sender-info/list")
async def list_user_sender_info(
    user_id: int = Depends(get_current_user_id),
    limit: int = 100
):
    """List all sender information records for the current user."""
    try:
        sender_service = get_sender_service()
        sender_list = await sender_service.list_user_senders(str(user_id), limit)
        
        return JSONResponse(content={
            "user_id": str(user_id),
            "count": len(sender_list),
            "senders": sender_list
        })
    except Exception as e:
        tb_str = traceback.format_exc()
        print_bordered(f"ERROR listing sender info: {e}\n{tb_str}", "LIST SENDER INFO FAILED")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to list sender information: {str(e)}"}
        )



# ==========================================
# REPLY LETTER ENDPOINTS
# ==========================================

# In-memory reply-letter sessions (separate from regular sessions)
reply_sessions = {}


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract text from a PDF file using PyPDF2."""
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(io.BytesIO(file_bytes))
        text_parts = []
        for page in reader.pages:
            page_text = page.extract_text()
            if page_text:
                text_parts.append(page_text)
        return "\n".join(text_parts)
    except Exception as e:
        print_bordered(f"Error extracting PDF text: {e}", "PDF EXTRACTION ERROR")
        return ""


def _extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract text from a DOCX file using python-docx."""
    try:
        doc = Document(io.BytesIO(file_bytes))
        text_parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                text_parts.append(para.text)
        return "\n".join(text_parts)
    except Exception as e:
        print_bordered(f"Error extracting DOCX text: {e}", "DOCX EXTRACTION ERROR")
        return ""


# ---------------------------------------------------------------------------
# Deterministic structural parsers — zero LLM, positional rules only.
# These cover both DOCX ("File reference number X dt Y") and PDF formats
# where the ref line is just "REF/CODE   DATE" with no "File reference" prefix.
# ---------------------------------------------------------------------------

def _extract_service_letter_fields(raw_text: str) -> Dict[str, Any]:
    """
    Extract all fields from a military service letter using a single LLM call.
    No regex or deterministic parsing — the LLM handles OCR noise intelligently.
    """
    prompt = f"""You are parsing a military/government service letter. Extract the following fields in valid JSON.

STANDARD SERVICE LETTER LAYOUT (top to bottom):
  Tele: <phone>
  <SENDER ADDRESS>         ← lines between Tele: and the ref/date line
  <REF/DATE line>          ← "File reference number X dt Y" OR "REF/CODE   DATE" or similar
  <ADDRESSEE lines>        ← between ref/date line and subject heading (who the letter is addressed TO)
  <SUBJECT HEADING>        ← last ALL-CAPS or prominent line before "Dear Sir/Madam" or body "1."
  Dear Sir/Madam (optional — some letters skip the salutation)
  <BODY paragraphs 1., 1.1., 2. …>
    NOTE: body paragraphs may reference OTHER letters ("vide File Ref No. X dt Y").
    These are NOT this letter's own ref or date.
  <Signatory>
  Copy to: …

FIELDS TO RETURN:
1. "sender_address": array of strings — the sender's address lines (between Tele: and ref/date line). Each line is one array element.
2. "file_reference": string — the file reference CODE ONLY (e.g., "B/86020/AIaaS/CIDSS"), NOT including "dt <date>" or any surrounding text.
3. "original_date": string — the date from the ref/date line (e.g., "09 Feb 26").
4. "title": string — the SUBJECT HEADING of the letter. Usually a short descriptive title in ALL CAPS like "DATASETS FOR DEVP INDIGENOUS LLM" or "LEAVE APPLICATION".
5. "addressees": array of arrays — each addressee is an array of strings (their address lines). These are between the ref/date line and the subject heading. Never include sender_address here.
6. "original_content_summary": string — 2-3 sentences IN YOUR OWN WORDS summarising the letter's purpose. Do not copy sentences verbatim.
7. "telephone": string — phone number from Tele: line, or "none".

RULES:
- The document may have OCR artifacts (e.g., | instead of l, 0 instead of O, missing spaces). Parse intelligently despite these.
- For file_reference, extract ONLY the code/number. Strip any "dt <date>" suffix.
- For sender_address, do NOT include the "Tele:" line itself.
- For title, look for the subject heading — it is usually in ALL CAPS or a prominent standalone line before the body starts.
- Return ONLY valid JSON. No other text.

DOCUMENT TEXT:
---
{raw_text}
---

Extracted JSON:"""

    response_str = _maybe_llm_generate(prompt, use_json_format=True)
    data: Dict[str, Any] = {}
    if response_str:
        try:
            data = json.loads(response_str)
        except (json.JSONDecodeError, TypeError) as e:
            print_bordered(f"JSON parse error: {e}\nRaw: {response_str}", "EXTRACTION PARSE ERROR")

    # Clean up file_reference: strip any "dt <date>" suffix the LLM might have left
    if data.get("file_reference"):
        ref = str(data["file_reference"])
        ref = re.sub(r'\s+dt\s+\S.*$', '', ref, flags=re.I).strip()
        data["file_reference"] = ref

    if not data:
        return {}
    print_bordered(json.dumps(data, indent=2), "REPLY LETTER - EXTRACTED FIELDS")
    return data

def _build_per_letter_table_blocks(original_letters: List[Dict[str, Any]], start_number: int = 2) -> List[Dict[str, Any]]:
    """Build one table block per original letter, filled with actual extracted data.
    Tables are numbered sequentially starting from start_number (e.g. "2", "3", ...).
    Each table has columns: Field | Details, with rows for Topic, File Reference, Date, Summary.
    """
    blocks = []
    for i, letter in enumerate(original_letters):
        rows = []
        if letter.get("title"):
            rows.append(["Topic", letter["title"]])
        if letter.get("file_reference"):
            rows.append(["File Reference", letter["file_reference"]])
        if letter.get("date"):
            rows.append(["Date", letter["date"]])
        if letter.get("summary"):
            rows.append(["Summary", letter["summary"]])
        if letter.get("sender_address"):
            addr = letter["sender_address"]
            rows.append(["From", ", ".join(addr) if isinstance(addr, list) else str(addr)])
        blocks.append({
            "type": "table",
            "number": str(start_number + i),
            "headers": ["Field", "Details"],
            "rows": rows,
        })
    return blocks


def _is_per_letter_table_request(text: str) -> bool:
    """Return True if the user is requesting one table per uploaded letter."""
    if not text:
        return False
    t = text.lower()
    # "table per letter", "table for each letter", "one table per letter", "tables for each letter"
    per_letter_patterns = [
        r'\btable[s]?\s+(per|for\s+each)\s+letter\b',
        r'\bone\s+table\s+per\s+letter\b',
        r'\btable[s]?\s+for\s+(each|every)\s+letter\b',
        r'\bper\s+letter\s+table\b',
    ]
    return any(re.search(p, t) for p in per_letter_patterns)


def _get_reply_session(session_id: str) -> Dict[str, Any]:
    """Get or create a reply-letter session."""
    if session_id not in reply_sessions:
        current_date = datetime.now().strftime("%d-%m-%Y")
        reply_sessions[session_id] = {
            "data": {
                "date": current_date,
            },
            "conversation_history": [],
            "required_fields": ["title", "file_reference", "addressee_1"],
            "original_letters": [],  # List of dicts: [{file_reference, title, date, summary, sender_address}]
            "is_reply_letter": True,
        }
    return reply_sessions[session_id]


def _process_and_append_letter(
    session: Dict[str, Any], file_bytes: bytes, filename: str
) -> tuple[Optional[List[str]], Optional[Dict[str, Any]]]:
    """Process one letter (extract, append to session). Returns (summary_lines, None) or (None, error_dict)."""
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in ("pdf", "docx"):
        return (None, {"status": 400, "message": "Only PDF and DOCX files are supported."})
    if ext == "pdf":
        raw_text = _extract_text_from_pdf(file_bytes)
    else:
        raw_text = _extract_text_from_docx(file_bytes)
    if not raw_text.strip():
        return (None, {"status": 400, "message": "Could not extract any text from the uploaded file."})
    extracted = _extract_service_letter_fields(raw_text)
    if not extracted:
        return (None, {"status": 500, "message": "Failed to extract information from the uploaded letter. Please try again."})
    original_letter = {}
    file_ref = extracted.get("file_reference", "none")
    file_ref_str = str(file_ref).strip() if file_ref is not None else ""
    original_letter["file_reference"] = file_ref_str if (file_ref_str and file_ref_str.lower() != "none") else ""
    original_date = extracted.get("original_date", "")
    original_letter["date"] = original_date if (original_date and isinstance(original_date, str) and original_date.lower().strip() != "none") else ""
    title = extracted.get("title", "")
    if title:
        title = title.replace("**", "").replace("*", "").strip()
    original_letter["title"] = title or ""
    original_letter["summary"] = extracted.get("original_content_summary", "")
    sender_addr = extracted.get("sender_address", [])
    if isinstance(sender_addr, list) and len(sender_addr) >= 1:
        if len(sender_addr) == 1:
            sender_addr = _split_address_intelligently(sender_addr[0])
        original_letter["sender_address"] = sender_addr
    else:
        original_letter["sender_address"] = []
    original_letter["filename"] = filename
    session["original_letters"].append(original_letter)
    letter_num = len(session["original_letters"])

    # Persist sender_address as addressee_N for document generation (with dedup)
    if letter_num >= 2 and original_letter.get("sender_address"):
        # Check if this address already exists in any addressee field
        if not _address_already_exists(original_letter["sender_address"], session["data"]):
            key = f"addressee_{letter_num}"
            if not session["data"].get(key):
                session["data"][key] = original_letter["sender_address"]
                print_bordered(f"Set {key} from letter {letter_num}", "ADDRESSEE SET")
        else:
            print_bordered(f"Skipping duplicate address from letter {letter_num}", "ADDRESSEE DEDUP")

    summary_lines = [
        f"**Letter {letter_num}** ({filename}):",
        f"- **Topic:** {original_letter.get('title', 'Not found')}",
    ]
    if original_letter.get("file_reference"):
        summary_lines.append(f"- **File Reference:** {original_letter['file_reference']}")
    if original_letter.get("date"):
        summary_lines.append(f"- **Date:** {original_letter['date']}")
    sender_address_lines = original_letter.get("sender_address") or []
    if sender_address_lines:
        summary_lines.append(f"- **Sender's address (reply to):** {', '.join(str(l) for l in sender_address_lines)}")
    if original_letter.get("summary"):
        summary_lines.append(f"- **Summary:** {original_letter['summary']}")
    return (summary_lines, None)


@router.post("/reply-letter/upload")
async def reply_letter_upload(
    files: List[UploadFile] = File(...),
    user_id: str = Depends(get_current_user_id)
):
    """Upload one or more service letters (PDF/DOCX), extract content, and start a reply session."""
    if not files:
        return JSONResponse(
            status_code=400,
            content={"error": "At least one file is required."}
        )
    # Validate first file and get bytes for all
    file_uploads = []
    for f in files:
        filename = f.filename or ""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in ("pdf", "docx"):
            return JSONResponse(
                status_code=400,
                content={"error": "Only PDF and DOCX files are supported."}
            )
        file_uploads.append((filename, ext, await f.read()))
    first_filename, first_ext, first_bytes = file_uploads[0]

    # Check sender info is complete before allowing reply letter
    sender_service = get_sender_service()
    sender_info = await sender_service.get_sender_by_user_id(str(user_id))
    if not is_sender_info_complete(sender_info):
        return JSONResponse(
            status_code=400,
            content={"error": "Please save your sender information first before creating a reply letter."}
        )

    if first_ext == "pdf":
        raw_text = _extract_text_from_pdf(first_bytes)
    else:
        raw_text = _extract_text_from_docx(first_bytes)

    if not raw_text.strip():
        return JSONResponse(
            status_code=400,
            content={"error": "Could not extract any text from the uploaded file. Please ensure the file contains readable text."}
        )

    print_bordered(raw_text[:2000], "REPLY LETTER - RAW EXTRACTED TEXT")

    extracted = _extract_service_letter_fields(raw_text)

    if not extracted:
        return JSONResponse(
            status_code=500,
            content={"error": "Failed to extract information from the uploaded letter. Please try again."}
        )

    session_id = str(uuid.uuid4())
    session = _get_reply_session(session_id)

    sender_addr = extracted.get("sender_address", [])
    if isinstance(sender_addr, list) and len(sender_addr) >= 1:
        if len(sender_addr) == 1:
            sender_addr = _split_address_intelligently(sender_addr[0])
        session["data"]["addressee_1"] = sender_addr

    title = extracted.get("title", "")
    if title:
        title = title.replace("**", "").replace("*", "").strip()
    # Do NOT set session["data"]["title"] here — the extracted title belongs to
    # the original letter. The chat flow will ask the user for the reply letter's topic.

    original_letter = {}
    file_ref = extracted.get("file_reference", "none")
    file_ref_str = str(file_ref).strip() if file_ref is not None else ""
    original_letter["file_reference"] = file_ref_str if (file_ref_str and file_ref_str.lower() != "none") else ""
    original_date = extracted.get("original_date", "")
    original_letter["date"] = original_date if (original_date and isinstance(original_date, str) and original_date.lower().strip() != "none") else ""
    original_letter["title"] = title or ""
    original_letter["summary"] = extracted.get("original_content_summary", "")
    original_letter["sender_address"] = sender_addr if isinstance(sender_addr, list) else []
    original_letter["filename"] = first_filename

    session["original_letters"].append(original_letter)

    session["data"]["date"] = datetime.now().strftime("%d-%m-%Y")

    all_summary_lines = [
        f"**Letter 1** ({first_filename}):",
        f"- **Topic:** {original_letter.get('title', 'Not found')}",
    ]
    if original_letter.get("file_reference"):
        all_summary_lines.append(f"- **File Reference:** {original_letter['file_reference']}")
    if original_letter.get("date"):
        all_summary_lines.append(f"- **Date:** {original_letter['date']}")
    sender_address_lines = session["data"].get("addressee_1", [])
    if sender_address_lines:
        all_summary_lines.append(f"- **Sender's address (reply to):** {', '.join(str(l) for l in sender_address_lines)}")
    if original_letter.get("summary"):
        all_summary_lines.append(f"- **Summary:** {original_letter['summary']}")

    for idx in range(1, len(file_uploads)):
        filename, _, file_bytes = file_uploads[idx]
        preview = (file_bytes[:2000] if len(file_bytes) > 2000 else file_bytes).decode("utf-8", errors="replace")
        print_bordered(preview, "REPLY LETTER ADDITIONAL - RAW EXTRACTED TEXT")
        summary_lines, err = _process_and_append_letter(session, file_bytes, filename)
        if err:
            return JSONResponse(status_code=err["status"], content={"error": err["message"]})
        all_summary_lines.append("")
        all_summary_lines.extend(summary_lines)

    print_bordered(json.dumps(session["data"], indent=2), "REPLY SESSION DATA")
    print_bordered(json.dumps(session["original_letters"], indent=2), "ORIGINAL LETTERS")

    extraction_summary = "\n".join(all_summary_lines)
    letter_count = len(session["original_letters"])
    if letter_count == 1:
        msg_suffix = "You can upload more letters to reply to, or proceed to provide the reply letter's details."
    else:
        msg_suffix = f"Total letters uploaded: {letter_count}. You can upload more or proceed to provide the reply letter's details."

    return JSONResponse(
        content={
            "session_id": session_id,
            "message": f"I've extracted the following from the uploaded service letter(s):\n\n{extraction_summary}\n\n{msg_suffix}",
            "extracted_data": {
                "title": session["data"].get("title", ""),
                "original_letters": session["original_letters"],
                "addressees": {k: v for k, v in session["data"].items() if k.startswith("addressee_")},
            },
            "next_questions": ["What is the file reference number for this reply letter?"],
            "is_complete": False,
        }
    )


@router.post("/reply-letter/upload-additional")
async def reply_letter_upload_additional(
    files: List[UploadFile] = File(...),
    session_id: str = Form(...),
    user_id: str = Depends(get_current_user_id)
):
    """Upload one or more additional service letters to an existing reply session."""
    if session_id not in reply_sessions:
        return JSONResponse(
            status_code=404,
            content={"error": "Reply letter session not found. Please upload the first letter first."}
        )
    if not files:
        return JSONResponse(
            status_code=400,
            content={"error": "At least one file is required."}
        )

    session = reply_sessions[session_id]
    all_summary_lines = []

    for f in files:
        filename = f.filename or ""
        ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in ("pdf", "docx"):
            return JSONResponse(
                status_code=400,
                content={"error": "Only PDF and DOCX files are supported."}
            )
        file_bytes = await f.read()
        preview = (file_bytes[:2000] if len(file_bytes) > 2000 else file_bytes).decode("utf-8", errors="replace")
        print_bordered(preview, "REPLY LETTER ADDITIONAL - RAW EXTRACTED TEXT")
        summary_lines, err = _process_and_append_letter(session, file_bytes, filename)
        if err:
            return JSONResponse(status_code=err["status"], content={"error": err["message"]})
        all_summary_lines.extend(summary_lines)
        all_summary_lines.append("")

    letter_num = len(session["original_letters"])
    print_bordered(json.dumps(session["original_letters"], indent=2), f"ORIGINAL LETTERS (now {letter_num})")

    extraction_summary = "\n".join(all_summary_lines).strip()
    return JSONResponse(
        content={
            "session_id": session_id,
            "message": f"Added letter(s) to the reply session:\n\n{extraction_summary}\n\nTotal letters uploaded: {letter_num}. You can upload more or proceed.",
            "extracted_data": {
                "original_letters": session["original_letters"],
            },
            "letter_count": letter_num,
            "is_complete": False,
        }
    )


class ReplyLetterChatMessage(BaseModel):
    message: str
    session_id: str
    batch_answers: Optional[Dict[str, str]] = None  # {question: answer} for batch mode


@router.post("/reply-letter/chat")
async def reply_letter_chat(
    chat_message: ReplyLetterChatMessage,
    user_id: str = Depends(get_current_user_id)
):
    """Handle chat for reply letter — collect file reference, title, additional details."""
    session_id = chat_message.session_id
    if session_id not in reply_sessions:
        return JSONResponse(
            status_code=404,
            content={"error": "Reply letter session not found. Please upload a letter first."}
        )

    session = reply_sessions[session_id]
    session["conversation_history"].append({"user": chat_message.message})

    message = chat_message.message.strip()
    skip_phrases = ["no", "none", "skip", "n/a", "na", "nothing", "leave it", "don't want",
                    "do not want", "not needed", "no thanks", "nope"]

    data = session["data"]
    response_message = ""
    next_questions = []

    # Batch mode: process all answers at once with a single LLM call
    if chat_message.batch_answers and isinstance(chat_message.batch_answers, dict):
        print_bordered(f"REPLY BATCH MODE: Processing {len(chat_message.batch_answers)} answers", "REPLY BATCH")
        
        for question, answer in chat_message.batch_answers.items():
            answer = answer.strip()
            session["conversation_history"].append({"user": answer})
            
            # Determine which field this question is for
            if "file reference" in question.lower():
                if answer.lower() in skip_phrases:
                    data["file_reference"] = "none"
                else:
                    data["file_reference"] = answer
            elif "topic" in question.lower() or "subject" in question.lower():
                if answer.lower() not in skip_phrases:
                    data["title"] = answer.replace("**", "").replace("*", "").strip()
            elif "additional" in question.lower():
                if answer.lower() in skip_phrases:
                    data["additional_details"] = "none"
                else:
                    data["additional_details"] = answer
                data["_additional_details_asked"] = True
        
        is_complete = bool(data.get("file_reference")) and bool(data.get("title")) and bool(data.get("_additional_details_asked"))
        if is_complete:
            response_message = "All information collected. You can now generate the reply letter."
        else:
            # Determine what's still missing
            if not data.get("file_reference"):
                next_questions = ["What is the file reference number for this reply letter?"]
            elif not data.get("title"):
                next_questions = ["What is the topic/subject for this reply letter?"]
            elif not data.get("_additional_details_asked"):
                next_questions = ["Please add any additional information or specific details."]
            response_message = f"Processed batch answers. {next_questions[0] if next_questions else ''}"
        
        print_bordered(json.dumps(data, indent=2), "REPLY SESSION DATA AFTER BATCH")
        
        return JSONResponse(
            content={
                "session_id": session_id,
                "message": response_message,
                "data_collected": data,
                "next_questions": next_questions if not is_complete else [],
                "is_complete": is_complete,
            }
        )

    # Single message mode — Direct field assignment (NO LLM calls during Q&A)
    # Priority: file_reference → title (if missing) → additional_details
    asking_file_ref = not data.get("file_reference")
    asking_title = not asking_file_ref and not data.get("title")
    asking_additional = not asking_file_ref and not asking_title and not data.get("_additional_details_asked")

    if asking_file_ref:
        if message.lower() in skip_phrases:
            data["file_reference"] = "none"
            response_message = "File reference skipped."
        else:
            data["file_reference"] = message
            response_message = f"Got it! File reference set to: {data['file_reference']}."

    elif asking_title:
        if message.lower() in skip_phrases:
            response_message = f"Keeping topic as: {data.get('title', 'Not set')}."
        else:
            data["title"] = message.replace("**", "").replace("*", "").strip()
            response_message = f"Got it! Topic set to: {data['title']}."

    elif asking_additional:
        if message.lower() in skip_phrases:
            data["additional_details"] = "none"
            response_message = "Got it! All information collected. You can now generate the reply letter."
        else:
            data["additional_details"] = message
            response_message = "Got it! All information collected. You can now generate the reply letter."
        data["_additional_details_asked"] = True
    else:
        # All fields filled — append to additional_details
        existing = data.get("additional_details", "")
        if existing and existing.lower() != "none":
            data["additional_details"] = f"{existing}; {message}"
        else:
            data["additional_details"] = message
        response_message = f"Got it! I'll incorporate: \"{message}\". You can regenerate the reply letter."

    # Determine next question based on missing fields
    if not data.get("file_reference"):
        next_questions = ["What is the file reference number for this reply letter?"]
    elif not data.get("title"):
        next_questions = ["What is the topic/subject for this reply letter?"]
    elif not data.get("_additional_details_asked"):
        next_questions = ["Please add any additional information or specific details."]

    is_complete = bool(data.get("file_reference")) and bool(data.get("title")) and bool(data.get("_additional_details_asked"))

    if is_complete and not response_message:
        response_message = "All information collected. You can now generate the reply letter."

    # Build a combined response if we have a next question
    if next_questions and not is_complete:
        if response_message:
            response_message = f"{response_message}\n\n{next_questions[0]}"
        else:
            response_message = next_questions[0]

    print_bordered(json.dumps(data, indent=2), "REPLY SESSION DATA AFTER CHAT")

    return JSONResponse(
        content={
            "session_id": session_id,
            "message": response_message,
            "data_collected": data,
            "next_questions": next_questions if not is_complete else [],
            "is_complete": is_complete,
        }
    )


class ReplyLetterGenerateRequest(BaseModel):
    session_id: str


@router.post("/reply-letter/generate")
async def reply_letter_generate(
    request: ReplyLetterGenerateRequest,
    user_id: str = Depends(get_current_user_id),
    background_tasks: BackgroundTasks = None,
):
    """Generate a reply service letter using extracted data + sender info from DB."""
    request_start_time = time.perf_counter()
    session_id = request.session_id
    if session_id not in reply_sessions:
        return JSONResponse(
            status_code=404,
            content={"error": "Reply letter session not found. Please upload a letter first."}
        )

    # Best-effort cleanup of old generated files
    cleanup_old_files(SAVE_FOLDER, days=7)

    session = reply_sessions[session_id]

    # Fetch sender info from DB
    sender_service = get_sender_service()
    sender_info = await sender_service.get_sender_by_user_id(str(user_id))

    if sender_info:
        session["data"]["telephone"] = sender_info.get("phone_number", "")
        session["data"]["sender_address"] = sender_info.get("address", [])
        session["data"]["signatory_name"] = sender_info.get("name", "")
        session["data"]["signatory_rank"] = sender_info.get("rank", "")
        session["data"]["signatory_appointment"] = sender_info.get("appointment", "")
        print_bordered(f"Using sender data from DB for user {user_id}", "REPLY LETTER SENDER DATA")
    else:
        print_bordered(f"No sender information found for user {user_id}", "NO SENDER DATA")

    # Ensure date is set
    if not session["data"].get("date"):
        session["data"]["date"] = datetime.now().strftime("%d-%m-%Y")

    # Build original letters context from ALL uploaded letters
    original_letters = session.get("original_letters", [])
    original_letters_context = []
    original_ref_parts = []  # For fallback content
    for i, letter in enumerate(original_letters, 1):
        ref = letter.get("file_reference", "")
        dt = letter.get("date", "")
        title = letter.get("title", "")
        summary = letter.get("summary", "")
        ctx = f"Letter {i}:"
        if title:
            ctx += f" Topic: {title}."
        if ref:
            ctx += f" File Reference: {ref}."
            ref_part = f"File Ref No. {ref}"
            if dt:
                ref_part += f" dt {dt}"
            original_ref_parts.append(ref_part)
        if dt:
            ctx += f" Date: {dt}."
        if summary:
            ctx += f" Summary: {summary}."
        original_letters_context.append(ctx)

    original_letters_text = "\n".join(original_letters_context) if original_letters_context else "No original letters available."

    # Use the first letter's title as the primary topic if not overridden
    reply_title = session["data"].get("title", "")
    if not reply_title and original_letters:
        reply_title = original_letters[0].get("title", "")

    additional_details = session["data"].get("additional_details", "")
    if isinstance(additional_details, str) and additional_details.lower().strip() == "none":
        additional_details = ""

    # Build addressee list for context
    addressee_list = []
    for key, val in sorted(session["data"].items()):
        if key.startswith("addressee_") and isinstance(val, list):
            addressee_list.append(", ".join(val))

    if _OLLAMA_AVAILABLE and reply_title:
        # Build reference instruction for the prompt
        if len(original_letters) == 1:
            ref_instruction = "Reference the original letter in the opening paragraph."
        else:
            ref_instruction = f"Reference all {len(original_letters)} original letters in the opening paragraph, mentioning each letter's file reference number and date."

        # --- SMART CLASSIFICATION: Structural vs Incremental modification ---
        previous_main = session.get("data", {}).get("main_content", {})
        previous_blocks = previous_main.get("content_blocks", []) if previous_main else []
        modification_request = ""
        conv_history = session.get("conversation_history", [])
        if previous_blocks and conv_history:
            for msg in reversed(conv_history):
                if "user" in msg:
                    modification_request = msg["user"]
                    break
        
        # --- 3-MODE CLASSIFICATION ---
        mod_mode = None
        if previous_blocks and modification_request and session.get("_has_generated"):
            mod_mode = classify_modification(modification_request, previous_blocks)
        
        # --- MODE 1: INCREMENTAL EDIT ---
        if mod_mode == "INCREMENTAL" and previous_blocks:
            print_bordered(f"REPLY INCREMENTAL: '{modification_request}'", "REPLY EDIT MODE")

            # Per-letter table request: build deterministically, no LLM needed
            if _is_per_letter_table_request(modification_request) and original_letters:
                new_table_blocks = _build_per_letter_table_blocks(original_letters, start_number=2)
                # Remove any existing table blocks and inject the new ones
                non_table = [b for b in previous_blocks if b.get("type") != "table"]
                top_level_paras = [b for b in non_table if b.get("type") == "paragraph"]
                if len(top_level_paras) >= 2:
                    closing = non_table.pop()
                    merged = non_table + new_table_blocks
                    last_para_num = len([b for b in merged if b.get("type") == "paragraph"])
                    for i, tb in enumerate(new_table_blocks):
                        tb["number"] = str(last_para_num + i)
                    closing["number"] = str(last_para_num + len(new_table_blocks))
                    merged.append(closing)
                else:
                    merged = non_table + new_table_blocks
                session["data"]["main_content"] = {"content_blocks": merged}
                session["_has_generated"] = True
                print_bordered(f"Reply: injected {len(new_table_blocks)} per-letter table(s) deterministically", "REPLY TABLE INJECT")
            else:
                edit_prompt = f"""You are editing an existing military reply letter. The user wants a SPECIFIC change.

ORIGINAL LETTER(S) CONTEXT (use this to fill any tables with real data):
{original_letters_text}

CURRENT CONTENT BLOCKS (this is the existing letter content — preserve ALL of it except where the user asks for changes):
{json.dumps(previous_blocks, indent=2)}

USER'S MODIFICATION REQUEST:
"{modification_request}"

INSTRUCTIONS:
1. Apply ONLY the requested change. Do NOT rewrite, remove, or modify any other blocks.
2. If the user asks to ADD a new point/block, insert it at the correct position and keep everything else exactly the same.
3. If the user asks to MODIFY a specific point, change only that point's text.
4. If the user asks to DELETE something, remove only that block.
5. Preserve ALL existing tables, paragraphs, and sub_paragraphs that the user did NOT mention.
6. Keep the same numbering scheme. If inserting a new block, adjust numbering of subsequent blocks if needed.
7. Each block must have: "type" ("paragraph", "sub_paragraph", or "table"), "number", and "text" (or "headers"/"rows" for tables).
8. If adding a table, fill it with relevant data from the ORIGINAL LETTER(S) CONTEXT above. Only leave cells empty if no data is available. Do NOT use placeholder text like "[To be filled]".
9. Return the COMPLETE content_blocks array (all blocks, modified and unmodified) as valid JSON.

Return ONLY valid JSON with key: content_blocks (array of block objects)"""

                resp = _maybe_llm_generate(edit_prompt, use_json_format=True)
                try:
                    content_json = json.loads(resp) if resp else {}
                    content_blocks = content_json.get("content_blocks", [])
                    if content_blocks:
                        session["data"]["main_content"] = {"content_blocks": content_blocks}
                        session["_has_generated"] = True
                        print_bordered(f"Reply incremental: {len(content_blocks)} blocks (was {len(previous_blocks)})", "REPLY EDIT RESULT")
                    else:
                        raise ValueError("Incremental edit returned empty blocks")
                except (json.JSONDecodeError, TypeError, ValueError) as e:
                    print_bordered(f"Reply incremental failed: {e}, falling back to reshape", "REPLY EDIT FALLBACK")
                    mod_mode = "RESHAPE"
        
        # --- MODE 2: RESHAPE ---
        if mod_mode == "RESHAPE" and previous_blocks:
            print_bordered(f"REPLY RESHAPE: '{modification_request}'", "REPLY RESHAPE MODE")
            
            reshape_prompt = f"""You are restructuring an existing military reply letter. The user wants a DIFFERENT STRUCTURE but the same core content.

ORIGINAL LETTER(S) CONTEXT (use this to fill any tables with real data):
{original_letters_text}

CURRENT CONTENT BLOCKS (this is the existing letter content — use this as source material):
{json.dumps(previous_blocks, indent=2)}

USER'S RESTRUCTURING REQUEST:
"{modification_request}"

INSTRUCTIONS:
1. Reorganize and redistribute the EXISTING content into the new structure requested by the user.
2. Expand content naturally from the existing paragraphs to fill new points — do NOT invent completely unrelated content.
3. NEVER use placeholder text like "Text.", "[content here]", or generic filler. Every point must have a real, substantive sentence derived from or related to the existing content.
4. Preserve ALL existing tables unless the user explicitly asked to remove them.
5. If the user asks for more points than current content supports, elaborate on existing themes — add detail, split compound sentences into separate points, add procedural steps, etc.
6. If adding or keeping a table, fill it using data from the ORIGINAL LETTER(S) CONTEXT above. Only leave cells empty if truly no data is available.
7. Maintain military formal tone throughout. Write in third-person impersonal voice.
8. Each block must have: "type" ("paragraph", "sub_paragraph", or "table"), "number", and "text" (or "headers"/"rows" for tables).
9. Return the COMPLETE restructured content_blocks array as valid JSON.

Return ONLY valid JSON with key: content_blocks (array of block objects)"""

            resp = _maybe_llm_generate(reshape_prompt, use_json_format=True)
            try:
                content_json = json.loads(resp) if resp else {}
                content_blocks = content_json.get("content_blocks", [])
                if content_blocks:
                    session["data"]["main_content"] = {"content_blocks": content_blocks}
                    session["_has_generated"] = True
                    print_bordered(f"Reply reshape: {len(content_blocks)} blocks (was {len(previous_blocks)})", "REPLY RESHAPE RESULT")
                else:
                    raise ValueError("Reshape returned empty blocks")
            except (json.JSONDecodeError, TypeError, ValueError) as e:
                print_bordered(f"Reply reshape failed: {e}, falling back to full regen", "REPLY RESHAPE FALLBACK")
                previous_blocks = []
        
        # --- MODE 3: FULL_REGEN ---
        if mod_mode == "FULL_REGEN" and modification_request:
            print_bordered(f"REPLY FULL REGEN: '{modification_request}'", "REPLY FULL REGEN MODE")
            additional_details = modification_request
            previous_blocks = []

        # --- FULL GENERATION MODE ---
        if not previous_blocks or not session.get("_has_generated") or not modification_request:

            # Detect table request from additional_details
            table_instruction = ""
            type_options = '"paragraph" or "sub_paragraph"'
            table_block_schema = ""
            pre_built_table_blocks = []  # Deterministically built table blocks (bypass LLM)

            if additional_details:
                table_keywords = ["table", "tabular", "columns", "rows"]
                has_table_request = any(kw in additional_details.lower() for kw in table_keywords)
                if has_table_request:
                    type_options = '"paragraph", "sub_paragraph", or "table"'
                    table_block_schema = """
For table type blocks:
- "type": "table"
- "headers": array of column header strings
- "rows": array of arrays (each inner array is one row)
"""
                    # Check if user wants one table PER LETTER — build them deterministically
                    if _is_per_letter_table_request(additional_details) and original_letters:
                        pre_built_table_blocks = _build_per_letter_table_blocks(original_letters, start_number=2)
                        table_instruction = f"""
TABLE INSTRUCTION: The user requested one table per uploaded letter. {len(pre_built_table_blocks)} table block(s) have been pre-built with the actual letter data and will be appended automatically. Do NOT generate any table blocks yourself — generate only paragraph/sub_paragraph blocks for the body text.
"""
                    else:
                        table_instruction = """
TABLE SUPPORT: The user has requested a table. Include a content block with type "table".
Fill the table using information from the ORIGINAL LETTER(S) DETAILS provided above (topics, file references, dates, summaries, etc.).
Only leave a cell empty if no relevant information is available for it. Do NOT invent data that has no basis in the original letters.
If the user explicitly asks for an empty table or a blank template, then leave the rows empty.
"""

            # Detect structure override from additional_details (P2/P4)
            structure_section = f"""DEFAULT STRUCTURE:
- Block 1 (number "1"): Opening paragraph (2-3 sentences) that references the original letter(s) and their subject(s). {ref_instruction} Use the file reference numbers and dates from the ORIGINAL LETTER(S) DETAILS above.
- Blocks 1.1, 1.2 (sub_paragraphs): Specific response, actions taken, or decisions made.
- Block 2 (number "2"): Closing paragraph (1-2 sentences) with next steps or conclusion.

You may generate MORE blocks if the topic requires it."""

            if additional_details:
                structure_keywords = ["point", "subpoint", "sub-point", "paragraph", "flat", "no sub", "structure", "format"]
                has_structure_override = any(kw in additional_details.lower() for kw in structure_keywords)
                if has_structure_override:
                    structure_section = f"""STRUCTURE (USER OVERRIDE — follow these instructions instead of default):
The user has specified how they want the letter structured: "{additional_details}"
Follow their instructions exactly for the number of points, indentation, and organization.
The opening paragraph (block 1) should still reference the original letter(s). {ref_instruction}"""

            reply_prompt = f"""Generate formal military service letter content that is a REPLY to received service letter(s).

ORIGINAL LETTER(S) DETAILS:
{original_letters_text}

Reply addressed to: {'; '.join(addressee_list)}

You are writing a REPLY to the above letter(s). Generate content as a JSON object with a "content_blocks" array.
Each block is an object with:
- "type": one of {type_options}
- "number": the numbering label (e.g., "1", "1.1", "1.1.1", "2", "2.1", "3")
- "text": the paragraph text (for paragraph/sub_paragraph types)
{table_block_schema}

{structure_section}

{table_instruction}

CRITICAL: Do NOT include any tables unless the user explicitly asked for one.

IMPORTANT RULES:
- This is a REPLY, so reference the original letter(s).
- In the opening paragraph, mention file reference numbers from the ORIGINAL LETTER(S) — NOT the reply letter's own file reference.
- Make it formal and follow military correspondence style.
- Write in formal third-person, impersonal voice. Do not use "I", "we", "our", "us".
- Use constructions like "it is informed that", "it is to state that", "the matter has been examined".
{f'- User instructions: {additional_details}' if additional_details else ''}
- Return ONLY valid JSON with key: content_blocks (array of block objects)"""

            resp = _maybe_llm_generate(reply_prompt, use_json_format=True)
            try:
                content_json = json.loads(resp) if resp else {}
                content_blocks = content_json.get("content_blocks", [])
                # Handle legacy format response
                if not content_blocks:
                    p1 = content_json.get("paragraph_1", "")
                    sp = content_json.get("sub_paragraphs", [])
                    p2 = content_json.get("paragraph_2", "")
                    if p1:
                        content_blocks.append({"type": "paragraph", "number": "1", "text": p1})
                    for idx, sub in enumerate(sp, 1):
                        content_blocks.append({"type": "sub_paragraph", "number": f"1.{idx}", "text": sub})
                    if p2:
                        content_blocks.append({"type": "paragraph", "number": "2", "text": p2})
                # Inject pre-built per-letter table blocks (deterministic, after LLM body)
                if pre_built_table_blocks:
                    # Remove any table blocks the LLM may have mistakenly generated
                    content_blocks = [b for b in content_blocks if b.get("type") != "table"]
                    # Renumber closing paragraphs to make room, then append tables before them
                    # Strategy: find all non-table top-level blocks, insert tables before the last paragraph
                    top_level = [b for b in content_blocks if b.get("type") == "paragraph"]
                    if len(top_level) >= 2:
                        # Insert tables before the closing paragraph
                        closing = content_blocks.pop()
                        content_blocks.extend(pre_built_table_blocks)
                        # Renumber table blocks and closing paragraph sequentially
                        last_num = len([b for b in content_blocks if b.get("type") == "paragraph"])
                        for i, tb in enumerate(pre_built_table_blocks):
                            tb["number"] = str(last_num + i)
                        closing["number"] = str(last_num + len(pre_built_table_blocks))
                        content_blocks.append(closing)
                    else:
                        content_blocks.extend(pre_built_table_blocks)
                    print_bordered(f"Injected {len(pre_built_table_blocks)} pre-built table block(s)", "TABLE INJECT")
                if content_blocks:
                    session["data"]["main_content"] = {"content_blocks": content_blocks}
                    session["_has_generated"] = True
                else:
                    raise ValueError("No content blocks generated")
                print_bordered(json.dumps(session["data"]["main_content"], indent=2), "REPLY LETTER GENERATED CONTENT")
            except (json.JSONDecodeError, TypeError, ValueError) as e:
                print_bordered(f"Error parsing reply content: {e}", "REPLY CONTENT ERROR")
                # Fallback content — reference all original letters
                if original_ref_parts:
                    ref_text = " and ".join(original_ref_parts)
                    opening = f"With reference to your letter(s) bearing {ref_text}"
                else:
                    opening = "With reference to your letter(s)"
                
                fallback_blocks = [
                    {"type": "paragraph", "number": "1", "text": f"{opening} on the subject of {reply_title}, the matter has been duly examined and the following is submitted for consideration."},
                    {"type": "sub_paragraph", "number": "1.1", "text": "The contents of the referenced letter(s) have been noted and appropriate action is being initiated as per standing procedures"},
                    {"type": "sub_paragraph", "number": "1.2", "text": "All necessary coordination with concerned departments has been undertaken and compliance is being ensured"},
                ]
                
                # Inject pre-built tables if available
                if pre_built_table_blocks:
                    # Append tables before the closing paragraph (number 2)
                    last_num = 1 # Top level paragraph 1
                    for i, tb in enumerate(pre_built_table_blocks):
                        tb["number"] = str(last_num + 1 + i)
                    fallback_blocks.extend(pre_built_table_blocks)
                    closing_num = str(last_num + 1 + len(pre_built_table_blocks))
                else:
                    closing_num = "2"
                
                fallback_blocks.append({"type": "paragraph", "number": closing_num, "text": "You are requested to take note of the above and provide further guidance if deemed necessary."})

                session["data"]["main_content"] = {
                    "content_blocks": fallback_blocks
                }

    # Safety fallback: ensure all letter sender addresses appear as addressees (with dedup)
    for idx, letter in enumerate(original_letters, 1):
        key = f"addressee_{idx}"
        if not session["data"].get(key) and letter.get("sender_address"):
            # Only add if not a duplicate of an existing addressee
            if not _address_already_exists(letter["sender_address"], session["data"]):
                session["data"][key] = letter["sender_address"]

    try:
        file_path, _ = build_service_letter_doc(session["data"])
        session["generated_file"] = file_path
        filename = os.path.basename(file_path)

        print_bordered(f"Reply letter generated: {file_path}", "REPLY LETTER GENERATED")

        # Log the request
        if background_tasks:
            data = session.get("data", {})
            qa_lines = []
            # Reconstruct Q&A from the known reply letter fields
            if data.get("file_reference"):
                qa_lines.append(f"**Q:** What is the file reference number for this reply letter?")
                qa_lines.append(f"**A:**\n{data['file_reference']}\n")
            if data.get("title"):
                qa_lines.append(f"**Q:** What is the topic/subject for this reply letter?")
                qa_lines.append(f"**A:**\n{data['title']}\n")
            if data.get("additional_details") and data["additional_details"].lower() != "none":
                qa_lines.append(f"**Q:** Please add any additional information or specific details.")
                qa_lines.append(f"**A:**\n{data['additional_details']}\n")
            # Also include any post-completion modification messages from conversation_history
            conv_history = session.get("conversation_history", [])
            # Skip the first 3 answers (they correspond to the fields above)
            modification_msgs = [msg["user"] for msg in conv_history[3:] if isinstance(msg, dict) and "user" in msg]
            for mod in modification_msgs:
                qa_lines.append(f"**Q:** User modification request")
                qa_lines.append(f"**A:**\n{mod}\n")
            qa_text = "\n".join(qa_lines) if qa_lines else "No Q&A pairs recorded."

            num_letters = len(original_letters)
            prompt_text = (
                f"**Reply Letter Generation**\n"
                f"**Original Letters:** {num_letters}\n\n"
                f"**Questions & Answers:**\n---\n"
                f"{qa_text}"
            )

            content_blocks = session.get("data", {}).get("main_content", {}).get("content_blocks", [])
            answer_text = (
                f"**Reply Letter Generated**\n\n"
                f"**Extracted Fields:**\n"
                f"{_format_extracted_fields(session['data'])}\n\n"
                f"**Generated Content ({len(content_blocks)} blocks):**\n"
                f"{_format_content_blocks(content_blocks)}"
            )
            background_tasks.add_task(
                _log_request,
                str(user_id),
                "reply_letter",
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
        print_bordered(f"ERROR during reply letter generation: {e}\n{tb_str}", "REPLY GENERATION FAILED")
        return JSONResponse(
            status_code=500,
            content={"error": f"Failed to generate reply letter: {str(e)}"}
        )