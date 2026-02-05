# #!/usr/bin/env python3
# """
# Retrieval and context extraction functionality with hybrid search
# - OCR-aware ingestion via DocumentProcessor (PDFs/DOCX/TXT; OCR on weak pages)
# - GLOBAL vectorstore caching across API requests
# - MMR-based dense retriever + BM25 via EnsembleRetriever
# - Retrieval scales with requested slide count (desired_slides)
# - Adaptive sufficiency gate (thresholds scale with ask size)
# """

# import os
# import re
# import hashlib
# from typing import List, Optional, Any, Dict, Tuple, Set

# from langchain_chroma import Chroma
# from langchain_community.retrievers import BM25Retriever
# from langchain.retrievers import EnsembleRetriever

# from .model_factory import ModelFactory
# from .config import (
#     RETRIEVAL_K,
#     MIN_WORDS_THRESHOLD,
#     MIN_STRUCTURE_LINES,
#     PATTERNS,
# )
# from .document_processor import DocumentProcessor
# from .vectorstore_cache import GLOBAL_VS_CACHE  # NEW IMPORT


# class RetrievalEngine:
#     """Handles vector store operations and context extraction"""

#     def __init__(self):
#         """Initialize retrieval engine with auto-clear global cache."""
#         self.embeddings = ModelFactory.create_embeddings()
#         self.document_processor = DocumentProcessor()

#     # -----------------------
#     # Internal: caching utils
#     # -----------------------
#     def _fingerprint_files(self, file_paths: List[str]) -> str:
#         """Create a stable fingerprint from file paths + size + mtime (fast; no file reads)."""
#         print(f"[FINGERPRINT] Starting fingerprint calculation for {len(file_paths)} files")
#         h = hashlib.sha256()
#         processed_count = 0
#         failed_count = 0

#         for p in sorted(set(fp for fp in file_paths if fp)):
#             print(f"[FINGERPRINT] Processing file: {p}")
#             try:
#                 st = os.stat(p)
#                 file_size = st.st_size
#                 mod_time = int(st.st_mtime)
#                 print(f"[FINGERPRINT]   Size: {file_size} bytes, Modified: {mod_time}")

#                 h.update(p.encode("utf-8"))
#                 h.update(str(file_size).encode("utf-8"))
#                 h.update(str(mod_time).encode("utf-8"))
#                 processed_count += 1
#                 print(f"[FINGERPRINT]   Successfully processed file {processed_count}")
#             except Exception as e:
#                 print(f"[FINGERPRINT]   Error processing file: {e}")
#                 # If stat fails, still include the path string so cache key changes if user edits list
#                 h.update(p.encode("utf-8"))
#                 failed_count += 1

#         fingerprint = h.hexdigest()
#         print(f"[FINGERPRINT] Complete: {processed_count} processed, {failed_count} failed")
#         print(f"[FINGERPRINT] Final hash: {fingerprint}")
#         return fingerprint

#     def _get_vectorstore(self, file_paths: Optional[List[str]]) -> Optional[Tuple[Chroma, List]]:
#         """
#         Simple auto-clear cache: files provided = use cache, no files = AI generation

#         Returns (vectorstore, splits) or None for AI-based generation.
#         """
#         print(f"[VECTORSTORE] Starting vectorstore retrieval process")

#         # CASE 1: No files = AI generation
#         if not file_paths:
#             print("[VECTORSTORE] No files provided, will use AI-based generation")
#             print("[VECTORSTORE] Returning None to trigger AI generation path")
#             return None

#         # CASE 2: Files provided = use cache with auto-clear
#         print(f"[VECTORSTORE] Files provided: {len(file_paths)} file(s)")
#         for i, fp in enumerate(file_paths, 1):
#             print(f"[VECTORSTORE]   File {i}: {fp}")

#         # Check cache first
#         print(f"[VECTORSTORE] Checking cache for existing vectorstore...")
#         vs, splits = GLOBAL_VS_CACHE.get_if_valid(file_paths)
#         if vs is not None:
#             print(f"[VECTORSTORE] Cache hit - reusing existing vectorstore")
#             print(f"[VECTORSTORE] Retrieved vectorstore with {len(splits) if splits else 0} splits")
#             return vs, splits

#         # Cache miss - create new
#         print(f"[VECTORSTORE] Cache miss - creating new vectorstore")
#         print(f"[VECTORSTORE] Starting document processing...")
#         splits = self.document_processor.load_and_process_files(file_paths)
#         print(f"[VECTORSTORE] Document processing complete")

#         if not splits:
#             print(f"[VECTORSTORE] Document processing failed - no splits created")
#             return None

#         print(f"[VECTORSTORE] Successfully created {len(splits)} document splits")

#         try:
#             print(f"[VECTORSTORE] Creating Chroma vectorstore from {len(splits)} documents...")
#             print(f"[VECTORSTORE] Using embeddings model: {type(self.embeddings).__name__}")
#             vs = Chroma.from_documents(documents=splits, embedding=self.embeddings)
#             print(f"[VECTORSTORE] Chroma vectorstore creation successful")
#             print(f"[VECTORSTORE] Vectorstore contains embeddings for {len(splits)} chunks")

#             # Auto-clear and store
#             print(f"[VECTORSTORE] Storing vectorstore in cache with auto-clear...")
#             GLOBAL_VS_CACHE.set_with_auto_clear(
#                 vectorstore=vs,
#                 splits=splits,
#                 file_paths=file_paths,
#                 topic=None,
#                 params={}
#             )
#             print(f"[VECTORSTORE] Vectorstore successfully cached")

#             return vs, splits

#         except Exception as e:
#             print(f"[VECTORSTORE] Failed to create vectorstore: {e}")
#             print(f"[VECTORSTORE] Error type: {type(e).__name__}")
#             return None

#     # -----------------------
#     # Public: simple semantic retriever (MMR)
#     # -----------------------
#     def create_retriever(self, file_paths: Optional[List[str]], desired_slides: Optional[int] = None) -> Optional[Any]:
#         """
#         Create a semantic retriever from files or return None for AI generation.

#         Returns None if no files provided (AI-based generation).
#         """
#         # If no files, return None (AI generation path)
#         if not file_paths:
#             print("🤖 No documents - will use AI generation")
#             return None

#         vs_and_splits = self._get_vectorstore(file_paths)
#         if not vs_and_splits:
#             return None

#         vectorstore, _ = vs_and_splits

#         # Scale MMR fetch_k for bigger decks
#         big = bool(desired_slides and desired_slides >= 20)
#         scale = 5 if big else 3
#         fetch_k = max(RETRIEVAL_K * scale, 30 if big else 10)

#         return vectorstore.as_retriever(
#             search_type="mmr",
#             search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
#         )

#     def extract_document_context(self, file_paths: Optional[List[str]], topic: str, desired_slides: Optional[int] = None, bullet_count: int = 4) -> str:
#         """
#         Extract context from documents or return empty string for AI generation.

#         If file_paths is None/empty, returns empty string (AI generation).
#         """
#         # No files = AI generation path
#         if not file_paths:
#             print("🤖 No documents provided - AI will generate content")
#             return ""

#         retriever = self.create_retriever(file_paths, desired_slides=desired_slides)
#         if not retriever:
#             return ""

#         try:
#             # Handle both Runnable and legacy APIs
#             try:
#                 docs = retriever.invoke(topic)
#             except AttributeError:
#                 docs = retriever.get_relevant_documents(topic)

#             return "\n\n".join(doc.page_content for doc in docs)
#         except Exception as e:
#             print(f"❌ Context extraction failed: {e}")
#             return ""

