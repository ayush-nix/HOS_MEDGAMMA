"""Document generation service for business logic operations."""
from typing import Tuple
from io import BytesIO

from statement_of_case.generate_docx import generate_soc_file


class DocumentService:
    """Service class for document generation business logic."""
    
    async def generate_soc_document(
        self, 
        soc_data: dict, 
        file_type: str = "pdf"
    ) -> Tuple[BytesIO, str]:
        """
        Generate Statement of Case document.
        
        Args:
            soc_data: Dictionary containing SoC data
            file_type: Output format ("pdf" or "docx")
            
        Returns:
            Tuple of (file_stream, heading)
        """
        return await generate_soc_file(soc_data, file_type=file_type)


def get_document_service() -> DocumentService:
    """Get document service instance."""
    return DocumentService()

