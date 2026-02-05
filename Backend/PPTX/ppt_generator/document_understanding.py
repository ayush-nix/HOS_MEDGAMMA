"""
Document Understanding Module (4-Phase Pipeline - Phase 1)

Analyzes uploaded documents to extract structural elements:
- Themes (main topics/sections)
- Definitions (key terms)
- Timelines (important dates/events)
- Comparisons (comparable concepts/entities)

This module runs automatically on document upload (cache miss) and
stores results in GLOBAL_VS_CACHE for use by the PLAN phase.
"""

import json
from typing import List, Optional, Dict, Any
from pydantic import BaseModel
from langchain_core.documents import Document
from langchain_ollama import ChatOllama

from .config import OLLAMA_BASE_URL
from .slide_planner import parse_llm_json


# =============================================================================
# Pydantic Model for Structured Output
# =============================================================================

class DocumentInsightsModel(BaseModel):
    """
    Structured output model for document analysis.

    Enforces schema for LLM response to ensure reliable parsing.
    """
    themes: List[str] = []
    definitions: List[str] = []
    timelines: List[str] = []
    comparisons: List[str] = []


# =============================================================================
# Document Analyzer
# =============================================================================

class DocumentAnalyzer:
    """
    Analyzes document content to extract structural insights.

    Uses local LLM (gpt-oss:20b via Ollama) with JSON schema enforcement
    to extract themes, definitions, timelines, and comparisons from document.
    """

    def __init__(self):
        """Initialize analyzer with LLM client."""
        # Use gpt-oss:20b for better analysis (vs llama3.1:8b)
        self.llm = ChatOllama(
            model="gpt-oss:20b",  # Stronger model for analysis
            base_url=OLLAMA_BASE_URL,
            temperature=0,  # Deterministic output
            format="json",  # Enforce JSON output
        )

    def analyze(self, splits: List[Document], topic: str = "") -> Dict[str, List[str]]:
        """
        Analyze document splits to extract structural elements.

        Args:
            splits: List of Document chunks from document processor
            topic: Optional presentation topic for focused analysis

        Returns:
            Dictionary with keys: themes, definitions, timelines, comparisons
            Each value is a list of strings. Returns empty lists on failure.
        """
        print(f"\n[DOC_UNDERSTANDING] Starting document analysis")
        print(f"[DOC_UNDERSTANDING] Processing {len(splits)} document chunks")

        # Aggregate content from splits
        try:
            full_text = self._aggregate_content(splits)

            if not full_text or len(full_text) < 100:
                print(f"[DOC_UNDERSTANDING] Insufficient content ({len(full_text)} chars), skipping")
                return self._empty_insights()

            print(f"[DOC_UNDERSTANDING] Aggregated {len(full_text)} chars of content")

            # Truncate to reasonable size (prevent token overflow)
            # gpt-oss:20b has ~4k context, use 3000 chars (~750 tokens) for safety
            max_chars = 3000
            analysis_text = full_text[:max_chars]
            if len(full_text) > max_chars:
                analysis_text += "..."
                print(f"[DOC_UNDERSTANDING] Truncated to {max_chars} chars for analysis")

        except Exception as e:
            print(f"[DOC_UNDERSTANDING] Content aggregation failed: {e}")
            return self._empty_insights()

        # Create analysis prompt
        prompt = self._create_analysis_prompt(analysis_text, topic)

        # Call LLM with error handling
        try:
            print(f"[DOC_UNDERSTANDING] Invoking LLM for analysis...")
            response = self.llm.invoke(prompt)

            # Parse JSON response with robust parser (FIX #2: Apply parse_llm_json)
            content = response.content.strip()
            print(f"[DOC_UNDERSTANDING] LLM response received ({len(content)} chars)")

            # Use robust JSON parser with fallback
            insights_data = parse_llm_json(content)
            if insights_data is None:
                print(f"[DOC_UNDERSTANDING] ✗ Failed to parse LLM response")
                return self._empty_insights()

            # Validate against Pydantic model
            from pydantic import ValidationError
            try:
                insights = DocumentInsightsModel(**insights_data)
            except ValidationError as e:
                print(f"[DOC_UNDERSTANDING] ✗ Validation failed: {e}")
                return self._empty_insights()

            # Convert to dict
            result = insights.dict()

            # Log results
            print(f"[DOC_UNDERSTANDING] ✓ Analysis complete:")
            print(f"  - Themes: {len(result['themes'])}")
            print(f"  - Definitions: {len(result['definitions'])}")
            print(f"  - Timelines: {len(result['timelines'])}")
            print(f"  - Comparisons: {len(result['comparisons'])}")

            # Show first few items for debugging
            if result['themes']:
                print(f"    Themes: {', '.join(result['themes'][:3])}{'...' if len(result['themes']) > 3 else ''}")
            if result['comparisons']:
                print(f"    Comparisons: {', '.join(result['comparisons'][:2])}{'...' if len(result['comparisons']) > 2 else ''}")

            return result

        except Exception as e:
            print(f"[DOC_UNDERSTANDING] ✗ LLM analysis failed: {e}")
            return self._empty_insights()

    def _aggregate_content(self, splits: List[Document]) -> str:
        """
        Aggregate content from document splits.

        Args:
            splits: List of Document chunks

        Returns:
            Combined text content
        """
        # Combine all chunks with separators
        texts = []
        for doc in splits:
            if hasattr(doc, 'page_content') and doc.page_content:
                texts.append(doc.page_content.strip())

        return "\n\n".join(texts)

    def _create_analysis_prompt(self, text: str, topic: str) -> str:
        """
        Create LLM prompt for document analysis.

        Args:
            text: Document content to analyze
            topic: Optional topic for focused analysis

        Returns:
            Formatted prompt string
        """
        topic_context = f" for the topic '{topic}'" if topic else ""

        prompt = f"""You are given the full text of a document{topic_context}. Identify and extract the following from the document content:

1. **Themes**: Top-level themes, major sections, or key topics covered (3-5 items)
2. **Definitions**: Important terms and their meanings (key concepts defined in the document)
3. **Timelines**: Important dates, periods, or chronological events mentioned
4. **Comparisons**: Concepts, entities, or items that are compared or contrasted

IMPORTANT RULES:
- Extract ONLY information explicitly found in the document
- Do NOT invent, assume, or hallucinate any information
- Keep each item concise (maximum 100 characters)
- If a category has no relevant data, return empty array

Output the result strictly as a JSON object with four keys: "themes", "definitions", "timelines", "comparisons".
Each key's value should be an array of strings (short phrases or terms).

Example format:
{{
  "themes": ["Data Privacy Regulations", "GDPR Compliance", "Cross-Border Data Transfer"],
  "definitions": ["GDPR: General Data Protection Regulation", "PII: Personally Identifiable Information"],
  "timelines": ["May 2018: GDPR enforcement began", "2020: California Consumer Privacy Act"],
  "comparisons": ["GDPR vs CCPA requirements", "EU vs US data protection approaches"]
}}

Document Content:
{text}

Return ONLY the JSON object, no additional text or explanations:"""

        return prompt

    def _empty_insights(self) -> Dict[str, List[str]]:
        """Return empty insights dict (fallback for errors)."""
        return {
            "themes": [],
            "definitions": [],
            "timelines": [],
            "comparisons": []
        }


# =============================================================================
# Convenience Function
# =============================================================================

def analyze_document(splits: List[Document], topic: str = "") -> Dict[str, List[str]]:
    """
    Analyze document splits to extract structural insights.

    Convenience function that creates analyzer and runs analysis.

    Args:
        splits: List of Document chunks
        topic: Optional topic for focused analysis

    Returns:
        Dictionary with themes, definitions, timelines, comparisons
    """
    analyzer = DocumentAnalyzer()
    return analyzer.analyze(splits, topic)