#     # -----------------------
#     # Public: hybrid retriever
#     # -----------------------
#     def create_hybrid_retriever(
#         self, file_paths: Optional[List[str]], topic: str = "", desired_slides: Optional[int] = None
#     ) -> Optional[Any]:
#         """
#         Create hybrid retriever or return None for AI generation.
#         """
#         # No files = AI generation
#         if not file_paths:
#             print("🤖 No documents for hybrid retriever")
#             return None

#         vs_and_splits = self._get_vectorstore(file_paths)
#         if not vs_and_splits:
#             print("❌ No vectorstore available for hybrid retriever")
#             return None

#         vectorstore, splits = vs_and_splits

#         big = bool(desired_slides and desired_slides >= 20)
#         scale = 5 if big else 3
#         fetch_k = max(RETRIEVAL_K * scale, 30 if big else 10)

#         try:
#             semantic_retriever = vectorstore.as_retriever(
#                 search_type="mmr",
#                 search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
#             )
#             keyword_retriever = BM25Retriever.from_documents(splits, k=RETRIEVAL_K)

#             hybrid_retriever = EnsembleRetriever(
#                 retrievers=[semantic_retriever, keyword_retriever],
#                 weights=[0.6, 0.4],
#             )
#             print("✅ Hybrid retriever created (60% semantic + 40% keyword)")
#             return hybrid_retriever

#         except Exception as e:
#             print(f"⚠️ Hybrid retrieval failed, falling back to semantic: {e}")
#             return vectorstore.as_retriever(
#                 search_type="mmr",
#                 search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
#             )

#     # -----------------------
#     # Context sufficiency (adaptive)
#     # -----------------------
#     def analyze_content_sufficiency(self, context: str, desired_slides: Optional[int] = None) -> bool:
#         """
#         Analyze if context is sufficient for document-based generation.
#         Thresholds scale with desired_slides (e.g., ×3 for 30 slides).
#         """
#         if not context:
#             return False

#         words = context.split()
#         lines = context.split("\n")

#         scale = 1 if not desired_slides else max(1, desired_slides // 10)  # e.g., 30 → 3x thresholds
#         has_enough_words = len(words) > (MIN_WORDS_THRESHOLD * scale)
#         has_structure = len(lines) > (MIN_STRUCTURE_LINES * scale)

#         # Data detection using patterns from config (robust to missing keys)
#         has_numbers = bool(re.search(PATTERNS.get("numbers", r"\b\d+(?:\.\d+)?\b"), context))
#         has_percentages = bool(re.search(PATTERNS.get("percentages", r"\b\d+(?:\.\d+)?\s?%\b"), context))
#         has_years = bool(re.search(PATTERNS.get("years", r"\b(19|20)\d{2}\b"), context))
#         has_technical_terms = bool(
#             re.search(PATTERNS.get("technical_terms", r"accuracy|dataset|method|results|evaluation"), context, re.IGNORECASE)
#         )

#         has_data = has_numbers or has_percentages or has_years or has_technical_terms
#         return has_enough_words and has_structure and has_data

#     # -----------------------
#     # Enhanced multi-query ctx
#     # -----------------------
#     def generate_multiple_queries(self, main_topic: str, slide_topic: str, user_prompt: Optional[str] = None) -> List[str]:
#         """Generate diverse queries using Ollama for comprehensive retrieval, incorporating user customization"""

#         # If topics are empty, return empty list
#         if not main_topic and not slide_topic:
#             return []

#         # If they're the same, just use one
#         combined_topic = f"{main_topic} {slide_topic}".strip()
#         if main_topic == slide_topic or not main_topic or not slide_topic:
#             combined_topic = main_topic or slide_topic

#         try:
#             # Use your existing embeddings model to generate variations
#             from .model_factory import ModelFactory
#             llm = ModelFactory.create_llm(model_role="primary")

#             # Build prompt with user customization if provided
#             user_context = ""
#             if user_prompt:
#                 user_context = f"\nUser's specific focus: {user_prompt}"
#                 print(f"  [MULTI-QUERY] Incorporating user prompt into queries: {user_prompt[:50]}...")

#             print(f"  [GENERATE] Diverse queries for: '{combined_topic}' with user focus: '{user_prompt}'")

#             # Prompt to generate diverse queries
#             prompt = f"""Generate 5 different search queries to find diverse information about: {combined_topic}{user_context}

# Rules:
# - Each query should explore a DIFFERENT aspect
# - Use varied vocabulary and perspectives
# - Include: overview, technical details, applications, challenges, examples
# - Keep queries concise (3-8 words each)
# - DO NOT repeat the same keywords
# {f"- IMPORTANT: Prioritize queries related to: {user_prompt}" if user_prompt else ""}

# Return ONLY the 5 queries, one per line, no numbering or bullets.

# Example for "Machine Learning in Healthcare" with focus on "cost reduction":
# healthcare ML cost savings
# medical AI budget optimization
# clinical efficiency machine learning
# automated diagnosis expense reduction
# predictive analytics healthcare economics

# Now generate 5 queries for: {combined_topic}{user_context}

# Queries:"""

#             print(f"  [INVOKE] LLM for query generation...")
#             response = llm.invoke(prompt)
#             print(f"  [RECEIVED] LLM response for query generation")

#             # Parse the response
#             queries = []
#             lines = response.content.strip().split('\n')
#             print(f"  [PARSE] Parsing {len(lines)} lines from LLM response: {response.content[:200]}...")

#             for line in lines:
#                 # Clean up the line
#                 query = line.strip()
#                 # Remove numbering if present (1., 2., etc.)
#                 query = query.lstrip('0123456789.-) ')
#                 # Skip empty lines
#                 if query and len(query) > 2:
#                     queries.append(query)

#             print(f"  [PARSED] {len(queries)} queries: {queries}")

#             # Always include the original as first query
#             queries.insert(0, combined_topic)
#             print(f"  [FINAL] Generated queries ({len(queries)}): {queries}")

#             # Ensure we have at least 3 queries, add fallbacks if needed
#             if len(queries) < 3:
#                 queries.extend([
#                     f"{slide_topic} overview",
#                     f"{slide_topic} key points",
#                     f"{slide_topic} details"
#                 ])

#             # Return up to 5 unique queries
#             seen = set()
#             unique_queries = []
#             for q in queries:
#                 q_lower = q.lower().strip()
#                 if q_lower not in seen and q_lower:
#                     seen.add(q_lower)
#                     unique_queries.append(q)
#                     if len(unique_queries) >= 5:
#                         break

#             print(f"📝 Generated {len(unique_queries)} diverse queries for: {combined_topic}")
#             for i, q in enumerate(unique_queries, 1):
#                 print(f"   Query {i}: {q}")

#             return unique_queries

#         except Exception as e:
#             print(f"⚠️ Query generation failed: {e}, using fallback")
#             # Fallback to simple variations
#             return [
#                 combined_topic,
#                 f"{slide_topic} overview",
#                 f"{slide_topic} details",
#                 f"{main_topic} applications",
#                 f"{slide_topic} examples"
#             ][:5]

#     def _doc_key(self, doc) -> str:
#         """Stable dedup key based on source and page; falls back to content hash."""
#         meta = getattr(doc, "metadata", {}) or {}
#         src = str(meta.get("source", ""))
#         pn = meta.get("page_number", meta.get("page"))
#         if src or pn is not None:
#             return f"{src}|{pn}"
#         return f"content|{hash(doc.page_content[:512])}"

