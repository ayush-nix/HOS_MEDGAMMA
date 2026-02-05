"""Utility functions for SOC Simple service."""
from .llm_utils import maybe_llm_generate
from .docx_generator import build_soc_doc

__all__ = ["maybe_llm_generate", "build_soc_doc"]
