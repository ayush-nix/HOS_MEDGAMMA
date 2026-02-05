"""Services for document generator business logic."""
from services.soc_service import SOCService, get_soc_service
from services.document_service import DocumentService, get_document_service

__all__ = [
    "SOCService",
    "get_soc_service",
    "DocumentService",
    "get_document_service",
]

