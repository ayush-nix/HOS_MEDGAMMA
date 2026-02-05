"""API endpoints for document generator service."""
from typing import Optional
from fastapi import APIRouter, Form, UploadFile, File, HTTPException
from fastapi.responses import JSONResponse, Response

from services.soc_service import get_soc_service
from services.document_service import get_document_service
from utils.file_utils import sanitize_filename


router = APIRouter()


@router.post("/soc/session", summary="Generate Statement of Case (SoC) with Session Management")
async def soc_session(
    session_id: str = Form(...),
    user_prompt: str = Form(...),
    doc_file: Optional[UploadFile] = File(None),
    file_type: Optional[str] = Form("pdf")
):
    """
    Session-based endpoint to generate Statement of Case (SoC).
    
    1. Takes session_id to maintain conversation state
    2. First call: extracts info from user prompt and optional document
    3. Returns missing fields/questions if needed
    4. Subsequent calls: accepts user answers to missing fields
    5. Generates final SoC document when all fields are complete
    """
    soc_service = get_soc_service()
    
    # Process conversation
    llm_response = soc_service.process_conversation(session_id, user_prompt, doc_file)
    
    if llm_response.get('status') == 'complete':
        document_service = get_document_service()
        converted_doc, heading = await document_service.generate_soc_document(
            llm_response, 
            file_type=file_type
        )

        if converted_doc is None:
            raise HTTPException(status_code=500, detail="Error during document generation.")
        
        safe_heading = sanitize_filename(heading)
        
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
