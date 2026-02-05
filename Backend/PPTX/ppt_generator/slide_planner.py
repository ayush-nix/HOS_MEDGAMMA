"""
Slide Planning Module (4-Phase Pipeline - Phase 2: PLAN)

Generates slide blueprints (title + intent + role + preferred_type) WITHOUT content.
This enables precise per-slide retrieval in Phase 3.

Key Principles:
- Planning-only: NO content generation (bullets, tables, etc.)
- Uses document_insights from Phase 1 (GLOBAL_VS_CACHE)
- Output: Slide blueprints for targeted retrieval
- Fallback: Uses Phase 1 themes if planning fails
"""

import json
from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field
from langchain_ollama import ChatOllama

from .config import OLLAMA_BASE_URL
from .vectorstore_cache import GLOBAL_VS_CACHE


# =============================================================================
# Role Strategy Mapping (Hybrid Approach)
# =============================================================================

# Core retrieval strategies (these drive how we retrieve context)
CORE_STRATEGIES = {
    "overview",
    "explanation",
    "definition",
    "comparison",
    "timeline",
    "conclusion"
}

# Role → Strategy mapping (allows unlimited roles, stable retrieval)
ROLE_TO_STRATEGY_MAP = {
    # Core roles map to themselves
    "overview": "overview",
    "explanation": "explanation",
    "definition": "definition",
    "comparison": "comparison",
    "timeline": "timeline",
    "conclusion": "conclusion",

    # Extended semantic roles (common in technical/business docs)
    "methodology": "explanation",
    "implementation": "explanation",
    "architecture": "overview",
    "results": "explanation",
    "analysis": "comparison",
    "case-study": "explanation",
    "example": "explanation",
    "recommendation": "conclusion",
    "next-steps": "conclusion",
    "summary": "conclusion",
}


def get_retrieval_strategy(role: Optional[str]) -> str:
    """
    Get retrieval strategy for a role (allows unlimited roles).

    Args:
        role: Slide role (can be any string or None)

    Returns:
        Core retrieval strategy (defaults to 'explanation')
    """
    if role is None or not isinstance(role, str):
        return "explanation"

    strategy = ROLE_TO_STRATEGY_MAP.get(role, "explanation")

    # Log custom roles for observability
    if role not in ROLE_TO_STRATEGY_MAP:
        print(f"[ROLE_STRATEGY] Custom role detected: '{role}', using '{strategy}' strategy")

    return strategy


# =============================================================================
# Robust JSON Parsing Utility (Phase 1 Fix #2)
# =============================================================================

def parse_llm_json(raw: str, required_keys: List[str] = None) -> Optional[Dict]:
    """
    Robust LLM JSON parsing with 4-stage pipeline + soft validation.

    Stage 1: Strip markdown code blocks
    Stage 2: Direct json.loads()
    Stage 3: json_repair fallback
    Stage 4: Schema validation
    Stage 5: Soft validation (log warnings, don't modify roles)

    **HYBRID APPROACH**: Roles are semantic tags, not control structures.
    - Accept ANY role from LLM (unlimited expressiveness)
    - Map to retrieval strategies separately (stable behavior)
    - Log custom roles for monitoring (observability)

    Args:
        raw: Raw LLM response
        required_keys: Keys that must exist in parsed JSON

    Returns:
        Parsed dict or None on failure
    """
    from json_repair import repair_json

    # Allowed types (strict - only 2 formats supported by renderer)
    ALLOWED_TYPES = {"bullet-points", "table"}  # "mixed" removed - not supported by frontend

    # Stage 1: Strip markdown
    content = raw.strip()
    if "```json" in content:
        content = content.split("```json")[1].split("```")[0].strip()
    elif "```" in content:
        content = content.split("```")[1].split("```")[0].strip()

    # Stage 2: Direct parse
    try:
        obj = json.loads(content)
    except json.JSONDecodeError:
        # Stage 3: json_repair fallback
        try:
            repaired = repair_json(content)
            obj = json.loads(repaired)
            print(f"[JSON_REPAIR] Successfully repaired malformed JSON")
        except Exception as e:
            print(f"[JSON_PARSE] Failed to parse JSON: {e}")
            return None

    # Stage 4: Schema validation
    if required_keys:
        for key in required_keys:
            if key not in obj:
                print(f"[JSON_PARSE] Missing required key: {key}")
                return None
            if key == 'slides' and not isinstance(obj[key], list):
                print(f"[JSON_PARSE] Key 'slides' must be a list")
                return None

    # Stage 5: Soft validation + strategy augmentation
    if 'slides' in obj:
        for i, slide in enumerate(obj['slides']):
            # Roles: Accept any value (soft validation)
            role = slide.get('role')
            if role:
                # Compute and attach strategy for downstream use
                strategy = get_retrieval_strategy(role)
                slide['strategy'] = strategy
                # NOTE: We do NOT modify slide['role'] - preserve LLM's semantic intent
            else:
                # Missing role - set defaults
                print(f"[JSON_PARSE] Slide {i+1}: Missing 'role', defaulting to 'explanation'")
                slide['role'] = 'explanation'
                slide['strategy'] = 'explanation'

            # Types: Strict validation (only 3 formats supported by renderer)
            if 'preferred_type' in slide and slide['preferred_type'] not in ALLOWED_TYPES:
                print(f"[JSON_PARSE] Slide {i+1}: Invalid type '{slide['preferred_type']}', defaulting to 'bullet-points'")
                slide['preferred_type'] = 'bullet-points'
            elif 'preferred_type' not in slide:
                # Missing type - set default
                print(f"[JSON_PARSE] Slide {i+1}: Missing 'preferred_type', defaulting to 'bullet-points'")
                slide['preferred_type'] = 'bullet-points'

    return obj


# =============================================================================
# Pydantic Models for Structured Output
# =============================================================================

class SlidePlan(BaseModel):
    """
    Single slide blueprint for targeted retrieval.

    Contains NO content - only metadata for Phase 3 (RETRIEVE).
    """
    slide: int = Field(..., description="Slide number (1-indexed)")
    title: str = Field(..., description="Slide title (max 60 chars)")
    intent: str = Field(
        ...,
        description="Concrete, search-oriented description for document retrieval"
    )
    role: str = Field(
        ...,
        description="Slide's semantic role (guides retrieval strategy). Free-form; mapped to core strategies via ROLE_TO_STRATEGY_MAP"
    )
    preferred_type: Literal["bullet-points", "table"] = Field(  # "mixed" removed - not supported by frontend
        ...,
        description="Preferred slide format based on content nature"
    )
    confidence: float = Field(
        default=1.0,
        description="Confidence score (0.0-1.0) for slide feasibility based on document insights"
    )
    strategy: Optional[str] = Field(
        default=None,
        description="Mapped core retrieval strategy for this role (populated during parsing or after plan creation)"
    )

    # Phase 1.5: Traceability fields for debugging and auditability
    source_section_id: Optional[str] = Field(
        default=None,
        description="Section ID this slide was derived from (for traceability)"
    )
    source_chunk_ids: List[str] = Field(
        default_factory=list,
        description="Chunk IDs used for retrieval/generation (populated by generator)"
    )
    retriever_query: Optional[str] = Field(
        default=None,
        description="Query used for retrieval (for debugging and auditing)"
    )


