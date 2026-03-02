from fastapi import APIRouter, HTTPException, Form, Depends
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import uuid
import os
from datetime import datetime, timedelta
import re
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT, WD_LINE_SPACING
from docx.shared import Pt, Inches
from docx.oxml.ns import qn
from config import Config
import json
import traceback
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
            model=os.environ.get('OLLAMA_MODEL', 'llama3.1:8b'),
            base_url=os.environ.get('OLLAMA_BASE_URL', 'http://172.17.0.1:11434'),
            num_ctx=32000,
            **model_kwargs
        )
        response = llm.invoke(prompt)
        return response.content.strip()
    except Exception as e:
        print_bordered(f"ERROR calling LLM: {e}", "LLM INVOCATION ERROR")
        return ""


def extract_structured_data(message: str, history: List[Dict[str, str]], session_data: Dict[str, Any] = None, current_question: str = None) -> Dict[str, Any]:
    """Extracts structured data from a user message using an LLM, with conversation context."""
    
    # Build complete conversation history with query-response pairs
    conversation_pairs = []
    for i, turn in enumerate(history):
        if i == 0:
            conversation_pairs.append(f"User: {turn['user']}")
        else:
            # Try to identify question-answer pairs
            if i < len(history) - 1:
                conversation_pairs.append(f"User: {turn['user']}")
            else:
                conversation_pairs.append(f"User: {turn['user']}")
    
    history_str = "\n".join(conversation_pairs)

    # Debug: Show what we're looking for
    print_bordered(f"Message: '{message}'", "DEBUG INPUT")
    print_bordered(f"Recent context: '{' '.join([turn['user'] for turn in history[-3:]]).lower()}'", "DEBUG CONTEXT")
    
    # Add current session data to prompt if available
    session_context = ""
    if session_data:
        filled_fields = {k: v for k, v in session_data.items() if v and v != [] and v != ""}
        if filled_fields:
            session_context = f"""
    **Currently Filled Fields:**
    ---
    {json.dumps(filled_fields, indent=2)}
    ---
    """
    
    # Add current question context if available
    question_context = ""
    if current_question:
        question_context = f"""
    ---
    {current_question}
    ---
    """

    # Build the complete data schema for the LLM
    all_fields_schema = """
    **COMPLETE DATA SCHEMA - ALL FIELDS NEEDED:**
    
    NOTE: The following fields are NOT collected via chat:
    - telephone (contact information) - come from MongoDB
    - sender_address (sender's address) - comes from MongoDB
    - signatory_name, signatory_rank, signatory_appointment (signatory details) - come from MongoDB
    - date - automatically populated from system date
    These fields are automatically populated and should NOT be extracted.
    
    REQUIRED FIELDS (must be collected via chat):
    1. "title": (string) Main subject of the letter
       Example: "Procurement of New Radio Sets", "Request for Annual Leave"
    
    2. "security_classification": (string) Security level
       Example: "CONFIDENTIAL", "SECRET", "TOP SECRET", "RESTRICTED"
    
    3. "precedence": (string) Priority level
       Example: "IMMEDIATE", "ROUTINE", "URGENT", "PRIORITY"
    
    4. "file_reference": (string) File reference number
       Example: "A/123/G", "FF202020", "REF-2024-001"
    
    5. "addressee_1": (list of 2 strings) Primary recipient address - split intelligently into 2 lines
        Example: ["Main Headquarters", "Infantry School"]
        Example: ["Alpha Company, 1st Battalion", "Military Base Camp"]
    
    6. "addressee_2", "addressee_3", etc.: (list of 2 strings) Additional recipient addresses - split intelligently into 2 lines
        Example: ["Beta Company", "2nd Battalion"]
        Example: ["Gamma Unit, Special Forces", "Forward Operating Base"]
    
    7. "additional_details": (string OR string "none") Optional additional information or specific details about the topic that should be included in the letter content
        If user provides details: "The procurement is urgent due to upcoming operations. Budget has been approved by finance department."
        If user says "none", "leave it", "I don't want this", "skip", "no", etc.: "none" (as a string)
    """

    prompt = f"""
    You are an expert data extraction assistant for military service letters. Your task is to extract structured data from user conversations.

    {all_fields_schema}
    --------------------------------------------------------
    {session_context}
  
    **CURRENT USER MESSAGE TO PROCESS:**
    ---
    Question:  
    ---
    {question_context}
    ---
    Answer:
    ---
    {message}
    ---

        **EXTRACTION RULES:**
        1. Analyze the ENTIRE schema to understand the context
        2. Only extract fields that contain NEW information from the current message
        3. If a "Current Question Being Answered" is provided, ONLY extract the field that corresponds to that specific question
        4. Do not return empty values or fields that were previously filled
        5. IMPORTANT: If a user indicates they don't want to provide information (e.g., "none", "leave it", "i don't want this", "skip", "no", "not needed", "nothing", "n/a", "na", "i don't want", "don't want"), set the field value to the string "none" (not an array, not empty, just the string "none").
        6. For annexures and enclosures: If user provides actual document names, return as array. If user declines, return the string "none".
        7. For additional_details: If user provides details, return the string. If user declines, return the string "none".
        8. DO NOT extract: telephone, fax, email, sender_address, signatory_name, signatory_rank, signatory_appointment
           These fields come from MongoDB and should NEVER be extracted from user messages.
        9. For addressee addresses (addressee_1, addressee_2, etc.), split into 2 lines intelligently:
           - Split at natural break points (commas, "and", etc.)
           - First line: Organization/Unit name
           - Second line: Location/Address details
           - If single line provided, split at logical word boundaries
        10. Return ONLY a valid JSON object with the extracted fields

    **OUTPUT FORMAT:**
    Return a JSON object with only the fields that contain new information from the current message.
    Example: {{"title": "Procurement Request"}} or {{"addressee_1": ["Main HQ", "Location"]}}
    Example for declined fields: {{"annexures": "none"}} or {{"enclosures": "none"}} or {{"additional_details": "none"}}
    DO NOT include: telephone, sender_address, signatory_name, signatory_rank, signatory_appointment

    Extracted JSON:
    """
    
    # Log the complete prompt being sent to LLM
    print_bordered(prompt, "COMPLETE LLM PROMPT")
    
    response_str = _maybe_llm_generate(prompt, use_json_format=True)
    llm_data = {}

    if response_str:
        print_bordered(response_str, "LLM RAW JSON RESPONSE")
        try:
            llm_data = json.loads(response_str)
            if isinstance(llm_data, dict):
                if 'title' not in llm_data:
                    if 'subject' in llm_data: llm_data['title'] = llm_data['subject']
                    elif 'topic' in llm_data: llm_data['title'] = llm_data['topic']
                print_bordered(json.dumps(llm_data, indent=2), "LLM EXTRACTED DATA")
        except (json.JSONDecodeError, TypeError) as e:
            print_bordered(f"LLM JSON parsing error: {e}\nRaw response was:\n{response_str}", "JSON PARSE ERROR")
    
    # Use only LLM data - no pattern matching conflicts
    final_data = {}
    
    # Map current question to the field it's asking for
    # This ensures we only extract the field that corresponds to the current question
    question_to_field_map = {
        "What is the main topic or subject of the letter?": "title",
        "What is the file reference number?": "file_reference",
        "What is the primary recipient's address?": "addressee_1",
        "Would you like to provide any additional information": "additional_details",
    }
    
    # Determine which field we should extract based on current question
    expected_field = None
    if current_question:
        # Check for additional recipient questions (e.g., "What is the address for recipient 2?")
        if "what is the address for recipient" in current_question.lower():
            # Extract recipient number from question (e.g., "recipient 2" -> 2)
            import re
            match = re.search(r'recipient\s+(\d+)', current_question.lower())
            if match:
                recipient_num = int(match.group(1))
                expected_field = f"addressee_{recipient_num}"
        else:
            # Check standard question patterns
            for question_pattern, field_name in question_to_field_map.items():
                if question_pattern.lower() in current_question.lower():
                    expected_field = field_name
                    break
    
    # Merge LLM data intelligently - don't overwrite with empty values
    # Filter out sender-related fields that should come from DB, not LLM
    # Also filter out date which is auto-populated from system
    sender_fields_to_ignore = ["telephone", "sender_address", "signatory_name", "signatory_rank", "signatory_appointment", "date"]
    
    for key, value in llm_data.items():
        # If we know which field we're expecting, only extract that field
        # This prevents the LLM from extracting unrelated fields
        if expected_field and key != expected_field:
            # Skip this field - it doesn't match the current question
            print_bordered(f"Skipping field '{key}' - current question is about '{expected_field}'", "FIELD FILTERING")
            continue
        # Skip sender fields - these should come from DB
        if key in sender_fields_to_ignore:
            continue
        
        # Normalize "none" values - accept both string "none" and ensure it's stored as "none"
        if value == "none" or (isinstance(value, str) and value.lower().strip() == "none"):
            final_data[key] = "none"
        # Handle arrays that might contain "none" - convert to string "none" if all items are "none"
        elif isinstance(value, list):
            # Check if all items in list are "none" or empty
            all_none = all(
                (isinstance(item, str) and item.lower().strip() in ["none", "n", "o", "e", ""]) or 
                str(item).lower().strip() in ["none", "n", "o", "e", ""]
                for item in value
            )
            if all_none and len(value) > 0:
                # User declined - set as "none"
                final_data[key] = "none"
            elif value:  # Non-empty list with actual content
                # Filter out "none" items from the list
                filtered = [item for item in value if item and str(item).lower().strip() not in ["none", "n", "o", "e", ""]]
                if filtered:
                    final_data[key] = filtered
                else:
                    # All items were "none", set as "none"
                    final_data[key] = "none"
        elif value is not None and value != "":
            final_data[key] = value
        # If LLM returns empty array but we have existing data, keep existing data
        elif key in final_data and (value == [] or value == "" or value is None):
            # Keep existing data, don't overwrite with empty
            pass
        else:
            final_data[key] = value
    
    if final_data:
        print_bordered(json.dumps(final_data, indent=2), "FINAL EXTRACTED DATA")
    else:
        print_bordered("No data extracted from any source", "NO EXTRACTION")
    
    return final_data