#     def enhanced_extract_document_context(
#         self,
#         file_paths: Optional[List[str]],
#         main_topic: str,
#         slide_topic: str,
#         desired_slides: Optional[int] = None,
#         bullet_count: int = 4,
#         user_prompt: Optional[str] = None,
#     ) -> str:
#         """
#         Enhanced context extraction with hybrid retrieval and multi-query.
#         - Hybrid: semantic MMR + BM25
#         - Multi-query expansion based on slide intent
#         - Dedup by (source, page_number)
#         - Scales query budget and context cap by desired_slides
#         - Increases context retrieval for higher bullet counts
#         - Incorporates user customization prompts into query generation

#         If file_paths is empty, uses cached vectorstore.
#         """
#         print(f"[ENHANCED_RETRIEVAL] Starting enhanced document context extraction")
#         print(f"[ENHANCED_RETRIEVAL] Main topic: {main_topic}")
#         print(f"[ENHANCED_RETRIEVAL] Slide topic: {slide_topic}")
#         print(f"[ENHANCED_RETRIEVAL] Desired slides: {desired_slides}")
#         print(f"[ENHANCED_RETRIEVAL] Bullet count: {bullet_count}")
#         print(f"[ENHANCED_RETRIEVAL] User prompt: {user_prompt[:100] if user_prompt else 'None'}")
#         print(f"[ENHANCED_RETRIEVAL] Files provided: {len(file_paths) if file_paths else 0}")

#         # No files = AI generation path
#         if not file_paths:
#             print(f"[ENHANCED_RETRIEVAL] No documents - using AI generation")
#             print(f"[ENHANCED_RETRIEVAL] Returning empty string for AI generation path")
#             return ""

#         print(f"[ENHANCED_RETRIEVAL] Creating hybrid retriever...")
#         hybrid_retriever = self.create_hybrid_retriever(file_paths, main_topic, desired_slides=desired_slides)
#         if not hybrid_retriever:
#             print(f"[ENHANCED_RETRIEVAL] Failed to create hybrid retriever")
#             return ""
#         print(f"[ENHANCED_RETRIEVAL] Hybrid retriever created successfully")

#         try:
#             # HYBRID APPROACH: Combine existing logic with LLM-generated queries
#             queries = []

#             # KEEP EXISTING LOGIC - Always include main topic for relevance
#             if main_topic:
#                 queries.append(main_topic)

#             # KEEP EXISTING LOGIC - Add slide topic (may contain keywords)
#             if slide_topic and slide_topic != main_topic:
#                 queries.append(slide_topic)

#                 # KEEP EXISTING LOGIC - Extract keywords from long slide topics
#                 words = slide_topic.split()
#                 if len(words) > 3:
#                     # Extract significant words as additional queries
#                     significant_words = [w for w in words if len(w) > 4 and w.lower() not in ['with', 'from', 'that', 'this', 'will']]
#                     queries.extend(significant_words[:3])

#             print(f"  [QUERIES] Base queries before user prompt ({len(queries)}): {queries}")

#             # Add user prompt as a high-priority query if provided
#             if user_prompt:
#                 print(f"  [USER] Processing user prompt: '{user_prompt}'")
#                 # Add the full user prompt as a query
#                 combined_query = f"{slide_topic} {user_prompt}"
#                 queries.insert(0, combined_query)
#                 print(f"  [ADD] High-priority combined query: '{combined_query}'")

#                 # Extract key terms from user prompt
#                 user_words = user_prompt.split()
#                 key_user_terms = [w for w in user_words if len(w) > 3 and w.lower() not in ['make', 'this', 'slide', 'focus', 'more', 'about', 'with', 'from', 'that', 'will']]
#                 if key_user_terms:
#                     key_terms_query = f"{slide_topic} {' '.join(key_user_terms[:3])}"
#                     queries.append(key_terms_query)
#                     print(f"  [ADD] Key terms query: '{key_terms_query}' from: {key_user_terms[:3]}")

#             print(f"  [QUERIES] After user prompt processing ({len(queries)}): {queries}")

#             # NEW: Add LLM-generated diverse queries (with user_prompt if provided)
#             try:
#                 print(f"  [LLM] Starting multi-query generation...")
#                 llm_queries = self.generate_multiple_queries(main_topic, slide_topic, user_prompt)
#                 print(f"  [LLM] Generated {len(llm_queries)} queries: {llm_queries}")

#                 # Add LLM queries but skip duplicates
#                 added_count = 0
#                 for llm_q in llm_queries:
#                     if llm_q not in queries:
#                         queries.append(llm_q)
#                         added_count += 1
#                         print(f"    [ADD] Unique LLM query: '{llm_q}'")
#                     else:
#                         print(f"    [SKIP] Duplicate query: '{llm_q}'")

#                 print(f"  [RESULT] Added {added_count}/{len(llm_queries)} unique LLM-generated queries")
#                 if user_prompt:
#                     print(f"  [TAILORED] All queries tailored to user request: '{user_prompt[:50]}...'")
#             except Exception as e:
#                 print(f"  [ERROR] LLM query generation failed: {e}")
#                 # Continue with existing queries

#             # Remove duplicates while preserving order
#             seen = set()
#             unique_queries = []
#             for q in queries:
#                 q_lower = q.lower() if q else ""
#                 if q and q_lower not in seen:
#                     seen.add(q_lower)
#                     unique_queries.append(q)

#             # Prioritize: main topic first, then slide topic, then keywords, then LLM queries
#             # Limit to 7-8 queries for better coverage (increased from 5)
#             queries = unique_queries[:8]
#             print(f"  📝 Using {len(queries)} total queries (keyword + LLM)")

#             all_chunks: List[str] = []
#             seen: Set[str] = set()

#             for i, q in enumerate(queries, 1):
#                 try:
#                     print(f"   Query {i}: {q}")
#                     try:
#                         retrieved = hybrid_retriever.invoke(q)  # Runnable API
#                     except AttributeError:
#                         retrieved = hybrid_retriever.get_relevant_documents(q)  # legacy

#                     for d in retrieved:
#                         key = self._doc_key(d)
#                         if key not in seen:
#                             all_chunks.append(d.page_content)
#                             seen.add(key)
#                 except Exception as qe:
#                     print(f"⚠️ Query failed: {q} - {qe}")
#                     continue

#             print(f"📊 Retrieved {len(all_chunks)} unique chunks")

#             # Scale context cap (~1 chunk per 2 slides; min 12; max 40)
#             cap = 12 if desired_slides is None else min(40, max(12, desired_slides // 2))
            
#             # Add extra context for more bullets to ensure quality content
#             if bullet_count > 4:
#                 # Scale factor: 20% more context for 5-6 bullets, 50% more for 7-8, 80% more for 9-10
#                 scale_factor = 1.0 + min(0.8, (bullet_count - 4) * 0.15)
#                 original_cap = cap
#                 cap = int(cap * scale_factor)
#                 cap = min(cap, 50)  # Hard limit to prevent excessive context
#                 print(f"📊 Scaled context from {original_cap} to {cap} chunks for {bullet_count} bullets (factor: {scale_factor:.1f}x)")
            
#             return "\n\n".join(all_chunks[:cap])

#         except Exception as e:
#             print(f"⚠️ Enhanced retrieval failed, falling back: {e}")
#             return self.extract_document_context(file_paths, slide_topic, desired_slides=desired_slides, bullet_count=bullet_count)

