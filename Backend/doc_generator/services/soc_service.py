"""SOC (Statement of Case) service for business logic operations."""
import os
import uuid
import shutil
import tempfile
from typing import Dict, Optional, Any
from fastapi import UploadFile

from config import Config
from schemas.soc import AgentState, StatementOfCase
from utils.file_utils import extract_content_from_file
from statement_of_case.soc_agent import (
    SOCAgent,
    get_session,
    save_session,
    clear_session,
)


class SOCService:
    """Service class for Statement of Case business logic."""
    
    def __init__(self):
        self.agent = SOCAgent()
    
    def generate_session_id(self) -> str:
        """Generate a new session ID for SoC generation."""
        return str(uuid.uuid4())
    
    def get_session(self, session_id: str) -> Optional[AgentState]:
        """Get session state by ID."""
        return get_session(session_id)
    
    def clear_session(self, session_id: str) -> None:
        """Clear session state."""
        clear_session(session_id)
    
    def process_conversation(
        self, 
        session_id: str, 
        user_prompt: str, 
        doc_file: Optional[UploadFile] = None
    ) -> Dict[str, Any]:
        """
        Process a conversation turn for SoC generation.
        
        Args:
            session_id: Session identifier
            user_prompt: User's input text
            doc_file: Optional uploaded document file
            
        Returns:
            Dictionary with status and response data
        """
        # Process uploaded document if exists
        doc_content = ""
        if doc_file:
            with tempfile.NamedTemporaryFile(
                delete=False, 
                suffix=os.path.splitext(doc_file.filename)[1]
            ) as tmp:
                shutil.copyfileobj(doc_file.file, tmp)
                temp_file_path = tmp.name
            
            doc_content = extract_content_from_file(temp_file_path)
            os.remove(temp_file_path)
        
        # Process conversation through agent
        return self.agent.process(session_id, user_prompt, doc_content)


def get_soc_service() -> SOCService:
    """Get SOC service instance."""
    return SOCService()

