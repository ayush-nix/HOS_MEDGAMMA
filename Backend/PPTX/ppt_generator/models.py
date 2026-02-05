"""
Document Intelligence Models

Pydantic models for structured document understanding and intelligence extraction.
Used by the 4-Phase PPT Generation Pipeline (UNDERSTAND → PLAN → RETRIEVE → FILL).

Key Concepts:
- ChunkCapabilities: What each document chunk can do (defines, compares, etc.)
- ChunkInfo: Chunk text + metadata + capabilities
- SectionSummary: Section-level summary with capabilities
- DocumentIndex: Complete document intelligence (sections + chunks + semantic index)
"""

from typing import List, Dict, Set, Optional
from pydantic import BaseModel, Field


# =============================================================================
# Chunk-Level Models
# =============================================================================

class ChunkCapabilities(BaseModel):
    """
    Deterministic capability detection for document chunks.

    Uses regex-based detection (fast, offline) to identify what
    content types are present in each chunk.

    These capabilities enable:
    - Role-aware retrieval filtering (Phase 3)
    - Capability-based slide gating (Phase 2)
    - Intelligent context selection
    """
    introduces_concepts: bool = Field(
        default=False,
        description="Chunk introduces new concepts (short, foundational text)"
    )
    defines_terms: bool = Field(
        default=False,
        description="Chunk contains definitions (means, defined as, refers to)"
    )
    describes_process: bool = Field(
        default=False,
        description="Chunk describes processes/workflows (step, procedure, process)"
    )
    compares_entities: bool = Field(
        default=False,
        description="Chunk compares entities (vs, versus, whereas, compared to)"
    )
    contains_temporal_info: bool = Field(
        default=False,
        description="Chunk contains dates/temporal info (1900-2099, effective from)"
    )
    contains_rules_or_constraints: bool = Field(
        default=False,
        description="Chunk contains rules/constraints (shall, must, required, prohibited)"
    )
    contains_examples: bool = Field(
        default=False,
        description="Chunk contains examples (for example, e.g., illustration)"
    )
    contains_data_or_metrics: bool = Field(
        default=False,
        description="Chunk contains numerical data or metrics (percentages, numbers)"
    )


class ChunkInfo(BaseModel):
    """
    Single document chunk with capabilities and metadata.

    Extends basic text chunk with intelligence for targeted retrieval.
    """
    chunk_id: str = Field(..., description="Unique chunk identifier (page-index format)")
    page: int = Field(..., description="Source page number (1-indexed)")
    section_id: str = Field(..., description="Section this chunk belongs to")
    text: str = Field(..., description="Chunk text content")
    capabilities: ChunkCapabilities = Field(..., description="Detected capabilities")


# =============================================================================
# Section-Level Models
# =============================================================================

class SectionSummary(BaseModel):
    """
    Section-level summary with LLM-generated insights.

    Created by analyzing multiple chunks within a section.
    Used for strategy-based context selection and semantic indexing.
    """
    section_id: str = Field(..., description="Unique section identifier")
    title: str = Field(..., description="Section title (extracted or generated)")
    summary: List[str] = Field(
        default_factory=list,
        description="3-5 bullet point summary of section content"
    )
    capabilities_present: Set[str] = Field(
        default_factory=set,
        description="Set of capability names present in this section"
    )


# =============================================================================
# Document-Level Models
# =============================================================================

class DocumentIndex(BaseModel):
    """
    Complete document intelligence index.

    Output of Phase 1 (UNDERSTAND) - contains all structural and
    semantic intelligence about the document.

    Used by:
    - Phase 2 (PLAN): Capability gating, strategy-aware planning
    - Phase 3 (RETRIEVE): Capability-based filtering, section-aware retrieval
    - Phase 4 (FILL): Context validation, grounding checks
    """
    sections: List[SectionSummary] = Field(
        default_factory=list,
        description="Section-level summaries"
    )
    chunks: List[ChunkInfo] = Field(
        default_factory=list,
        description="Chunk-level intelligence"
    )
    semantic_index: Dict[str, List[str]] = Field(
        default_factory=dict,
        description="Global concept → section_id mapping"
    )
    strategy: str = Field(
        ...,
        description="Context strategy (AI_ONLY|FULL|SECTION|HIERARCHICAL|SEMANTIC)"
    )
    page_count: int = Field(
        ...,
        description="Total page count across all documents"
    )

    class Config:
        """Pydantic configuration"""
        # Allow sets in capabilities_present
        arbitrary_types_allowed = True


# =============================================================================
# Utility Functions
# =============================================================================

def create_empty_document_index(strategy: str = "AI_ONLY") -> DocumentIndex:
    """
    Create empty DocumentIndex for AI-only mode.

    Used when no documents are provided.

    Args:
        strategy: Context strategy (default: AI_ONLY)

    Returns:
        Empty DocumentIndex
    """
    return DocumentIndex(
        sections=[],
        chunks=[],
        semantic_index={},
        strategy=strategy,
        page_count=0
    )


def summarize_capabilities(chunks: List[ChunkInfo]) -> Dict[str, int]:
    """
    Summarize capabilities across all chunks.

    Useful for logging and validation.

    Args:
        chunks: List of ChunkInfo objects

    Returns:
        Dict mapping capability name → count of chunks with that capability
    """
    summary = {
        "introduces_concepts": 0,
        "defines_terms": 0,
        "describes_process": 0,
        "compares_entities": 0,
        "contains_temporal_info": 0,
        "contains_rules_or_constraints": 0,
        "contains_examples": 0,
        "contains_data_or_metrics": 0
    }

    for chunk in chunks:
        caps = chunk.capabilities
        if caps.introduces_concepts:
            summary["introduces_concepts"] += 1
        if caps.defines_terms:
            summary["defines_terms"] += 1
        if caps.describes_process:
            summary["describes_process"] += 1
        if caps.compares_entities:
            summary["compares_entities"] += 1
        if caps.contains_temporal_info:
            summary["contains_temporal_info"] += 1
        if caps.contains_rules_or_constraints:
            summary["contains_rules_or_constraints"] += 1
        if caps.contains_examples:
            summary["contains_examples"] += 1
        if caps.contains_data_or_metrics:
            summary["contains_data_or_metrics"] += 1

    return summary