def _split_address_intelligently(address_text: str) -> List[str]:
    """Intelligently split address text into 2 lines."""
    if not address_text or not address_text.strip():
        return []
    
    # Clean the address
    address_text = address_text.strip()
    
    # If it's already split by newlines, use those
    if '\n' in address_text:
        lines = [line.strip() for line in address_text.split('\n') if line.strip()]
        return lines[:2]  # Take first 2 lines
    
    # If it contains common separators, split by them
    separators = [', and ', ' and ', ', ', ' - ', ' / ']
    for sep in separators:
        if sep in address_text:
            parts = [part.strip() for part in address_text.split(sep) if part.strip()]
            if len(parts) >= 2:
                return parts[:2]
    
    # If it's a single long line, try to split at natural break points
    words = address_text.split()
    if len(words) > 4:  # If more than 4 words, split in middle
        mid_point = len(words) // 2
        line1 = ' '.join(words[:mid_point])
        line2 = ' '.join(words[mid_point:])
        return [line1, line2]
    
    # If it's short, just return as single line (will be handled by document generation)
    return [address_text]


def get_next_questions(session_data: Dict[str, Any]) -> List[str]:
    """Get the next question to ask - only ONE question at a time."""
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
    
    # Return only the FIRST missing field question
    for field, question in question_priority:
        field_value = data.get(field)
        # Treat "none" as a valid value (user declined, but field is filled)
        if isinstance(field_value, str) and field_value.lower().strip() == "none":
            continue  # Field is filled with "none", move to next
        if not field_value:
            return [question]  # Return only ONE question
    
    # Ask for additional details at the very end - after all required fields are collected
    # This is the LAST question and helps generate better content using LLM
    # Check if all required fields are filled (treat "none" as filled)
    all_required_filled = all(
        data.get(field)  # Field exists (could be "none" string or actual value)
        for field, _ in question_priority
    )
    
    # Only ask for additional details if:
    # 1. All required fields are filled (including "none")
    # 2. Additional details haven't been asked/answered yet
    additional_details_value = data.get("additional_details")
    has_additional_details = additional_details_value and not (isinstance(additional_details_value, str) and additional_details_value.lower().strip() == "none")
    if all_required_filled and not has_additional_details and "_additional_details_asked" not in data:
        return ["Would you like to provide any additional information or specific details about the topic that should be included in the letter? (optional - you can say 'no' or 'skip' if not needed)"]
    
    return []  # All questions answered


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