#     # -----------------------
#     # Misc helpers (optional)
#     # -----------------------
#     def clean_text(self, text: str) -> str:
#         """Clean text content (from document_processor)"""
#         if not text:
#             return ""
#         text = " ".join(text.split())
#         text = re.sub(r"[^\w\s\.\,\!\?\-\:\;\(\)]", "", text)
#         return text

#!/usr/bin/env python3
"""
Retrieval and context extraction functionality with hybrid search
- OCR-aware ingestion via DocumentProcessor (PDFs/DOCX/TXT; OCR on weak pages)
- GLOBAL vectorstore caching across API requests
- MMR-based dense retriever + BM25 via EnsembleRetriever
- Retrieval scales with requested slide count (desired_slides)
- Adaptive sufficiency gate (thresholds scale with ask size)
"""

import os
import re
import hashlib
from typing import List, Optional, Any, Dict, Tuple, Set

from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain_classic.retrievers import EnsembleRetriever

from .model_factory import ModelFactory
from .config import (
    RETRIEVAL_K,
    MIN_WORDS_THRESHOLD,
    MIN_STRUCTURE_LINES,
    PATTERNS,
)
from .document_processor import DocumentProcessor
from .vectorstore_cache import GLOBAL_VS_CACHE  # NEW IMPORT