class SlidePlanResult(BaseModel):
    """
    Complete slide plan for presentation.

    List of slide blueprints, each ready for targeted retrieval.
    """
    slides: List[SlidePlan] = Field(..., description="List of slide blueprints")
    decoder_used: bool = Field(default=False, description="Whether global decoder was used")


# =============================================================================
# Slide Planner
# =============================================================================

class SlidePlanner:
    """
    Generates slide blueprints (Phase 2: PLAN) using document insights.

    Planning-only approach:
    - Creates titles, intents, roles, types
    - NO content generation
    - Enables precise per-slide retrieval with role-based strategies

    Uses document_insights from Phase 1 (GLOBAL_VS_CACHE.document_insights)
    """

    def __init__(self, model_name: str = "gpt-oss:20b"):
        """
        Initialize planner with LLM client.

        Args:
            model_name: LLM model for planning (default: gpt-oss:20b for quality)
        """
        # Use gpt-oss:20b for better planning quality (configurable for testing)
        self.llm = ChatOllama(
            model=model_name,
            base_url=OLLAMA_BASE_URL,
            temperature=0,  # Deterministic output
            format="json",  # Enforce JSON output
        )
        self.model_name = model_name
        print(f"[SLIDE_PLANNER] Initialized with model: {model_name}")

    def plan_slides(
        self,
        topic: str,
        num_slides: int,
        user_prompt: Optional[str] = None,
        doc_insights: Optional[Dict[str, Any]] = None,
        doc_index: Optional['DocumentIndex'] = None  # PRIMARY input (Phase B)
    ) -> Optional[SlidePlanResult]:
        """
        Generate slide blueprints (planning-only, no content).

        PHASE B REDESIGN: Document-driven architecture.
        - AI-only mode: Generate from topic (when doc_index is None)
        - Document-driven mode: Generate FROM sections (when doc_index provided)

        Args:
            topic: Presentation topic
            num_slides: Number of slides to plan (ceiling for document-driven mode)
            user_prompt: Optional user requirements
            doc_insights: Document insights from Phase 1 (legacy fallback)
            doc_index: DocumentIndex with sections and capabilities (PRIMARY)

        Returns:
            SlidePlanResult with slide blueprints, or None on failure
        """
        print(f"\n[SLIDE_PLANNER] Planning {num_slides} slides for: {topic}")

        # Detect mode (Phase B: Document-driven vs AI-only)
        if doc_index is None or doc_index.strategy == "AI_ONLY":
            # AI-ONLY MODE: Generate exactly num_slides from topic
            print(f"[SLIDE_PLANNER] Mode: AI-ONLY (no document or AI_ONLY strategy)")
            return self._plan_slides_ai_only(topic, num_slides, user_prompt, doc_insights)

        # DOCUMENT-DRIVEN MODE: Generate slides from sections
        print(f"[SLIDE_PLANNER] Mode: DOCUMENT-DRIVEN (strategy={doc_index.strategy}, sections={len(doc_index.sections)})")
        return self._plan_slides_from_sections(
            topic, num_slides, user_prompt, doc_index, doc_insights
        )

    def _plan_slides_ai_only(
        self,
        topic: str,
        num_slides: int,
        user_prompt: Optional[str],
        doc_insights: Optional[Dict[str, Any]]
    ) -> Optional[SlidePlanResult]:
        """
        AI-only mode: Generate slides from topic when no document provided.

        Uses current LLM-based planning logic (lines 124-202 from original plan_slides).
        Generates EXACTLY num_slides slides.

        Args:
            topic: Presentation topic
            num_slides: Number of slides to generate
            user_prompt: Optional user requirements
            doc_insights: Optional legacy insights

        Returns:
            SlidePlanResult with slide blueprints, or None on failure
        """
        # Get document insights from cache if not provided
        if doc_insights is None:
            doc_insights = GLOBAL_VS_CACHE.document_insights or {}

        # Create planning prompt
        prompt = self._create_planning_prompt(topic, num_slides, user_prompt, doc_insights)

        # Call LLM with error handling
        try:
            print(f"[SLIDE_PLANNER] Invoking LLM for planning...")
            response = self.llm.invoke(prompt)

            # Parse JSON response using robust parser
            content = response.content.strip()
            print(f"[SLIDE_PLANNER] LLM response received ({len(content)} chars)")

            # FIX #3: Use robust parse_llm_json with soft role validation
            plan_data = parse_llm_json(content, required_keys=['slides'])
            if plan_data is None:
                print(f"[SLIDE_PLANNER] ✗ LLM planning response could not be parsed")
                return None

            # Parse and validate against Pydantic model with proper error handling
            from pydantic import ValidationError
            try:
                plan_result = SlidePlanResult(**plan_data)
            except ValidationError as e:
                print(f"[SLIDE_PLANNER] ✗ Validation failed: {e}")
                return None

            # Validate slide count
            if len(plan_result.slides) != num_slides:
                print(f"[SLIDE_PLANNER] ⚠ Expected {num_slides} slides, got {len(plan_result.slides)}")
                # Truncate or pad as needed
                if len(plan_result.slides) > num_slides:
                    plan_result.slides = plan_result.slides[:num_slides]
                else:
                    # Pad with generic slides
                    for i in range(len(plan_result.slides) + 1, num_slides + 1):
                        plan_result.slides.append(
                            SlidePlan(
                                slide=i,
                                title="Additional Topic",
                                intent=f"Additional information about {topic}",
                                role="explanation",
                                preferred_type="bullet-points"
                            )
                        )

            # Check for duplicate titles and fix
            self._fix_duplicate_titles(plan_result)

            # Compute confidence scores for slides based on document insights
            self._compute_confidence_scores(plan_result, doc_insights)

            # Log results
            print(f"[SLIDE_PLANNER] ✓ Planning complete:")
            print(f"  - Total slides: {len(plan_result.slides)}")

            # Count slide types and roles
            bullet_count = sum(1 for s in plan_result.slides if s.preferred_type == "bullet-points")
            table_count = sum(1 for s in plan_result.slides if s.preferred_type == "table")
            print(f"  - Bullet-points: {bullet_count}, Tables: {table_count}")

            # Count roles
            role_counts = {}
            for slide in plan_result.slides:
                role_counts[slide.role] = role_counts.get(slide.role, 0) + 1
            print(f"  - Roles: {', '.join(f'{r}={c}' for r, c in role_counts.items())}")

            # Show first few slide titles
            if plan_result.slides:
                print(f"  - Sample slides:")
                for slide in plan_result.slides[:3]:
                    print(f"    {slide.slide}. {slide.title} [{slide.role}/{slide.preferred_type}]")
                if len(plan_result.slides) > 3:
                    print(f"    ... and {len(plan_result.slides) - 3} more")

            return plan_result

        except json.JSONDecodeError as e:
            print(f"[SLIDE_PLANNER] ✗ JSON parse failed: {e}")
            print(f"[SLIDE_PLANNER]   Response preview: {content[:200]}...")
            return None

        except Exception as e:
            print(f"[SLIDE_PLANNER] ✗ Planning failed: {e}")
            return None

    # =========================================================================
    # PHASE B: DOCUMENT-DRIVEN SLIDE GENERATION
    # =========================================================================

    def _decode_global_structure(
        self,
        doc_index: 'DocumentIndex',
        topic: str,
        num_slides: int
    ) -> Optional[Dict[str, Any]]:
        """
        Phase 1.5: Global decoder for coherent presentation skeleton.

        Generates a coherent slide skeleton BEFORE per-section mapping.
        Enforces global constraints: max timelines, max tables, role diversity.

        Only activates for documents with 3+ sections.

        Args:
            doc_index: DocumentIndex with sections and capabilities
            topic: Presentation topic
            num_slides: Requested slide count

        Returns:
            Dict with:
                - recommended_slide_skeleton: List[Dict] with title, intent, role, preferred_type
                - constraints: Dict with max_timelines, max_tables, used_roles
                - recommended_max_slides: int
            Or None if decoder should not be used
        """
        sections = doc_index.sections

        # Only activate for 3+ sections (smaller docs use direct mapping)
        if len(sections) < 3:
            print(f"[GLOBAL_DECODER] Skipping: only {len(sections)} sections (minimum 3)")
            return None

        print(f"[GLOBAL_DECODER] Generating skeleton for {len(sections)} sections, {num_slides} slides")

        # Build section capabilities summary
        all_capabilities = set()
        for section in sections:
            all_capabilities.update(section.capabilities_present)

        # Count available structured content
        timeline_sections = sum(1 for s in sections if "contains_temporal_info" in s.capabilities_present)
        comparison_sections = sum(1 for s in sections if "compares_entities" in s.capabilities_present)

        # Build prompt for global skeleton generation
        prompt = self._create_global_decoder_prompt(
            topic=topic,
            num_slides=num_slides,
            sections=sections,
            capabilities=all_capabilities,
            timeline_count=timeline_sections,
            comparison_count=comparison_sections
        )

        # Call LLM
        try:
            print(f"[GLOBAL_DECODER] Invoking LLM for skeleton generation...")
            response = self.llm.invoke(prompt)

            # Parse JSON with robust parser
            structure = parse_llm_json(
                response.content,
                required_keys=['recommended_slide_skeleton', 'constraints', 'recommended_max_slides']
            )

            if structure is None:
                print(f"[GLOBAL_DECODER] Failed to parse skeleton, using fallback")
                return None

            # Validate structure
            skeleton = structure.get('recommended_slide_skeleton', [])
            if not skeleton or len(skeleton) == 0:
                print(f"[GLOBAL_DECODER] Empty skeleton, using fallback")
                return None

            print(f"[GLOBAL_DECODER] ✓ Generated skeleton with {len(skeleton)} slides")
            print(f"[GLOBAL_DECODER]   Constraints: {structure.get('constraints', {})}")

            return structure

        except Exception as e:
            print(f"[GLOBAL_DECODER] ✗ Failed: {e}")
            return None

    def _create_global_decoder_prompt(
        self,
        topic: str,
        num_slides: int,
        sections: List,
        capabilities: set,
        timeline_count: int,
        comparison_count: int
    ) -> str:
        """
        Create LLM prompt for global skeleton generation.

        Args:
            topic: Presentation topic
            num_slides: Requested slide count
            sections: List of document sections
            capabilities: Set of all document capabilities
            timeline_count: Number of sections with temporal info
            comparison_count: Number of sections with comparisons

        Returns:
            Formatted prompt string
        """
        # Build section summary (truncate to prevent overflow)
        section_lines = []
        for s in sections[:10]:  # Max 10 sections for context
            caps_str = ', '.join(list(s.capabilities_present)[:3])  # Max 3 capabilities
            title_truncated = s.title[:60] if len(s.title) > 60 else s.title
            line = f"- {title_truncated} ({len(s.summary)} points, caps: {caps_str})"
            section_lines.append(line)

        section_summary = "\n".join(section_lines)

        # Hard truncate section summary (prevent prompt overflow)
        if len(section_summary) > 2000:
            section_summary = section_summary[:2000] + "..."

        prompt = f"""You are a presentation structure planner. Generate a coherent slide skeleton for a presentation.

**Topic:** {topic}
**Requested Slides:** {num_slides}
**Document Sections:** {len(sections)} sections

**Section Overview:**
{section_summary}

**Available Capabilities:**
{', '.join(capabilities)}

**Structured Content Availability:**
- Timeline sections: {timeline_count}
- Comparison sections: {comparison_count}

**Your Task:**
Create a coherent slide skeleton that:
1. Follows logical presentation flow (overview → details → conclusion)
2. Enforces constraints:
   - Maximum 2 timeline slides (only if timeline_count >= 1)
   - Maximum 3 table slides total (timelines + comparisons)
   - Role diversity (avoid many slides with same role)
3. Maps naturally to document sections
4. Respects document capabilities (don't force timelines if none available)

**Output Format (JSON):**
{{
  "recommended_slide_skeleton": [
    {{
      "title": "Introduction",
      "intent": "Overview of topic and key concepts",
      "role": "overview",
      "preferred_type": "bullet-points"
    }},
    {{
      "title": "Key Comparisons",
      "intent": "Compare main entities or approaches",
      "role": "comparison",
      "preferred_type": "table"
    }}
  ],
  "constraints": {{
    "max_timelines": 2,
    "max_tables": 3,
    "used_roles": ["overview", "comparison", "explanation", "conclusion"]
  }},
  "recommended_max_slides": {min(num_slides, len(sections) + 3)}
}}

**Role Guidance:**
Use semantic roles that best describe each slide's purpose.
Common roles include (but are not limited to):
- overview: Introduction, purpose, high-level summary
- explanation: Detailed explanation of concepts or mechanisms
- definition: Key terms, glossary, technical definitions
- comparison: Comparing/contrasting entities, approaches, or options
- timeline: Chronological events, historical development, milestones
- methodology: Research methods, processes, approaches
- implementation: Technical implementation details, deployment
- architecture: System design, structural overview
- results: Findings, outcomes, data analysis
- analysis: Critical analysis, interpretation
- recommendation: Suggestions, proposals, next steps
- conclusion: Summary, key takeaways, implications

You may use other role names if they better describe the slide's semantic purpose.

**Type Options:**
- "bullet-points": For narratives, explanations, overviews
- "table": For comparisons and timelines (only if data available)

**Important Constraints:**
- Timeline slides: Maximum 2, only if timeline_count >= 1
- Table slides: Maximum 3 total (timelines + comparisons)
- If timeline_count == 0, do NOT create timeline slides
- If comparison_count == 0, minimize comparison slides

Return ONLY the JSON object, no additional text."""

        return prompt

    def _check_constraints_violated(self, slides: List[SlidePlan], constraints: Dict) -> bool:
        """
        Check if slides violate decoder constraints.

        Validates that generated slides respect global constraints like
        max timelines and max tables.

        Args:
            slides: Generated slides to validate
            constraints: Constraints from decoder (max_timelines, max_tables)

        Returns:
            True if constraints violated, False otherwise
        """
        max_timelines = constraints.get('max_timelines', 2)
        max_tables = constraints.get('max_tables', 3)

        # Count timeline and table slides
        timeline_count = sum(1 for s in slides if s.role == 'timeline')
        table_count = sum(1 for s in slides if s.preferred_type == 'table')

        # Check violations
        if timeline_count > max_timelines:
            print(f"[CONSTRAINTS] ✗ Timeline violation: {timeline_count} > {max_timelines}")
            return True

        if table_count > max_tables:
            print(f"[CONSTRAINTS] ✗ Table violation: {table_count} > {max_tables}")
            return True

        return False

    def _get_dominant_role_ratio(self, slides: List[SlidePlan]) -> float:
        """
        Get ratio of most common role to detect role monoculture.

        Role monoculture occurs when too many slides have the same role,
        resulting in monotonous presentations.

        Args:
            slides: List of slides to analyze

        Returns:
            Ratio (0.0-1.0) of most frequent role
            Example: 8 out of 10 slides with role "explanation" returns 0.8
        """
        if not slides:
            return 0.0

        # Count role occurrences
        role_counts = {}
        for slide in slides:
            role = slide.role
            role_counts[role] = role_counts.get(role, 0) + 1

        # Find maximum count
        max_count = max(role_counts.values())

        # Return ratio
        return max_count / len(slides)

    def _enforce_role_diversity(self, slides: List[SlidePlan]) -> None:
        """
        Enforce role diversity by converting excess slides to 'explanation'.

        Prevents role monoculture where too many slides have the same role.

        Rules:
        - Max 40% of any single role
        - Preserve first occurrence of each role
        - Convert excess to 'explanation'
        - Reset type to 'bullet-points' if was 'table' for timeline/comparison

        Args:
            slides: Slides to enforce diversity on (modified in-place)
        """
        if not slides:
            return

        # Calculate max allowed per role (40% threshold)
        max_per_role = max(2, int(len(slides) * 0.4))  # Minimum 2, max 40%
        role_counts = {}

        for slide in slides:
            role = slide.role
            role_counts[role] = role_counts.get(role, 0) + 1

            # If this role exceeds threshold, convert to 'explanation'
            if role_counts[role] > max_per_role:
                print(f"[DIVERSITY] Converting slide {slide.slide} from '{role}' to 'explanation' (diversity enforcement)")

                # Reset type if was table for timeline/comparison
                if slide.preferred_type == 'table' and role in ['timeline', 'comparison']:
                    slide.preferred_type = 'bullet-points'

                slide.role = 'explanation'
                # Note: Don't increment role_counts['explanation'] - we already counted this position

        print(f"[DIVERSITY] ✓ Role diversity enforced (max {max_per_role} per role)")

    def _bind_skeleton_to_sections(
        self,
        skeleton: List[Dict],
        doc_index: 'DocumentIndex',
        constraints: Dict[str, Any]
    ) -> List[SlidePlan]:
        """
        Bind global skeleton to document sections using fuzzy matching.

        For each skeleton slide:
        1. Find best-matching section by similarity (title + role-capability)
        2. Populate source_section_id for traceability
        3. Assign confidence based on match quality

        Args:
            skeleton: List of skeleton slides (dicts with title, intent, role, preferred_type)
            doc_index: DocumentIndex with sections
            constraints: Constraints from global decoder

        Returns:
            List of SlidePlan objects with source_section_id populated
        """
        from rapidfuzz import fuzz

        sections = doc_index.sections
        bound_slides = []
        used_section_ids = set()

        print(f"[BINDING] Binding {len(skeleton)} skeleton slides to {len(sections)} sections")

        for i, skel_slide in enumerate(skeleton, 1):
            title = skel_slide.get('title', f'Slide {i}')
            intent = skel_slide.get('intent', '')
            role = skel_slide.get('role', 'explanation')
            preferred_type = skel_slide.get('preferred_type', 'bullet-points')

            # Compute strategy for retrieval
            strategy = get_retrieval_strategy(role)

            # Find best-matching section
            best_section = None
            best_score = 0

            for section in sections:
                # Skip already-used sections (unless no match found)
                if section.section_id in used_section_ids:
                    continue

                # Calculate similarity: 70% title match + 30% role-capability match
                title_similarity = fuzz.partial_ratio(title.lower(), section.title.lower())

                # Role-capability bonus
                role_bonus = 0
                if role == "timeline" and "contains_temporal_info" in section.capabilities_present:
                    role_bonus = 30
                elif role == "comparison" and "compares_entities" in section.capabilities_present:
                    role_bonus = 30
                elif role == "definition" and "defines_terms" in section.capabilities_present:
                    role_bonus = 30
                elif role == "explanation" and len(section.summary) >= 2:
                    role_bonus = 20

                total_score = (0.7 * title_similarity) + (0.3 * role_bonus)

                if total_score > best_score:
                    best_score = total_score
                    best_section = section

            # Create bound slide
            if best_section and best_score > 50:  # Threshold: 50% similarity
                used_section_ids.add(best_section.section_id)

                slide_plan = SlidePlan(
                    slide=i,
                    title=title,
                    intent=intent,
                    role=role,
                    preferred_type=preferred_type,
                    confidence=min(1.0, best_score / 100.0),  # Score-based confidence
                    strategy=strategy,
                    source_section_id=best_section.section_id  # Traceability
                )

                print(f"[BINDING]   Slide {i}: '{title}' → '{best_section.title}' (score: {best_score:.1f})")
            else:
                # No good match - create orphan slide (low confidence)
                slide_plan = SlidePlan(
                    slide=i,
                    title=title,
                    intent=intent,
                    role=role,
                    preferred_type=preferred_type,
                    confidence=0.5,  # Low confidence for orphans
                    strategy=strategy,
                    source_section_id=None  # No source
                )

                print(f"[BINDING]   Slide {i}: '{title}' → ORPHAN (no good match)")

            bound_slides.append(slide_plan)

        print(f"[BINDING] ✓ Bound {len(bound_slides)} slides ({len(used_section_ids)} sections used)")

        # Renumber slides sequentially (prevents gaps from dropped slides)
        for i, slide in enumerate(bound_slides, start=1):
            slide.slide = i

        print(f"[BINDING] Renumbered {len(bound_slides)} slides sequentially")

        return bound_slides

    def _plan_slides_from_sections(
        self,
        topic: str,
        num_slides: int,
        user_prompt: Optional[str],
        doc_index: 'DocumentIndex',
        doc_insights: Optional[Dict[str, Any]]
    ) -> Optional[SlidePlanResult]:
        """
        Document-driven mode: Generate slides FROM document sections.

        Core principle: Slides are grounded in sections, not invented from topic.
        This is the core of Phase B - the architectural shift.

        Args:
            topic: Presentation topic (for context only)
            num_slides: Maximum slides (ceiling, not command)
            user_prompt: User requirements
            doc_index: DocumentIndex with sections and capabilities
            doc_insights: Legacy insights (for fallback)

        Returns:
            SlidePlanResult with grounded slides (may be < num_slides)
        """
        from .models import DocumentIndex

        sections = doc_index.sections
        strategy = doc_index.strategy

        print(f"[SLIDE_PLANNER] Document-driven mode: {len(sections)} sections, strategy={strategy}")

        # Step 1: Compute realistic slide budget
        slide_budget = self._compute_slide_budget(strategy, len(sections), num_slides)
        print(f"[SLIDE_PLANNER] Slide budget: {slide_budget} (requested: {num_slides})")

        # Step 2: Rank sections by expandability (strength)
        ranked_sections = self._rank_sections_by_strength(sections)

        # =====================================================================
        # PHASE 1.5: GLOBAL DECODER (Primary Path)
        # =====================================================================
        # Try global decoder first for coherent skeleton generation (3+ sections)
        decoder_used = False

        print(f"[SLIDE_PLANNER] Attempting global decoder...")

        if len(sections) >= 3:
            structure = self._decode_global_structure(doc_index, topic, num_slides)

            if structure:
                skeleton = structure.get('recommended_slide_skeleton', [])
                constraints = structure.get('constraints', {})

                # Bind skeleton to sections
                bound_slides = self._bind_skeleton_to_sections(skeleton, doc_index, constraints)

                if bound_slides:
                    decoder_used = True

                    # Update confidences (combine structural + content confidence)
                    for slide in bound_slides:
                        structural_confidence = slide.confidence  # From binding
                        self._assign_confidence_and_ai_fill(slide, ranked_sections)
                        content_confidence = slide.confidence  # From content

                        # Combine: preserve grounding penalties
                        slide.confidence = min(structural_confidence, content_confidence)

                    # Create result
                    result = SlidePlanResult(slides=bound_slides, decoder_used=True)

                    print(f"[SLIDE_PLANNER] ✓ Global decoder successful: {len(bound_slides)} slides (decoder_used=True)")

                    # Check if decoder constraints were violated
                    if self._check_constraints_violated(bound_slides, constraints):
                        print(f"[SLIDE_PLANNER] ⚠️ Decoder constraints violated, enforcing diversity...")
                        self._enforce_role_diversity(bound_slides)

                    # Log results (same logging as fallback path)
                    print(f"[SLIDE_PLANNER] ✓ Generated {len(bound_slides)} grounded slides")
                    print(f"  - Total slides: {len(bound_slides)}")

                    # Count slide types and roles
                    bullet_count = sum(1 for s in bound_slides if s.preferred_type == "bullet-points")
                    table_count = sum(1 for s in bound_slides if s.preferred_type == "table")
                    print(f"  - Bullet-points: {bullet_count}, Tables: {table_count}")

                    # Count roles
                    role_counts = {}
                    for slide in bound_slides:
                        role_counts[slide.role] = role_counts.get(slide.role, 0) + 1
                    print(f"  - Roles: {', '.join(f'{r}={c}' for r, c in role_counts.items())}")

                    # Show first few slide titles
                    if bound_slides:
                        print(f"  - Sample slides:")
                        for slide in bound_slides[:3]:
                            print(f"    {slide.slide}. {slide.title} [{slide.role}/{slide.preferred_type}, conf={slide.confidence}]")
                        if len(bound_slides) > 3:
                            print(f"    ... and {len(bound_slides) - 3} more")

                    return result
                else:
                    print(f"[SLIDE_PLANNER] Global decoder binding failed, using fallback")
            else:
                print(f"[SLIDE_PLANNER] Global decoder not used, using direct mapping")
        else:
            print(f"[SLIDE_PLANNER] Skipping global decoder: only {len(sections)} sections")

        # =====================================================================
        # FALLBACK: DIRECT SECTION-TO-SLIDE MAPPING
        # =====================================================================
        print(f"[SLIDE_PLANNER] Using direct section-to-slide mapping (decoder_used=False)...")

        # Step 3: Generate slides from sections (Pass 1: Baseline)
        slides = []

        for section in ranked_sections:
            if len(slides) >= slide_budget:
                break

            slide = self._create_slide_from_section(section, len(slides) + 1, topic)

            if slide:
                slides.append(slide)

        # Step 4: Controlled expansion (Pass 2: ONLY if needed and allowed)
        if len(slides) < slide_budget and len(slides) < len(sections):
            # Expand strong sections into sub-slides
            for section in ranked_sections:
                if len(slides) >= slide_budget:
                    break

                subslides = self._derive_subslides_from_section(
                    section, len(slides) + 1, topic
                )

                for subslide in subslides:
                    if len(slides) >= slide_budget:
                        break
                    slides.append(subslide)

        # Step 5: Hard grounding validation
        validated_slides = []
        for slide in slides:
            if self._validate_slide_grounding(slide, ranked_sections):
                validated_slides.append(slide)
            else:
                print(f"[SLIDE_PLANNER] ⚠ Dropping ungrounded slide: {slide.title}")

        # Step 6: Graceful under-generation
        if len(validated_slides) < num_slides:
            print(f"[SLIDE_PLANNER] ⚠ Requested {num_slides} slides, document supports {len(validated_slides)}")
            print(f"[SLIDE_PLANNER] Returning fewer slides to maintain grounding quality")

        # Step 7: Assign confidence scores and AI-fill flags
        for slide in validated_slides:
            self._assign_confidence_and_ai_fill(slide, ranked_sections)

        # Step 8: Enforce role diversity (for non-decoder paths and defensive check)
        if not decoder_used:
            print(f"[SLIDE_PLANNER] Enforcing role diversity (decoder not used)...")
            self._enforce_role_diversity(validated_slides)

        # Check for role monoculture even if decoder was used (defensive)
        dominant_role_ratio = self._get_dominant_role_ratio(validated_slides)
        if dominant_role_ratio > 0.6:
            print(f"[SLIDE_PLANNER] ⚠️ Role monoculture detected ({dominant_role_ratio:.1%}), enforcing diversity...")
            self._enforce_role_diversity(validated_slides)

        # Create result
        result = SlidePlanResult(slides=validated_slides)

        # Log results
        print(f"[SLIDE_PLANNER] ✓ Generated {len(validated_slides)} grounded slides")
        print(f"  - Total slides: {len(validated_slides)}")

        # Count slide types and roles
        bullet_count = sum(1 for s in validated_slides if s.preferred_type == "bullet-points")
        table_count = sum(1 for s in validated_slides if s.preferred_type == "table")
        print(f"  - Bullet-points: {bullet_count}, Tables: {table_count}")

        # Count roles
        role_counts = {}
        for slide in validated_slides:
            role_counts[slide.role] = role_counts.get(slide.role, 0) + 1
        print(f"  - Roles: {', '.join(f'{r}={c}' for r, c in role_counts.items())}")

        # Show first few slide titles
        if validated_slides:
            print(f"  - Sample slides:")
            for slide in validated_slides[:3]:
                print(f"    {slide.slide}. {slide.title} [{slide.role}/{slide.preferred_type}, conf={slide.confidence}]")
            if len(validated_slides) > 3:
                print(f"    ... and {len(validated_slides) - 3} more")

        return result

    @staticmethod
    def _compute_slide_budget(strategy: str, section_count: int, max_slides: int) -> int:
        """
        Compute realistic slide budget based on strategy and section count.

        Prevents fake expansion when document is small.
        """
        if strategy == "FULL":
            # FULL (1-50 pages): ~1 slide per section + 3 context slides
            budget = min(max_slides, section_count + 3)
        elif strategy == "SECTION":
            # SECTION (51-150 pages): Can expand to ~2 slides per section
            budget = min(max_slides, section_count * 2)
        elif strategy in ["HIERARCHICAL", "SEMANTIC"]:
            # Large docs: Can expand to ~3 slides per section
            budget = min(max_slides, section_count * 3)
        else:
            # AI_ONLY: No budget limit
            budget = max_slides

        return budget

    @staticmethod
    def _rank_sections_by_strength(sections: List) -> List:
        """Rank sections by expandability (strength = summary richness + capability diversity)."""
        def section_strength(section):
            summary_score = len(section.summary)
            capability_score = len(section.capabilities_present)
            return summary_score + capability_score

        return sorted(sections, key=section_strength, reverse=True)

    def _create_slide_from_section(
        self,
        section,
        slide_num: int,
        topic: str
    ) -> Optional[SlidePlan]:
        """Create single slide from section (Pass 1: Baseline). Title comes from section, not invented."""
        # Validate section has content
        if not section.summary or len(section.summary) == 0:
            return None

        # Extract title from section
        title = section.title

        # Derive role from capabilities
        role = self._derive_role_from_capabilities(section)

        # Derive type from role
        preferred_type = self._derive_type_from_role(role, section)

        # Create intent for retrieval
        intent = self._create_intent_from_section(section, topic)

        # Compute strategy for retrieval (FIX: Populate at creation time)
        strategy = get_retrieval_strategy(role)

        return SlidePlan(
            slide=slide_num,
            title=title,
            intent=intent,
            role=role,
            preferred_type=preferred_type,
            confidence=1.0,  # Will be updated later
            strategy=strategy,  # FIX: Ensure strategy is populated
            source_section_id=section.section_id  # FIX #3: Add traceability
        )

    @staticmethod
    def _derive_role_from_capabilities(section) -> str:
        """Derive slide role from section capabilities. CRITICAL: Role is based on what document CAN do."""
        caps = section.capabilities_present

        # Priority order (most specific first)
        if "compares_entities" in caps:
            return "comparison"

        if "contains_temporal_info" in caps:
            return "timeline"

        if "defines_terms" in caps:
            return "definition"

        if "describes_process" in caps:
            return "explanation"

        if "introduces_concepts" in caps:
            return "overview"

        # Default
        return "explanation"

    @staticmethod
    def _derive_type_from_role(role: str, section) -> str:
        """Derive slide type from role and section capabilities. CRITICAL: Only use table if section has structured data."""
        caps = section.capabilities_present

        # Table only if role matches AND capability exists
        if role == "timeline" and "contains_temporal_info" in caps:
            # Check if we have enough timeline data
            if len(section.summary) >= 2:  # Need at least 2 rows
                return "table"

        if role == "comparison" and "compares_entities" in caps:
            if len(section.summary) >= 2:
                return "table"

        # Default to bullet-points
        return "bullet-points"

    @staticmethod
    def _create_intent_from_section(section, topic: str) -> str:
        """Create retrieval intent from section."""
        # Use section summary as base for intent
        if section.summary:
            # Combine first 2 summary bullets
            intent_base = ". ".join(section.summary[:2])
            return f"{section.title}: {intent_base}"
        else:
            return f"{section.title} related to {topic}"

    def _derive_subslides_from_section(
        self,
        section,
        start_slide_num: int,
        topic: str
    ) -> List[SlidePlan]:
        """
        Derive sub-slides from section (Pass 2: Controlled expansion).
        RULES: Only split existing summary bullets. NO new facts, NO new entities.
        """
        subslides = []

        # Only expand if section has rich summary (3+ bullets)
        if len(section.summary) < 3:
            return subslides

        # Split into 2 sub-slides max
        mid = len(section.summary) // 2

        # Derive role once for both subslides
        role = self._derive_role_from_capabilities(section)
        strategy = get_retrieval_strategy(role)  # FIX: Compute strategy once

        # First sub-slide
        subslide_1_bullets = section.summary[:mid]
        title_1 = self._derive_title_from_bullets(subslide_1_bullets, section.title)

        subslides.append(
            SlidePlan(
                slide=start_slide_num,
                title=title_1,
                intent=". ".join(subslide_1_bullets),
                role=role,
                preferred_type="bullet-points",
                confidence=0.8,  # Lower confidence for derived slides
                strategy=strategy,  # FIX: Ensure strategy is populated
                source_section_id=section.section_id  # FIX #3: Add traceability
            )
        )

        # Second sub-slide
        if len(section.summary) > mid:
            subslide_2_bullets = section.summary[mid:]
            title_2 = self._derive_title_from_bullets(subslide_2_bullets, section.title)

            subslides.append(
                SlidePlan(
                    slide=start_slide_num + 1,
                    title=title_2,
                    intent=". ".join(subslide_2_bullets),
                    role=role,
                    preferred_type="bullet-points",
                    confidence=0.8,
                    strategy=strategy,  # FIX: Ensure strategy is populated
                    source_section_id=section.section_id  # FIX #3: Add traceability
                )
            )

        return subslides

    @staticmethod
    def _derive_title_from_bullets(bullets: List[str], base_title: str) -> str:
        """Derive sub-slide title from bullets. Extract first meaningful phrase."""
        if not bullets:
            return base_title

        # Extract first phrase (before colon or comma)
        first_bullet = bullets[0]

        # Split by colon
        if ':' in first_bullet:
            title = first_bullet.split(':')[0].strip()
        # Split by comma
        elif ',' in first_bullet:
            title = first_bullet.split(',')[0].strip()
        # Use first 50 chars
        else:
            title = first_bullet[:50].strip()

        # Ensure reasonable length
        if len(title) > 60:
            title = title[:60].strip()

        if len(title) < 10:
            title = base_title

        return title

    @staticmethod
    def _validate_slide_grounding(slide: SlidePlan, sections: List) -> bool:
        """
        Validate that slide is grounded in document sections using semantic similarity.

        FIX #4: 3-priority matching system:
        1. Direct section_id match (if source_section_id is populated)
        2. Fuzzy title matching (75% threshold using rapidfuzz)
        3. Strategy-capability matching (fallback)

        CRITICAL: Drop slides that aren't grounded. No placeholders, no "Not specified", no empty tables.
        """
        from rapidfuzz import fuzz

        # FIX #4: Get strategy (use existing if available, else compute)
        strategy = slide.strategy or get_retrieval_strategy(slide.role)

        # Priority 1: Direct section_id match (when traceability is populated)
        if slide.source_section_id:
            for section in sections:
                if section.section_id == slide.source_section_id:
                    return True

        # Priority 2: Fuzzy title matching (semantic similarity)
        slide_title_lower = slide.title.lower()

        for section in sections:
            section_title_lower = section.title.lower()

            # Use rapidfuzz for semantic similarity (75% threshold)
            similarity = fuzz.partial_ratio(slide_title_lower, section_title_lower)

            if similarity > 75:
                print(f"[GROUNDING] Fuzzy match: '{slide.title}' ~ '{section.title}' ({similarity}%)")
                return True

        # Priority 3: Strategy-capability match (existing logic preserved)
        for section in sections:
            # Definition slides
            if strategy == "definition" and "defines_terms" in section.capabilities_present:
                return True

            # Timeline slides with data
            if strategy == "timeline" and "contains_temporal_info" in section.capabilities_present:
                if len(section.summary) >= 1:
                    return True

            # Comparison slides with data
            if strategy == "comparison" and "compares_entities" in section.capabilities_present:
                if len(section.summary) >= 1:
                    return True

            # Explanation slides with content
            if strategy == "explanation" and len(section.summary) >= 2:
                return True

        # Not grounded in any section
        return False

    def _assign_confidence_and_ai_fill(self, slide: SlidePlan, sections: List) -> None:
        """
        Assign confidence score and AI-fill flag to slide.
        Confidence based on summary richness. AI-fill allowed only for weak but valid sections.
        """
        # Find matching section
        matching_section = None
        for section in sections:
            if slide.title.lower() in section.title.lower():
                matching_section = section
                break

        if not matching_section:
            # Fallback: find by strategy (FIX #4: supports extended roles)
            slide_strategy = slide.strategy or get_retrieval_strategy(slide.role)
            for section in sections:
                section_role = self._derive_role_from_capabilities(section)
                section_strategy = get_retrieval_strategy(section_role)
                if section_strategy == slide_strategy:
                    matching_section = section
                    break

        if matching_section:
            summary_count = len(matching_section.summary)

            if summary_count >= 3:
                # Strong grounding
                slide.confidence = 1.0
            elif summary_count in {1, 2}:
                # Weak but valid - AI fill allowed
                slide.confidence = 0.7
            else:
                # Very weak
                slide.confidence = 0.5
        else:
            # No match found (shouldn't happen after validation)
            slide.confidence = 0.3

    def _create_planning_prompt(
        self,
        topic: str,
        num_slides: int,
        user_prompt: Optional[str],
        doc_insights: Dict[str, Any]
    ) -> str:
        """
        Create LLM prompt for slide planning (planning-only, no content).

        Args:
            topic: Presentation topic
            num_slides: Number of slides to plan
            user_prompt: Optional user requirements
            doc_insights: Document insights from Phase 1

        Returns:
            Formatted prompt string
        """
        # Build document insights summary
        insights_section = ""
        if doc_insights and any(doc_insights.values()):
            themes = doc_insights.get('themes', [])
            definitions = doc_insights.get('definitions', [])
            timelines = doc_insights.get('timelines', [])
            comparisons = doc_insights.get('comparisons', [])

            insights_section = "\n**Document Structure Insights:**\n"
            if themes:
                insights_section += f"- Main themes: {', '.join(themes[:5])}\n"
            if definitions:
                insights_section += f"- Key terms: {', '.join(definitions[:5])}\n"
            if timelines:
                insights_section += f"- Timeline events: {len(timelines)} events found\n"
            if comparisons:
                insights_section += f"- Comparison opportunities: {', '.join(comparisons[:3])}\n"

        # Build user requirements section
        requirements_section = ""
        if user_prompt:
            requirements_section = f"\n**User Requirements:**\n{user_prompt}\n"

        # Create planning-only prompt
        prompt = f"""You are a presentation planner. Your ONLY job is to plan slide structure - do NOT generate any content.

**Topic:** {topic}
**Number of slides:** {num_slides}
{requirements_section}{insights_section}

**Your Task:**
Create EXACTLY {num_slides} slide blueprints. Each blueprint must have:
1. **title**: Concise title (≤ 60 characters, ideally 4–7 words)
2. **intent**: A concrete, search-oriented description of what information should be retrieved from the document for this slide. Write intent as if it will be used directly as a search query.
3. **role**: Slide's semantic role (guides retrieval strategy)
4. **preferred_type**: Either "bullet-points" or "table"

**Slide Role Guidance:**
Use semantic roles that best describe the slide's purpose.
Common roles include (but are not limited to):
- overview: Introduction, purpose, high-level summary
- explanation: Detailed explanation of a concept or mechanism
- definition: Key terms, glossary, technical definitions
- comparison: Comparing/contrasting entities, approaches, or options
- timeline: Chronological events, historical development, milestones
- methodology: Research methods, processes, approaches
- implementation: Technical implementation details, deployment
- architecture: System design, structural overview
- results: Findings, outcomes, data analysis
- analysis: Critical analysis, interpretation
- recommendation: Suggestions, proposals, next steps
- conclusion: Summary, key takeaways, implications

You may use other role names if they better describe the slide's semantic purpose.

**Slide Type Selection Rules:**
- Use "table" when comparing 2-4 entities/concepts (check document comparisons above)
- Use "table" for timeline events, chronological data with multiple attributes
- Use "bullet-points" for explanations, narratives, overviews, definitions
- If document has comparison opportunities, create at least 1 table slide

**Slide Ordering Guidelines:**
Slides should follow a logical progression:
1. Overview / Purpose (role: overview)
2. Structure / Changes / Background (role: explanation)
3. Definitions / Key Terms (role: definition)
4. Comparisons / Timelines (role: comparison/timeline)
5. Implications / Conclusion (role: conclusion)

**Important Constraints:**
- Do NOT generate bullet points, table data, or any content
- Do NOT write explanations or descriptions
- ONLY create the structure plan (title, intent, role, type)
- Keep titles SHORT and clear (≤60 chars)
- Make "intent" specific, actionable, and retrieval-optimized
- Each slide must have a DISTINCT purpose (no duplicates)

**Example Output:**
{{
  "slides": [
    {{
      "slide": 1,
      "title": "Introduction to {topic}",
      "intent": "Overview of {topic}, key concepts, scope, and purpose",
      "role": "overview",
      "preferred_type": "bullet-points"
    }},
    {{
      "slide": 2,
      "title": "Key Features Comparison",
      "intent": "Compare main features, attributes, and differences between approaches",
      "role": "comparison",
      "preferred_type": "table"
    }},
    {{
      "slide": 3,
      "title": "Implementation Timeline",
      "intent": "Historical development, key milestones, and chronological events",
      "role": "timeline",
      "preferred_type": "table"
    }},
    {{
      "slide": 4,
      "title": "Technical Definitions",
      "intent": "Key terms, technical definitions, and important concepts",
      "role": "definition",
      "preferred_type": "bullet-points"
    }}
  ]
}}

Return ONLY the JSON object with {num_slides} slide blueprints. No additional text or explanations:"""

        return prompt

    def _fix_duplicate_titles(self, plan_result: SlidePlanResult) -> None:
        """
        Check for duplicate titles and fix them in-place.

        Args:
            plan_result: SlidePlanResult to check and fix
        """
        seen_titles = set()
        for slide in plan_result.slides:
            title_lower = slide.title.lower()
            if title_lower in seen_titles:
                # Append slide number to make unique
                slide.title = f"{slide.title} (Part {slide.slide})"
                print(f"[SLIDE_PLANNER] ⚠ Duplicate title detected, renamed to: {slide.title}")
            seen_titles.add(title_lower)

    def _compute_confidence_scores(
        self,
        plan_result: SlidePlanResult,
        doc_insights: Dict[str, Any]
    ) -> None:
        """
        Compute confidence scores for slides based on document insights.

        Comparison/timeline slides get lower confidence if document lacks supporting data.
        This prevents forcing table generation when document doesn't support it.

        Args:
            plan_result: SlidePlanResult to update with confidence scores
            doc_insights: Document insights from Phase 1
        """
        comparisons = doc_insights.get('comparisons', [])
        timelines = doc_insights.get('timelines', [])

        for slide in plan_result.slides:
            # Default confidence: 1.0 (high confidence)
            confidence = 1.0

            # FIX #4: Use strategy (use existing if available, else compute)
            strategy = slide.strategy or get_retrieval_strategy(slide.role)

            # Lower confidence for comparison-strategy slides if document lacks comparison data
            if strategy == "comparison":
                # Formula: min(1.0, len(comparisons) / 3)
                # 0 comparisons → 0.0 confidence
                # 1 comparison → 0.33 confidence
                # 3+ comparisons → 1.0 confidence
                confidence = min(1.0, len(comparisons) / 3.0)
                if confidence < 1.0:
                    print(f"[SLIDE_PLANNER] ⚠ Comparison-strategy slide {slide.slide} (role='{slide.role}') has low confidence={confidence:.2f} (only {len(comparisons)} comparisons found)")

            # Lower confidence for timeline-strategy slides if document lacks timeline data
            elif strategy == "timeline":
                # Formula: min(1.0, len(timelines) / 3)
                confidence = min(1.0, len(timelines) / 3.0)
                if confidence < 1.0:
                    print(f"[SLIDE_PLANNER] ⚠ Timeline-strategy slide {slide.slide} (role='{slide.role}') has low confidence={confidence:.2f} (only {len(timelines)} events found)")

            # Assign confidence score
            slide.confidence = round(confidence, 2)

    def create_fallback_plan(
        self,
        topic: str,
        num_slides: int,
        doc_insights: Optional[Dict[str, Any]] = None
    ) -> SlidePlanResult:
        """
        Create fallback slide plan using Phase 1 themes.

        Used when planning fails - generates simple plan from document themes.

        Args:
            topic: Presentation topic
            num_slides: Number of slides to plan
            doc_insights: Document insights from Phase 1 (optional)

        Returns:
            SlidePlanResult with fallback slide blueprints
        """
        print(f"[SLIDE_PLANNER] Creating fallback plan using Phase 1 themes")

        # Get document insights from cache if not provided
        if doc_insights is None:
            doc_insights = GLOBAL_VS_CACHE.document_insights or {}

        themes = doc_insights.get('themes', [])
        comparisons = doc_insights.get('comparisons', [])
        timelines = doc_insights.get('timelines', [])

        slides = []

        # Slide 1: Introduction (always)
        slides.append(
            SlidePlan(
                slide=1,
                title=f"Introduction to {topic}",
                intent=f"Overview of {topic}, key concepts, scope, and purpose",
                role="overview",
                preferred_type="bullet-points",
                strategy=get_retrieval_strategy("overview")  # FIX: Populate strategy
            )
        )

        # Use themes for middle slides
        theme_index = 0
        for i in range(2, num_slides):
            if theme_index < len(themes):
                theme = themes[theme_index]
                # Truncate theme to 60 chars for title
                theme_title = theme[:57] + "..." if len(theme) > 60 else theme
                slides.append(
                    SlidePlan(
                        slide=i,
                        title=theme_title,
                        intent=f"Detailed explanation and analysis of {theme}",
                        role="explanation",
                        preferred_type="bullet-points",
                        strategy=get_retrieval_strategy("explanation")  # FIX: Populate strategy
                    )
                )
                theme_index += 1
            else:
                # Generic slide if no more themes
                slides.append(
                    SlidePlan(
                        slide=i,
                        title=f"{topic} - Part {i-1}",
                        intent=f"Additional information and context about {topic}",
                        role="explanation",
                        preferred_type="bullet-points",
                        strategy=get_retrieval_strategy("explanation")  # FIX: Populate strategy
                    )
                )

        # Last slide: Comparison, Timeline, or Conclusion
        if comparisons and num_slides >= 3:
            # Use first comparison opportunity for table slide
            comparison = comparisons[0]
            comparison_title = comparison[:57] + "..." if len(comparison) > 60 else comparison
            slides.append(
                SlidePlan(
                    slide=num_slides,
                    title=f"Comparison: {comparison_title}" if len(comparison) <= 40 else "Key Comparisons",
                    intent=f"Compare and contrast: {comparison}",
                    role="comparison",
                    preferred_type="table",
                    strategy=get_retrieval_strategy("comparison")  # FIX: Populate strategy
                )
            )
        elif timelines and num_slides >= 3:
            # Use timeline for table slide
            slides.append(
                SlidePlan(
                    slide=num_slides,
                    title="Timeline & Milestones",
                    intent=f"Chronological events, key dates, and historical development",
                    role="timeline",
                    preferred_type="table",
                    strategy=get_retrieval_strategy("timeline")  # FIX: Populate strategy
                )
            )
        else:
            # Conclusion slide
            slides.append(
                SlidePlan(
                    slide=num_slides,
                    title="Summary & Takeaways",
                    intent=f"Key takeaways, summary, and implications of {topic}",
                    role="conclusion",
                    preferred_type="bullet-points",
                    strategy=get_retrieval_strategy("conclusion")  # FIX: Populate strategy
                )
            )

        plan_result = SlidePlanResult(slides=slides)

        # Compute confidence scores for fallback plan
        self._compute_confidence_scores(plan_result, doc_insights)

        print(f"[SLIDE_PLANNER] ✓ Fallback plan created:")
        print(f"  - Total slides: {len(slides)}")
        print(f"  - Based on {len(themes)} themes from Phase 1")

        return plan_result