def build_service_letter_doc(data: Dict[str, Any]) -> str:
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

    file_ref = (data.get("file_reference", "") or "").rstrip(" .")
    date_str = data.get("date", "") or ""
    p = doc.add_paragraph(f"File reference number {file_ref} dt {date_str}")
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

    point_num = 1
    para1 = (main_content.get("paragraph_1") or "").strip()
    subs = main_content.get("sub_paragraphs", [])
    para2 = (main_content.get("paragraph_2") or "").strip()

    if not para1 or not subs or not para2:
        topic = data.get("title") or data.get("subject") or data.get("topic") or ""
        additional_details_raw = data.get("additional_details", "")
        # Only use additional_details if it's not "none"
        additional_details = ""
        if additional_details_raw and isinstance(additional_details_raw, str) and additional_details_raw.lower().strip() != "none":
            additional_details = additional_details_raw.strip()
        
        # DO NOT include sender information from MongoDB in LLM context
        # Sender info (name, rank, appointment, phone, address) comes from DB, not LLM
        context = f"""
        Subject: {topic}
        To: {', '.join(data.get('addressee_1', []))}
        Reference: {data.get('file_reference', '')}
        """
        
        # Add additional details if provided (and not "none")
        if additional_details:
            context += f"\n        Additional Information: {additional_details}"

        if _OLLAMA_AVAILABLE and topic:
            prompt = f"""Generate formal military service letter content for the following topic:
            Topic: {topic}
            Context: {context}
            {f'Additional Details Provided: {additional_details}' if additional_details else ''}

            Generate exactly 3 components in valid JSON format:
            1. paragraph_1: Opening paragraph (2-3 sentences) that references previous communication or establishes the purpose
            2. sub_paragraphs: Array of exactly 2 sub-points providing specific details or requirements
            3. paragraph_2: Closing paragraph (1-2 sentences) with action required or conclusion

            Make it formal, specific to the topic, and follow military correspondence style.
            Write entirely in a formal third-person, impersonal voice. Do not use first-person pronouns like "I", "we", "our", or "us"; prefer constructions such as "it is proposed that", "it is requested that", or "the unit proposes that".
            {"Incorporate the additional details provided above into the content naturally." if additional_details else ""}
            Return ONLY valid JSON with keys: paragraph_1, sub_paragraphs (array of 2 strings), paragraph_2"""

            resp = _maybe_llm_generate(prompt, use_json_format=True)
            try:
                import json as _json
                js = _json.loads(resp) if resp else {}
                para1 = js.get("paragraph_1", "")
                subs = js.get("sub_paragraphs", [])
                para2 = js.get("paragraph_2", "")
            except Exception:
                pass

        if not para1 or not subs or not para2:
            if "procurement" in topic.lower():
                para1 = (
                    f"With reference to the requirement for {topic}, approval is sought for initiating the procurement process as per laid down procedures."
                )
                subs = [
                    "The procurement is essential for operational requirements and falls within the allocated budget",
                    "All technical specifications have been vetted by the concerned department and meet the required standards",
                ]
                para2 = "You are requested to accord approval for the procurement at the earliest to avoid operational delays."
            elif "leave" in topic.lower() or "application" in topic.lower():
                para1 = (
                    f"The undersigned wishes to apply for {topic} as per the provisions of leave rules applicable to service personnel."
                )
                subs = [
                    "The leave is requested for personal reasons and all pending duties will be completed before proceeding",
                    "Necessary arrangements have been made for handling responsibilities during the absence period",
                ]
                para2 = "Your kind approval for the same is solicited."
            elif "transfer" in topic.lower() or "posting" in topic.lower():
                para1 = f"Reference the ongoing posting cycle, this letter pertains to {topic}."
                subs = [
                    "The transfer is being requested keeping in view the organizational requirements and personal circumstances",
                    "All formalities related to the current posting have been completed and clearance obtained",
                ]
                para2 = "An early decision in this matter would be highly appreciated."
            else:
                para1 = (
                    f"This letter is in reference to {topic}. The matter requires your attention and necessary action."
                )
                subs = [
                    "All relevant documentation and supporting materials have been compiled and are attached herewith",
                    "The matter has been reviewed at the appropriate level and meets all regulatory requirements",
                ]
                para2 = (
                    "You are requested to examine the matter and provide necessary direction for further action."
                )

    if para1:
        if para1.lower().startswith("subject:"):
            para1 = para1.split(":", 1)[1].strip()
        p = doc.add_paragraph(f"{point_num}.\t{para1}")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

    for idx, sub in enumerate(subs, 1):
        # Add vertical spacing (one empty line) before each sub-point
        p = doc.add_paragraph("")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

        # Create sub-point with simple indentation
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        
        # Simple indentation: 0.5 inches for level 1 (sub-points)
        p.paragraph_format.left_indent = Inches(0.5)
        
        # Add the sub-point text with a tab
        p.add_run(f"{point_num}.{idx}.\t{sub}")

    if para2:
        p = doc.add_paragraph("")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        point_num += 1
        p = doc.add_paragraph(f"{point_num}.\t{para2}")
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)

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
    return out_path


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
    
    # Skip data extraction if message is empty (frontend just wants next question)
    extracted_data = {}
    if chat_message.message.strip():
        # Get the current question being answered
        current_questions = get_next_questions(session)
        current_question = current_questions[0] if current_questions else None
        
        print_bordered(f"CURRENT QUESTION: '{current_question}'", "QUESTION CONTEXT")
        
        # Normal data extraction
        extracted_data = extract_structured_data(
            chat_message.message, 
            session["conversation_history"], 
            session["data"],
            current_question
        )
        
        print_bordered(json.dumps(extracted_data, indent=2), "EXTRACTED DATA FROM CHAT")
    else:
        print_bordered("EMPTY MESSAGE - SKIPPING EXTRACTION", "CHAT FLOW")
    
    # Determine response message based on what was extracted
    response_message = "I didn't quite catch that. Could you please provide more details?"
    extracted_fields = []
    
    # Handle extracted data
    if extracted_data:
        # Track what fields were updated
        for field, value in extracted_data.items():
            if value and field not in session["data"]:
                extracted_fields.append(field)
            elif value and session["data"].get(field) != value:
                extracted_fields.append(field)
        
        session["data"].update(extracted_data)
        
        if extracted_fields:
            field_names = {
                'title': 'subject/title',
                'telephone': 'telephone number',
                'sender_address': 'sender address',
                'file_reference': 'file reference',
                'date': 'date',
                'addressee_1': 'recipient address',
                'signatory_name': 'signatory name',
                'signatory_rank': 'signatory rank',
                'signatory_appointment': 'signatory appointment',
                'additional_details': 'additional details'
            }
            
            # Only mention the fields that were actually updated in this response
            field_list = [field_names.get(field, field) for field in extracted_fields]
            if len(field_list) == 1:
                response_message = f"Got it! I've recorded the {field_list[0]}."
            else:
                response_message = f"Thanks! I've updated: {', '.join(field_list)}."
        else:
            response_message = "I understand, but I didn't extract any new information from that message."
    else:
        # No data extracted - either empty message or extraction failed
        if not chat_message.message.strip():
            # Empty message - just provide the next question
            response_message = "Hello! I'll help you generate a service letter. Let me ask you some questions."
        else:
            # Provide more specific guidance based on what's missing
            missing = missing_fields(session["data"], session["required_fields"])
            if missing:
                if len(missing) == 1:
                    field_name = missing[0].replace('_', ' ')
                    response_message = f"Could you please provide the {field_name}?"
                else:
                    response_message = f"I still need {len(missing)} more pieces of information. What can you tell me?"

    # Check if additional details question was just answered
    was_asking_additional_details = False
    if current_question and "additional information" in current_question.lower():
        was_asking_additional_details = True
    
    # Mark additional_details as asked if user responded to that question
    if was_asking_additional_details:
        session["data"]["_additional_details_asked"] = True
        # If LLM set it as "none", that's fine - it will be stored as "none" and used in document generation
    
    is_complete = is_data_complete(session)
    # Only mark as complete if all required fields are filled AND additional_details question has been handled
    if is_complete:
        all_required_filled = all(session["data"].get(field) for field, _ in [
            ("title", ""), ("file_reference", ""), ("addressee_1", "")
        ])
        # Check if additional_details is provided (including "none") or was asked
        additional_details_handled = (
            session["data"].get("additional_details") is not None or
            session["data"].get("_additional_details_asked")
        )
        
        if all_required_filled and additional_details_handled:
            response_message = "Perfect! All required information has been collected. You can now click 'Generate Service Letter'."
        elif all_required_filled:
            # Still need to ask additional details
            is_complete = False

    # Log session data and missing questions
    next_questions = get_next_questions(session)
    missing_fields_list = missing_fields(session["data"], session["required_fields"])
    
    print_bordered(json.dumps(session["data"], indent=2), "CURRENT SESSION DATA")
    print_bordered(f"Missing fields: {missing_fields_list}", "MISSING FIELDS")
    print_bordered(f"Next questions: {next_questions}", "NEXT QUESTIONS")
    print_bordered(f"Is complete: {is_complete}", "COMPLETION STATUS")
    print_bordered(f"Response message: '{response_message}'", "RESPONSE MESSAGE")

    return SessionResponse(
        session_id=chat_message.session_id,
        message=response_message,
        data_collected=session["data"],
        next_questions=next_questions,
        is_complete=is_complete,
    )


@router.post("/generate-letter")
async def generate_letter(
    service_data: ServiceLetterData,
    user_id: int = Depends(get_current_user_id)
):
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

    if not is_data_complete(session):
        missing = get_next_questions(session)
        return JSONResponse(
            status_code=400,
            content={"error": "Incomplete data.", "missing_fields": missing}
        )
    
    try:
        file_path = build_service_letter_doc(session["data"])
        session["generated_file"] = file_path
        filename = os.path.basename(file_path)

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



# I need to create a service letter regarding the procurement of new radio sets. The security classification is SECRET and the precedence is IMMEDIATE.
# The sender's address is:
# Signals Regiment
# Corps of Signals
# New Delhi
# The primary recipient is:
# Procurement Directorate
# General Headquarters
# New Delhi
# The file reference is SIG/PROC/2025/01 and the date should be today, 02-10-2025. My contact details are telephone 1234567890. The salutation should be 'Dear Sir'.
# The letter will be signed by Colonel Peter Smith, who is the Commanding Officer.