class RetrievalEngine:
    """Handles vector store operations and context extraction"""

    def __init__(self):
        """Initialize retrieval engine with auto-clear global cache."""
        self.embeddings = ModelFactory.create_embeddings()
        self.document_processor = DocumentProcessor()

    # -----------------------
    # Internal: caching utils
    # -----------------------
    def _fingerprint_files(self, file_paths: List[str]) -> str:
        """Create a stable fingerprint from file paths + size + mtime (fast; no file reads)."""
        print(f"[FINGERPRINT] Starting fingerprint calculation for {len(file_paths)} files")
        h = hashlib.sha256()
        processed_count = 0
        failed_count = 0

        for p in sorted(set(fp for fp in file_paths if fp)):
            print(f"[FINGERPRINT] Processing file: {p}")
            try:
                st = os.stat(p)
                file_size = st.st_size
                mod_time = int(st.st_mtime)
                print(f"[FINGERPRINT]   Size: {file_size} bytes, Modified: {mod_time}")

                h.update(p.encode("utf-8"))
                h.update(str(file_size).encode("utf-8"))
                h.update(str(mod_time).encode("utf-8"))
                processed_count += 1
                print(f"[FINGERPRINT]   Successfully processed file {processed_count}")
            except Exception as e:
                print(f"[FINGERPRINT]   Error processing file: {e}")
                # If stat fails, still include the path string so cache key changes if user edits list
                h.update(p.encode("utf-8"))
                failed_count += 1

        fingerprint = h.hexdigest()
        print(f"[FINGERPRINT] Complete: {processed_count} processed, {failed_count} failed")
        print(f"[FINGERPRINT] Final hash: {fingerprint}")
        return fingerprint

    def _get_vectorstore(self, file_paths: Optional[List[str]]) -> Optional[Tuple[Chroma, List]]:
        """
        Simple auto-clear cache: files provided = use cache, no files = AI generation

        Returns (vectorstore, splits) or None for AI-based generation.
        """
        print(f"[VECTORSTORE] Starting vectorstore retrieval process")

        # CASE 1: No files = AI generation
        if not file_paths:
            print("[VECTORSTORE] No files provided, will use AI-based generation")
            print("[VECTORSTORE] Returning None to trigger AI generation path")
            return None

        # CASE 2: Files provided = use cache with auto-clear
        print(f"[VECTORSTORE] Files provided: {len(file_paths)} file(s)")
        for i, fp in enumerate(file_paths, 1):
            print(f"[VECTORSTORE]   File {i}: {fp}")

        # Check cache first
        print(f"[VECTORSTORE] Checking cache for existing vectorstore...")
        vs, splits = GLOBAL_VS_CACHE.get_if_valid(file_paths)
        if vs is not None:
            print(f"[VECTORSTORE] Cache hit - reusing existing vectorstore")
            print(f"[VECTORSTORE] Retrieved vectorstore with {len(splits) if splits else 0} splits")
            return vs, splits

        # Cache miss - create new
        print(f"[VECTORSTORE] Cache miss - creating new vectorstore")
        print(f"[VECTORSTORE] Starting document processing...")
        splits = self.document_processor.load_and_process_files(file_paths)
        print(f"[VECTORSTORE] Document processing complete")

        if not splits:
            print(f"[VECTORSTORE] Document processing failed - no splits created")
            return None

        print(f"[VECTORSTORE] Successfully created {len(splits)} document splits")

        # PHASE 1: UNDERSTAND - Document Intelligence Pipeline (Phases A-F)
        # Runs automatically on cache miss - creates document_index + legacy document_insights
        try:
            print(f"[VECTORSTORE] Running document intelligence pipeline...")

            # Calculate total page count
            page_count = max(
                (split.metadata.get('page_number', 1) for split in splits),
                default=0
            )
            print(f"[VECTORSTORE] Total pages: {page_count}")

            # Phase B: Create ChunkInfo objects with capabilities
            chunk_infos = self.document_processor.create_chunk_infos(splits)

            # Phase F: Assemble complete DocumentIndex (orchestrates C→E)
            topic_hint = ""  # Could pass topic from higher level if available
            document_index = self.document_processor.assemble_document_index(
                chunks=chunk_infos,
                page_count=page_count,
                topic=topic_hint
            )

            # Store in GLOBAL_VS_CACHE (new fields)
            GLOBAL_VS_CACHE.document_index = document_index
            GLOBAL_VS_CACHE.document_strategy = document_index.strategy
            GLOBAL_VS_CACHE.page_count = page_count

            # FIX #6: Maintain legacy document_insights for backward compatibility
            # This allows existing code to continue working while migrating to document_index
            GLOBAL_VS_CACHE.document_insights = self._to_legacy_format(document_index)

            print(f"[VECTORSTORE] ✓ Document intelligence pipeline complete:")
            print(f"  - Strategy: {document_index.strategy}")
            print(f"  - Sections: {len(document_index.sections)}")
            print(f"  - Chunks: {len(document_index.chunks)}")
            print(f"  - Semantic concepts: {len(document_index.semantic_index)}")
            print(f"  - Legacy format: {len(GLOBAL_VS_CACHE.document_insights.get('themes', []))} themes")

        except Exception as e:
            print(f"[VECTORSTORE] Document intelligence failed (non-critical): {e}")
            import traceback
            traceback.print_exc()

            # Fallback to empty structures
            from .models import create_empty_document_index
            GLOBAL_VS_CACHE.document_index = create_empty_document_index("AI_ONLY")
            GLOBAL_VS_CACHE.document_strategy = "AI_ONLY"
            GLOBAL_VS_CACHE.page_count = 0
            GLOBAL_VS_CACHE.document_insights = {
                "themes": [],
                "definitions": [],
                "timelines": [],
                "comparisons": []
            }
            print(f"[VECTORSTORE] Using fallback empty structures")

        try:
            print(f"[VECTORSTORE] Creating Chroma vectorstore from {len(splits)} documents...")
            print(f"[VECTORSTORE] Using embeddings model: {type(self.embeddings).__name__}")
            vs = Chroma.from_documents(documents=splits, embedding=self.embeddings)
            print(f"[VECTORSTORE] Chroma vectorstore creation successful")
            print(f"[VECTORSTORE] Vectorstore contains embeddings for {len(splits)} chunks")

            # Auto-clear and store
            print(f"[VECTORSTORE] Storing vectorstore in cache with auto-clear...")
            GLOBAL_VS_CACHE.set_with_auto_clear(
                vectorstore=vs,
                splits=splits,
                file_paths=file_paths,
                topic=None,
                params={}
            )
            print(f"[VECTORSTORE] Vectorstore successfully cached")

            return vs, splits

        except Exception as e:
            print(f"[VECTORSTORE] Failed to create vectorstore: {e}")
            print(f"[VECTORSTORE] Error type: {type(e).__name__}")
            return None

    @staticmethod
    def _to_legacy_format(document_index: 'DocumentIndex') -> Dict[str, List[str]]:
        """
        Convert DocumentIndex to legacy document_insights format (Fix #6).

        Maintains backward compatibility for existing code that uses:
        - GLOBAL_VS_CACHE.document_insights['themes']
        - GLOBAL_VS_CACHE.document_insights['comparisons']

        New code should use GLOBAL_VS_CACHE.document_index instead.

        Args:
            document_index: New DocumentIndex object

        Returns:
            Legacy format dict with themes, definitions, timelines, comparisons
        """
        # Extract themes from section titles
        themes = [section.title for section in document_index.sections]

        # Extract definitions from chunks with defines_terms capability
        definitions = []
        for chunk in document_index.chunks:
            if chunk.capabilities.defines_terms:
                # Extract first sentence as definition
                first_sentence = chunk.text.split('.')[0]
                if len(first_sentence) < 150:
                    definitions.append(first_sentence.strip())
        definitions = definitions[:10]  # Limit to 10

        # Extract timelines from chunks with temporal info
        timelines = []
        for chunk in document_index.chunks:
            if chunk.capabilities.contains_temporal_info:
                # Extract first sentence with temporal info
                first_sentence = chunk.text.split('.')[0]
                if len(first_sentence) < 150:
                    timelines.append(first_sentence.strip())
        timelines = timelines[:10]  # Limit to 10

        # Extract comparisons from chunks with compares_entities capability
        comparisons = []
        for chunk in document_index.chunks:
            if chunk.capabilities.compares_entities:
                # Extract first sentence with comparison
                first_sentence = chunk.text.split('.')[0]
                if len(first_sentence) < 150:
                    comparisons.append(first_sentence.strip())
        comparisons = comparisons[:10]  # Limit to 10

        return {
            "themes": themes,
            "definitions": definitions,
            "timelines": timelines,
            "comparisons": comparisons
        }

    # -----------------------
    # Public: simple semantic retriever (MMR)
    # -----------------------
    def create_retriever(self, file_paths: Optional[List[str]], desired_slides: Optional[int] = None) -> Optional[Any]:
        """
        Create a semantic retriever from files or return None for AI generation.

        Returns None if no files provided (AI-based generation).
        """
        # If no files, return None (AI generation path)
        if not file_paths:
            print("🤖 No documents - will use AI generation")
            return None

        vs_and_splits = self._get_vectorstore(file_paths)
        if not vs_and_splits:
            return None

        vectorstore, _ = vs_and_splits

        # Scale MMR fetch_k for bigger decks
        big = bool(desired_slides and desired_slides >= 20)
        scale = 5 if big else 3
        fetch_k = max(RETRIEVAL_K * scale, 30 if big else 10)

        return vectorstore.as_retriever(
            search_type="mmr",
            search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
        )

    def extract_document_context(self, file_paths: Optional[List[str]], topic: str, desired_slides: Optional[int] = None, bullet_count: int = 4) -> str:
        """
        Extract context from documents or return empty string for AI generation.

        If file_paths is None/empty, returns empty string (AI generation).
        """
        # No files = AI generation path
        if not file_paths:
            print("🤖 No documents provided - AI will generate content")
            return ""

        retriever = self.create_retriever(file_paths, desired_slides=desired_slides)
        if not retriever:
            return ""

        try:
            # Handle both Runnable and legacy APIs
            try:
                docs = retriever.invoke(topic)
            except AttributeError:
                docs = retriever.get_relevant_documents(topic)

            return "\n\n".join(doc.page_content for doc in docs)
        except Exception as e:
            print(f"❌ Context extraction failed: {e}")
            return ""

    # -----------------------
    # Public: hybrid retriever
    # -----------------------
    def create_hybrid_retriever(
        self, file_paths: Optional[List[str]], topic: str = "", desired_slides: Optional[int] = None
    ) -> Optional[Any]:
        """
        Create hybrid retriever or return None for AI generation.
        """
        # No files = AI generation
        if not file_paths:
            print("🤖 No documents for hybrid retriever")
            return None

        vs_and_splits = self._get_vectorstore(file_paths)
        if not vs_and_splits:
            print("❌ No vectorstore available for hybrid retriever")
            return None

        vectorstore, splits = vs_and_splits

        big = bool(desired_slides and desired_slides >= 20)
        scale = 5 if big else 3
        fetch_k = max(RETRIEVAL_K * scale, 30 if big else 10)

        try:
            semantic_retriever = vectorstore.as_retriever(
                search_type="mmr",
                search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
            )
            keyword_retriever = BM25Retriever.from_documents(splits, k=RETRIEVAL_K)

            hybrid_retriever = EnsembleRetriever(
                retrievers=[semantic_retriever, keyword_retriever],
                weights=[0.6, 0.4],
            )
            print("✅ Hybrid retriever created (60% semantic + 40% keyword)")
            return hybrid_retriever

        except Exception as e:
            print(f"⚠️ Hybrid retrieval failed, falling back to semantic: {e}")
            return vectorstore.as_retriever(
                search_type="mmr",
                search_kwargs={"k": RETRIEVAL_K, "fetch_k": fetch_k, "lambda_mult": 0.5},
            )

    # -----------------------
    # Context sufficiency (adaptive)
    # -----------------------
    def analyze_content_sufficiency(self, context: str, desired_slides: Optional[int] = None) -> bool:
        """
        Analyze if context is sufficient for document-based generation.
        Thresholds scale with desired_slides (e.g., ×3 for 30 slides).
        """
        if not context:
            return False

        words = context.split()
        lines = context.split("\n")

        scale = 1 if not desired_slides else max(1, desired_slides // 10)  # e.g., 30 → 3x thresholds
        has_enough_words = len(words) > (MIN_WORDS_THRESHOLD * scale)
        has_structure = len(lines) > (MIN_STRUCTURE_LINES * scale)

        # Data detection using patterns from config (robust to missing keys)
        has_numbers = bool(re.search(PATTERNS.get("numbers", r"\b\d+(?:\.\d+)?\b"), context))
        has_percentages = bool(re.search(PATTERNS.get("percentages", r"\b\d+(?:\.\d+)?\s?%\b"), context))
        has_years = bool(re.search(PATTERNS.get("years", r"\b(19|20)\d{2}\b"), context))
        has_technical_terms = bool(
            re.search(PATTERNS.get("technical_terms", r"accuracy|dataset|method|results|evaluation"), context, re.IGNORECASE)
        )

        has_data = has_numbers or has_percentages or has_years or has_technical_terms
        return has_enough_words and has_structure and has_data

    # -----------------------
    # Enhanced multi-query ctx
    # -----------------------
    def generate_multiple_queries(self, main_topic: str, slide_topic: str, user_prompt: Optional[str] = None) -> List[str]:
        """Generate diverse queries using Ollama for comprehensive retrieval, incorporating user customization"""

        # If topics are empty, return empty list
        if not main_topic and not slide_topic:
            return []

        # If they're the same, just use one
        combined_topic = f"{main_topic} {slide_topic}".strip()
        if main_topic == slide_topic or not main_topic or not slide_topic:
            combined_topic = main_topic or slide_topic

        try:
            # Use your existing embeddings model to generate variations
            from .model_factory import ModelFactory
            llm = ModelFactory.create_llm(model_role="primary")

            # Build prompt with user customization if provided
            user_context = ""
            if user_prompt:
                user_context = f"\nUser's specific focus: {user_prompt}"
                print(f"  [MULTI-QUERY] Incorporating user prompt into queries: {user_prompt[:50]}...")

            print(f"  [GENERATE] Diverse queries for: '{combined_topic}' with user focus: '{user_prompt}'")

            # Prompt to generate diverse queries
            prompt = f"""Generate 5 different search queries to find diverse information about: {combined_topic}{user_context}

Rules:
- Each query should explore a DIFFERENT aspect
- Use varied vocabulary and perspectives
- Include: overview, technical details, applications, challenges, examples
- Keep queries concise (3-8 words each)
- DO NOT repeat the same keywords
{f"- IMPORTANT: Prioritize queries related to: {user_prompt}" if user_prompt else ""}

Return ONLY the 5 queries, one per line, no numbering or bullets.

Example for "Machine Learning in Healthcare" with focus on "cost reduction":
healthcare ML cost savings
medical AI budget optimization
clinical efficiency machine learning
automated diagnosis expense reduction
predictive analytics healthcare economics

Now generate 5 queries for: {combined_topic}{user_context}

Queries:"""

            print(f"  [INVOKE] LLM for query generation...")
            response = llm.invoke(prompt)
            print(f"  [RECEIVED] LLM response for query generation")

            # Parse the response
            queries = []
            lines = response.content.strip().split('\n')
            print(f"  [PARSE] Parsing {len(lines)} lines from LLM response: {response.content[:200]}...")

            for line in lines:
                # Clean up the line
                query = line.strip()
                # Remove numbering if present (1., 2., etc.)
                query = query.lstrip('0123456789.-) ')
                # Skip empty lines
                if query and len(query) > 2:
                    queries.append(query)

            print(f"  [PARSED] {len(queries)} queries: {queries}")

            # Always include the original as first query
            queries.insert(0, combined_topic)
            print(f"  [FINAL] Generated queries ({len(queries)}): {queries}")

            # Ensure we have at least 3 queries, add fallbacks if needed
            if len(queries) < 3:
                queries.extend([
                    f"{slide_topic} overview",
                    f"{slide_topic} key points",
                    f"{slide_topic} details"
                ])

            # Return up to 5 unique queries
            seen = set()
            unique_queries = []
            for q in queries:
                q_lower = q.lower().strip()
                if q_lower not in seen and q_lower:
                    seen.add(q_lower)
                    unique_queries.append(q)
                    if len(unique_queries) >= 5:
                        break

            print(f"📝 Generated {len(unique_queries)} diverse queries for: {combined_topic}")
            for i, q in enumerate(unique_queries, 1):
                print(f"   Query {i}: {q}")

            return unique_queries

        except Exception as e:
            print(f"⚠️ Query generation failed: {e}, using fallback")
            # Fallback to simple variations
            return [
                combined_topic,
                f"{slide_topic} overview",
                f"{slide_topic} details",
                f"{main_topic} applications",
                f"{slide_topic} examples"
            ][:5]

    def _doc_key(self, doc) -> str:
        """Stable dedup key based on source and page; falls back to content hash."""
        meta = getattr(doc, "metadata", {}) or {}
        src = str(meta.get("source", ""))
        pn = meta.get("page_number", meta.get("page"))
        if src or pn is not None:
            return f"{src}|{pn}"
        return f"content|{hash(doc.page_content[:512])}"

    def enhanced_extract_document_context(
        self,
        file_paths: Optional[List[str]],
        main_topic: str,
        slide_topic: str,
        desired_slides: Optional[int] = None,
        bullet_count: int = 4,
        user_prompt: Optional[str] = None,
    ) -> str:
        """
        Enhanced context extraction with hybrid retrieval and multi-query.
        - Hybrid: semantic MMR + BM25
        - Multi-query expansion based on slide intent
        - Dedup by (source, page_number)
        - Scales query budget and context cap by desired_slides
        - Increases context retrieval for higher bullet counts
        - Incorporates user customization prompts into query generation

        If file_paths is empty, uses cached vectorstore.
        """
        print(f"[ENHANCED_RETRIEVAL] Starting enhanced document context extraction")
        print(f"[ENHANCED_RETRIEVAL] Main topic: {main_topic}")
        print(f"[ENHANCED_RETRIEVAL] Slide topic: {slide_topic}")
        print(f"[ENHANCED_RETRIEVAL] Desired slides: {desired_slides}")
        print(f"[ENHANCED_RETRIEVAL] Bullet count: {bullet_count}")
        print(f"[ENHANCED_RETRIEVAL] User prompt: {user_prompt[:100] if user_prompt else 'None'}")
        print(f"[ENHANCED_RETRIEVAL] Files provided: {len(file_paths) if file_paths else 0}")

        # No files = AI generation path
        if not file_paths:
            print(f"[ENHANCED_RETRIEVAL] No documents - using AI generation")
            print(f"[ENHANCED_RETRIEVAL] Returning empty string for AI generation path")
            return ""

        print(f"[ENHANCED_RETRIEVAL] Creating hybrid retriever...")
        hybrid_retriever = self.create_hybrid_retriever(file_paths, main_topic, desired_slides=desired_slides)
        if not hybrid_retriever:
            print(f"[ENHANCED_RETRIEVAL] Failed to create hybrid retriever")
            return ""
        print(f"[ENHANCED_RETRIEVAL] Hybrid retriever created successfully")

        try:
            # HYBRID APPROACH: Combine existing logic with LLM-generated queries
            queries = []

            # KEEP EXISTING LOGIC - Always include main topic for relevance
            if main_topic:
                queries.append(main_topic)

            # KEEP EXISTING LOGIC - Add slide topic (may contain keywords)
            if slide_topic and slide_topic != main_topic:
                queries.append(slide_topic)

                # KEEP EXISTING LOGIC - Extract keywords from long slide topics
                words = slide_topic.split()
                if len(words) > 3:
                    # Extract significant words as additional queries
                    significant_words = [w for w in words if len(w) > 4 and w.lower() not in ['with', 'from', 'that', 'this', 'will']]
                    queries.extend(significant_words[:3])

            print(f"  [QUERIES] Base queries before user prompt ({len(queries)}): {queries}")

            # Add user prompt as a high-priority query if provided
            if user_prompt:
                print(f"  [USER] Processing user prompt: '{user_prompt}'")
                # Add the full user prompt as a query
                combined_query = f"{slide_topic} {user_prompt}"
                queries.insert(0, combined_query)
                print(f"  [ADD] High-priority combined query: '{combined_query}'")

                # Extract key terms from user prompt
                user_words = user_prompt.split()
                key_user_terms = [w for w in user_words if len(w) > 3 and w.lower() not in ['make', 'this', 'slide', 'focus', 'more', 'about', 'with', 'from', 'that', 'will']]
                if key_user_terms:
                    key_terms_query = f"{slide_topic} {' '.join(key_user_terms[:3])}"
                    queries.append(key_terms_query)
                    print(f"  [ADD] Key terms query: '{key_terms_query}' from: {key_user_terms[:3]}")

            print(f"  [QUERIES] After user prompt processing ({len(queries)}): {queries}")

            # NEW: Add LLM-generated diverse queries (with user_prompt if provided)
            try:
                print(f"  [LLM] Starting multi-query generation...")
                llm_queries = self.generate_multiple_queries(main_topic, slide_topic, user_prompt)
                print(f"  [LLM] Generated {len(llm_queries)} queries: {llm_queries}")

                # Add LLM queries but skip duplicates
                added_count = 0
                for llm_q in llm_queries:
                    if llm_q not in queries:
                        queries.append(llm_q)
                        added_count += 1
                        print(f"    [ADD] Unique LLM query: '{llm_q}'")
                    else:
                        print(f"    [SKIP] Duplicate query: '{llm_q}'")

                print(f"  [RESULT] Added {added_count}/{len(llm_queries)} unique LLM-generated queries")
                if user_prompt:
                    print(f"  [TAILORED] All queries tailored to user request: '{user_prompt[:50]}...'")
            except Exception as e:
                print(f"  [ERROR] LLM query generation failed: {e}")
                # Continue with existing queries

            # Remove duplicates while preserving order
            seen = set()
            unique_queries = []
            for q in queries:
                q_lower = q.lower() if q else ""
                if q and q_lower not in seen:
                    seen.add(q_lower)
                    unique_queries.append(q)

            # Prioritize: main topic first, then slide topic, then keywords, then LLM queries
            # Limit to 7-8 queries for better coverage (increased from 5)
            queries = unique_queries[:8]
            print(f"  📝 Using {len(queries)} total queries (keyword + LLM)")

            all_chunks: List[str] = []
            seen: Set[str] = set()

            for i, q in enumerate(queries, 1):
                try:
                    print(f"   Query {i}: {q}")
                    try:
                        retrieved = hybrid_retriever.invoke(q)  # Runnable API
                    except AttributeError:
                        retrieved = hybrid_retriever.get_relevant_documents(q)  # legacy

                    for d in retrieved:
                        key = self._doc_key(d)
                        if key not in seen:
                            all_chunks.append(d.page_content)
                            seen.add(key)
                except Exception as qe:
                    print(f"⚠️ Query failed: {q} - {qe}")
                    continue

            print(f"📊 Retrieved {len(all_chunks)} unique chunks")

            # Scale context cap (~1 chunk per 2 slides; min 12; max 40)
            cap = 12 if desired_slides is None else min(40, max(12, desired_slides // 2))
            
            # Add extra context for more bullets to ensure quality content
            if bullet_count > 4:
                # Scale factor: 20% more context for 5-6 bullets, 50% more for 7-8, 80% more for 9-10
                scale_factor = 1.0 + min(0.8, (bullet_count - 4) * 0.15)
                original_cap = cap
                cap = int(cap * scale_factor)
                cap = min(cap, 50)  # Hard limit to prevent excessive context
                print(f"📊 Scaled context from {original_cap} to {cap} chunks for {bullet_count} bullets (factor: {scale_factor:.1f}x)")
            
            return "\n\n".join(all_chunks[:cap])

        except Exception as e:
            print(f"⚠️ Enhanced retrieval failed, falling back: {e}")
            return self.extract_document_context(file_paths, slide_topic, desired_slides=desired_slides, bullet_count=bullet_count)

    # -------------------------------------------
    # Phase 3: Slide-Specific Retrieval (4-Phase Pipeline)
    # -------------------------------------------
    def retrieve_for_slide(
        self,
        slide_plan,  # SlidePlan object from slide_planner.py
        file_paths: List[str],
        main_topic: str
    ) -> str:
        """
        Phase 3: Slide-Specific Retrieval with Role-Aware Intelligence

        Implements 8-step retrieval flow:
        1. Build primary query from slide.title + slide.intent
        2. Multi-query expansion per slide
        3. Role-aware retrieval strategy (KEY!)
        4. Retrieve chunks per query
        5. De-duplication
        6. Re-ranking (keyword overlap as proxy, can upgrade to embeddings later)
        7. Context trimming (hard limits per role)
        8. Return slide-specific context + cache for regeneration (Phase 3.5)

        Args:
            slide_plan: SlidePlan object with title, intent, role, preferred_type
            file_paths: Document files
            main_topic: Presentation topic

        Returns:
            Slide-specific context (800-1800 chars depending on role)
        """
        from .vectorstore_cache import GLOBAL_VS_CACHE

        # Phase 3.5: Check cache first (for deterministic regeneration)
        cache_key = f"{slide_plan.slide}:{slide_plan.title}"
        cached = GLOBAL_VS_CACHE.slide_contexts.get(cache_key)

        if cached:
            print(f"\n[PHASE 3.5: CACHE] ✓ Using cached context for Slide {slide_plan.slide}")
            print(f"[PHASE 3.5]   Cached context: {len(cached['context'])} chars")
            print(f"[PHASE 3.5]   Role: {cached['role']}, Intent: {cached['intent'][:60]}...")
            return cached["context"]

        print(f"\n[PHASE 3: RETRIEVE] Slide {slide_plan.slide} - {slide_plan.title}")
        print(f"[PHASE 3]   Role: {slide_plan.role}")
        print(f"[PHASE 3]   Type: {slide_plan.preferred_type}")

        # STEP 1: Build primary retrieval query
        primary_query = f"{slide_plan.title}. Intent: {slide_plan.intent}"
        print(f"[PHASE 3] STEP 1: Primary query = '{primary_query[:80]}...'")

        # STEP 2: Multi-query expansion (per slide)
        try:
            expanded_queries = self.generate_multiple_queries(
                main_topic=main_topic,
                slide_topic=f"{slide_plan.title}. {slide_plan.intent}",
                user_prompt=None
            )
            print(f"[PHASE 3] STEP 2: Expanded to {len(expanded_queries)} queries")
        except Exception as e:
            print(f"[PHASE 3] STEP 2: Multi-query expansion failed: {e}")
            expanded_queries = [primary_query]

        # STEP 3: Role-aware retrieval strategy
        role_config = self._get_role_retrieval_config(slide_plan.role)
        print(f"[PHASE 3] STEP 3: Role config = {role_config}")

        # STEP 4: Retrieve chunks per query
        print(f"[PHASE 3] STEP 4: Retrieving chunks...")

        # Cache hybrid retriever per request (auto-reset on file_paths change)
        cache_key_files = tuple(sorted(file_paths)) if file_paths else ()

        if (not hasattr(self, "_cached_hybrid_retriever") or
            not hasattr(self, "_cached_hybrid_key") or
            self._cached_hybrid_key != cache_key_files):
            print(f"[PHASE 3]   Creating new cached hybrid retriever...")
            self._cached_hybrid_retriever = self.create_hybrid_retriever(
                file_paths, main_topic, desired_slides=1
            )
            self._cached_hybrid_key = cache_key_files
        else:
            print(f"[PHASE 3]   Reusing cached hybrid retriever")

        hybrid_retriever = self._cached_hybrid_retriever

        if not hybrid_retriever:
            print(f"[PHASE 3] ✗ Failed to create hybrid retriever")
            return ""

        all_chunks: List = []
        seen_keys: Set[str] = set()

        for i, query in enumerate(expanded_queries[:role_config["max_queries"]], 1):
            try:
                print(f"[PHASE 3]   Query {i}/{role_config['max_queries']}: {query[:60]}...")
                try:
                    retrieved = hybrid_retriever.invoke(query)
                except AttributeError:
                    retrieved = hybrid_retriever.get_relevant_documents(query)

                for doc in retrieved:
                    key = self._doc_key(doc)
                    if key not in seen_keys:
                        all_chunks.append({
                            "content": doc.page_content,
                            "key": key,
                            "metadata": doc.metadata if hasattr(doc, 'metadata') else {},
                            "query": query
                        })
                        seen_keys.add(key)
            except Exception as e:
                print(f"[PHASE 3]   ⚠️ Query {i} failed: {e}")
                continue

        print(f"[PHASE 3] STEP 4: Retrieved {len(all_chunks)} unique chunks")

        # STEP 5: De-duplication (already done via seen_keys)
        print(f"[PHASE 3] STEP 5: De-duplication complete ({len(all_chunks)} unique)")

        # STEP 6: Re-ranking
        print(f"[PHASE 3] STEP 6: Re-ranking chunks...")
        ranked_chunks = self._rerank_chunks(
            chunks=all_chunks,
            primary_query=primary_query,
            slide_intent=slide_plan.intent,
            role=slide_plan.role
        )

        # STEP 7: Context trimming
        print(f"[PHASE 3] STEP 7: Trimming to {role_config['max_chars']} chars (role={slide_plan.role})")
        slide_context = self._trim_context_to_limit(
            ranked_chunks,
            max_chars=role_config['max_chars'],
            role=slide_plan.role
        )

        # Minimum-context guard
        if len(slide_context) < 300:
            print(f"[PHASE 3] ⚠️ Context too small ({len(slide_context)} chars < 300)")
            print(f"[PHASE 3] Attempting broader retrieval fallback...")
            try:
                broad_query = slide_plan.title
                retrieved = hybrid_retriever.invoke(broad_query)
                fallback_chunks = [{"content": doc.page_content, "score": 0.5} for doc in retrieved[:10]]
                slide_context = self._trim_context_to_limit(fallback_chunks, role_config['max_chars'], slide_plan.role)

                if len(slide_context) < 300:
                    print(f"[PHASE 3] ⚠️ Fallback insufficient, allowing AI-only generation")
                    return ""
                else:
                    print(f"[PHASE 3] ✓ Fallback successful ({len(slide_context)} chars)")
            except Exception as e:
                print(f"[PHASE 3] ✗ Fallback failed: {e}")
                return ""

        # STEP 8: Return + cache for regeneration (Phase 3.5)
        print(f"[PHASE 3] STEP 8: ✓ Final context = {len(slide_context)} chars")

        # Phase 3.5: Store in cache for deterministic regeneration
        cache_key = f"{slide_plan.slide}:{slide_plan.title}"
        GLOBAL_VS_CACHE.slide_contexts[cache_key] = {
            "context": slide_context,
            "role": slide_plan.role,
            "intent": slide_plan.intent,
        }
        print(f"[PHASE 3.5] Cached context for Slide {slide_plan.slide} (key: {cache_key})")

        return slide_context

    def clear_cached_retriever(self):
        """Clear cached hybrid retriever (called automatically on file_paths change)."""
        if hasattr(self, "_cached_hybrid_retriever"):
            del self._cached_hybrid_retriever
            del self._cached_hybrid_key
            print(f"[PHASE 3] Cached hybrid retriever cleared")

    def _get_role_retrieval_config(self, role: str) -> Dict[str, Any]:
        """Get retrieval configuration for slide role."""
        configs = {
            "overview": {"max_chars": 1200, "max_queries": 5, "filter_hints": [], "require_hints": False},
            "explanation": {"max_chars": 1500, "max_queries": 6, "filter_hints": [], "require_hints": False},
            "definition": {"max_chars": 800, "max_queries": 4, "filter_hints": ["means", "defined as", "shall mean", "refers to", "definition"], "require_hints": True},
            "comparison": {"max_chars": 1800, "max_queries": 7, "filter_hints": ["vs", "versus", "compared to", "difference", "contrast", "while", "whereas"], "require_hints": False},
            "timeline": {"max_chars": 1600, "max_queries": 6, "filter_hints": ["date", "year", "period", "since", "until", "from", "to", "19", "20"], "require_hints": True},
            "conclusion": {"max_chars": 1000, "max_queries": 4, "filter_hints": ["summary", "conclusion", "overall", "key takeaway", "in summary"], "require_hints": False}
        }
        return configs.get(role, configs["explanation"])

    def _rerank_chunks(self, chunks: List[Dict], primary_query: str, slide_intent: str, role: str) -> List[Dict]:
        """
        Re-rank chunks by semantic similarity + intent overlap + role bonus.

        Upgraded with SequenceMatcher for better semantic matching (not just keyword overlap).
        """
        from difflib import SequenceMatcher

        role_config = self._get_role_retrieval_config(role)
        filter_hints = role_config.get("filter_hints", [])
        require_hints = role_config.get("require_hints", False)

        intent_keywords = set(w.lower() for w in slide_intent.split() if len(w) > 3)
        primary_query_lower = primary_query.lower()

        for chunk in chunks:
            content_lower = chunk["content"].lower()
            content_words = set(w.lower() for w in chunk["content"].split() if len(w) > 3)

            # UPGRADED: Use SequenceMatcher for fuzzy semantic similarity
            # This captures paraphrases and semantically similar text better than keyword overlap
            semantic_score = SequenceMatcher(None, primary_query_lower, content_lower).ratio()

            # Intent overlap (still using keyword overlap for specific terms)
            intent_overlap = len(intent_keywords & content_words) / max(len(intent_keywords), 1)

            # Role bonus (hint detection for definition/timeline roles)
            role_bonus = 0.0
            has_role_hints = False
            if filter_hints:
                hint_matches = sum(1 for hint in filter_hints if hint in content_lower)
                if hint_matches > 0:
                    has_role_hints = True
                    role_bonus = min(1.0, hint_matches * 0.3)

            # NEW SCORING FORMULA: 50% semantic + 30% intent + 20% role
            # (Previously: 60% query_overlap + 30% intent + 10% role)
            score = 0.5 * semantic_score + 0.3 * intent_overlap + 0.2 * role_bonus

            # Soft filtering: Penalize definition/timeline chunks without hints
            if require_hints and not has_role_hints:
                score *= 0.5

            chunk["score"] = score

        ranked = sorted(chunks, key=lambda x: x["score"], reverse=True)

        if ranked:
            top_scores = [f"{c['score']:.2f}" for c in ranked[:3]]
            print("[PHASE 3]   Top 3 scores (semantic):", top_scores)

        return ranked

    def _trim_context_to_limit(self, chunks: List[Dict], max_chars: int, role: str) -> str:
        """Trim context to character limit while preserving chunk integrity."""
        context_parts = []
        total_chars = 0

        for chunk in chunks:
            content = chunk["content"]
            content_len = len(content)

            if total_chars + content_len + 4 > max_chars:
                remaining = max_chars - total_chars - 4
                if remaining > 200:
                    truncated = content[:remaining]
                    last_period = truncated.rfind('.')
                    if last_period > 100:
                        truncated = truncated[:last_period + 1]
                    context_parts.append(truncated)
                    total_chars += len(truncated) + 2
                break

            context_parts.append(content)
            total_chars += content_len + 2

        context = "\n\n".join(context_parts)
        print(f"[PHASE 3]   Used {len(context_parts)} chunks, {len(context)} chars (limit: {max_chars})")

        return context

    # -----------------------
    # Misc helpers (optional)
    # -----------------------
    def clean_text(self, text: str) -> str:
        """Clean text content (from document_processor)"""
        if not text:
            return ""
        text = " ".join(text.split())
        text = re.sub(r"[^\w\s\.\,\!\?\-\:\;\(\)]", "", text)
        return text