# =============================================================================
# Convenience Function
# =============================================================================

def plan_presentation_slides(
    topic: str,
    num_slides: int,
    user_prompt: Optional[str] = None,
    doc_insights: Optional[Dict[str, Any]] = None,
    doc_index: Optional['DocumentIndex'] = None,  # PHASE C: PRIMARY input
    use_fallback_on_failure: bool = True,
    model_name: str = "gpt-oss:20b"
) -> Optional[SlidePlanResult]:
    """
    Plan presentation slides (Phase 2: PLAN).

    Convenience function that creates planner and runs planning with fallback.

    PHASE C: Updated to support document-driven architecture.

    Args:
        topic: Presentation topic
        num_slides: Number of slides to plan
        user_prompt: Optional user requirements
        doc_insights: Document insights from Phase 1 (optional, legacy)
        doc_index: DocumentIndex with sections and capabilities (PRIMARY)
        use_fallback_on_failure: Use fallback plan if LLM planning fails
        model_name: LLM model for planning (default: gpt-oss:20b)

    Returns:
        SlidePlanResult with slide blueprints, or None if both fail
    """
    planner = SlidePlanner(model_name=model_name)

    # Try planning (document-driven if doc_index provided, AI-only otherwise)
    plan_result = planner.plan_slides(topic, num_slides, user_prompt, doc_insights, doc_index)

    # Fallback if planning failed
    if plan_result is None and use_fallback_on_failure:
        print(f"[SLIDE_PLANNER] Planning failed, using fallback mechanism")
        plan_result = planner.create_fallback_plan(topic, num_slides, doc_insights)

    return plan_result
