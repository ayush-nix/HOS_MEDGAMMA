# #!/usr/bin/env python3
# """
# Document processing functionality for PPT Generator
# - Adds OCR fallback for scanned/low-text PDFs (PyMuPDF + PIL + pytesseract)
# - Keeps previous API and behavior intact
# """
# from typing import List, Optional, Iterable
# from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader

# # Prefer the modern splitter; fall back if not installed
# try:
#     from langchain_text_splitters import RecursiveCharacterTextSplitter
# except Exception:
#     from langchain.text_splitter import RecursiveCharacterTextSplitter

# from langchain_core.documents import Document
# from .config import CHUNK_SIZE, CHUNK_OVERLAP

# # ---------- Tunables ----------
# _MIN_TEXT_PER_PAGE_CHARS = 40           # if a page has less chars than this → OCR that page
# _OCR_DEFAULT_LANG = "eng"               # Tesseract language; extend if you need multilingual OCR
# _OCR_DPI = 200                          # rasterization DPI (balance speed/accuracy)
# # --------------------------------


# class DocumentProcessor:
#     """Handles all document loading and processing operations (with OCR fallback)"""

#     def __init__(self, ocr_lang: str = _OCR_DEFAULT_LANG, ocr_dpi: int = _OCR_DPI):
#         self.text_splitter = RecursiveCharacterTextSplitter(
#             chunk_size=CHUNK_SIZE,
#             chunk_overlap=CHUNK_OVERLAP,
#         )
#         self.ocr_lang = ocr_lang
#         self.ocr_dpi = ocr_dpi

#     @staticmethod
#     def clean_text(text: str) -> str:
#         """Clean text to handle encoding/null-char issues"""
#         if not text:
#             return ""
#         # strip nulls and weird control chars, keep it simple & fast
#         text = text.replace("\x00", "")
#         return text.encode("utf-8", "ignore").decode("utf-8")

#     # ---------- Internal helpers ----------

#     def _ocr_pdf_pages(self, file_path: str, page_indexes: Optional[Iterable[int]] = None) -> List[Document]:
#         """
#         OCR specific pages from a PDF using PyMuPDF + Tesseract.
#         Returns a list of Document(page_content, metadata={source,page_number,ocr=True})
#         """
#         try:
#             import fitz  # PyMuPDF
#             from PIL import Image
#             import pytesseract
#         except Exception as e:
#             # If OCR stack isn't available, return empty → caller will keep original text
#             print(f"[OCR disabled] Missing dependency: {e}")
#             return []

#         docs: List[Document] = []
#         with fitz.open(file_path) as pdf:
#             indexes = list(page_indexes) if page_indexes is not None else list(range(len(pdf)))
#             # safety: bound indices
#             indexes = [i for i in indexes if 0 <= i < len(pdf)]

#             for i in indexes:
#                 page = pdf[i]
#                 # Rasterize page
#                 zoom = self.ocr_dpi / 72.0
#                 mat = fitz.Matrix(zoom, zoom)
#                 pix = page.get_pixmap(matrix=mat, alpha=False)
#                 img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

#                 # OCR
#                 text = pytesseract.image_to_string(img, lang=self.ocr_lang)
#                 text = self.clean_text(text)
#                 if text.strip():
#                     docs.append(
#                         Document(
#                             page_content=text,
#                             metadata={"source": file_path, "page_number": i + 1, "ocr": True},
#                         )
#                     )
#         return docs

#     def _load_pdf_with_ocr_fallback(self, file_path: str) -> List[Document]:
#         """
#         Load PDF pages via PyPDFLoader; OCR only those pages that came back too short.
#         """
#         base_docs = PyPDFLoader(file_path).load()  # usually returns one Document per page
#         if not base_docs:
#             # fully scanned? try OCR all pages
#             return self._ocr_pdf_pages(file_path)

#         # sanitize + normalize metadata
#         page_texts = []
#         pages_to_ocr = []
#         for i, d in enumerate(base_docs):
#             # clean text
#             d.page_content = self.clean_text(d.page_content or "")
#             # normalize page number metadata
#             # PyPDFLoader puts 'page' (0-based) in metadata; we also add 1-based 'page_number'
#             page_num = (d.metadata.get("page") or i) + 1
#             d.metadata = {**d.metadata, "source": file_path, "page_number": page_num, "ocr": False}

#             page_texts.append(d.page_content)
#             if len(d.page_content.strip()) < _MIN_TEXT_PER_PAGE_CHARS:
#                 pages_to_ocr.append(i)  # 0-based index for this page

#         if not pages_to_ocr:
#             return base_docs  # all good, no OCR needed

#         # OCR only the weak pages
#         ocr_docs = self._ocr_pdf_pages(file_path, page_indexes=pages_to_ocr)
#         if not ocr_docs:
#             # OCR unavailable/failed: return original docs
#             return base_docs

#         # Merge: replace weak pages with their OCR text (by page_number)
#         ocr_map = {d.metadata["page_number"]: d for d in ocr_docs}
#         merged: List[Document] = []
#         for d in base_docs:
#             pn = d.metadata.get("page_number")
#             merged.append(ocr_map.get(pn, d))
#         return merged

#     # ---------- Public API ----------

#     def load_and_process_files(self, file_paths: List[str]):
#         """Optimized file loading and processing with OCR fallback for PDFs"""
#         if not file_paths or not any(file_paths):
#             return None

#         all_docs: List[Document] = []
#         for file_path in file_paths:
#             file_path = (file_path or "").strip()
#             if not file_path:
#                 continue

#             try:
#                 if file_path.lower().endswith(".pdf"):
#                     documents = self._load_pdf_with_ocr_fallback(file_path)
#                 elif file_path.lower().endswith(".docx"):
#                     loader = Docx2txtLoader(file_path)
#                     documents = loader.load()
#                 elif file_path.lower().endswith(".txt"):
#                     loader = TextLoader(file_path)
#                     documents = loader.load()
#                 else:
#                     # unsupported extension: skip silently (consistent with your original code)
#                     continue

#                 # sanitize content for non-PDF loaders as well
#                 for doc in documents:
#                     doc.page_content = self.clean_text(doc.page_content)
#                     # ensure minimal metadata consistency
#                     if "source" not in doc.metadata:
#                         doc.metadata["source"] = file_path
#                     if "page_number" not in doc.metadata:
#                         # treat non-paged docs as page 1
#                         doc.metadata["page_number"] = doc.metadata.get("page", 0) + 1
#                     if "ocr" not in doc.metadata:
#                         doc.metadata["ocr"] = False

#                 all_docs.extend(documents)
#             except Exception as e:
#                 # match original behavior: skip failed files, but log once
#                 print(f"[load warning] Skipped '{file_path}': {e}")
#                 continue

#         if not all_docs:
#             return None

#         # Chunk
#         splits = self.text_splitter.split_documents(all_docs)
#         return splits


#!/usr/bin/env python3
"""
Document processing functionality for PPT Generator
- Adds OCR fallback for scanned/low-text PDFs (PyMuPDF + PIL + pytesseract)
- Enhanced with document intelligence (Phase B: Capability Detection, Phase D: Section Summaries)
- Keeps previous API and behavior intact
"""
import re
import json
from typing import List, Optional, Iterable, Dict, Set
from collections import defaultdict
from langchain_community.document_loaders import PyPDFLoader, TextLoader, Docx2txtLoader
from langchain_ollama import ChatOllama

# Prefer the modern splitter; fall back if not installed
try:
    from langchain_text_splitters import RecursiveCharacterTextSplitter
except Exception:
    from langchain.text_splitter import RecursiveCharacterTextSplitter

from langchain_core.documents import Document
from .config import CHUNK_SIZE, CHUNK_OVERLAP, OLLAMA_BASE_URL
from .models import ChunkCapabilities, ChunkInfo, SectionSummary, summarize_capabilities, DocumentIndex
from .slide_planner import parse_llm_json

# ---------- Tunables ----------
_MIN_TEXT_PER_PAGE_CHARS = 40           # if a page has less chars than this → OCR that page
_OCR_DEFAULT_LANG = "eng"               # Tesseract language; extend if you need multilingual OCR
_OCR_DPI = 200                          # rasterization DPI (balance speed/accuracy)
# --------------------------------


class DocumentProcessor:
    """Handles all document loading and processing operations (with OCR fallback)"""

    def __init__(self, ocr_lang: str = _OCR_DEFAULT_LANG, ocr_dpi: int = _OCR_DPI):
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=CHUNK_SIZE,
            chunk_overlap=CHUNK_OVERLAP,
        )
        self.ocr_lang = ocr_lang
        self.ocr_dpi = ocr_dpi

    @staticmethod
    def clean_text(text: str) -> str:
        """Clean text to handle encoding/null-char issues"""
        if not text:
            return ""
        # strip nulls and weird control chars, keep it simple & fast
        text = text.replace("\x00", "")
        return text.encode("utf-8", "ignore").decode("utf-8")

    # ---------- Internal helpers ----------

    def _ocr_pdf_pages(self, file_path: str, page_indexes: Optional[Iterable[int]] = None) -> List[Document]:
        """
        OCR specific pages from a PDF using PyMuPDF + Tesseract.
        Returns a list of Document(page_content, metadata={source,page_number,ocr=True})
        """
        try:
            import fitz  # PyMuPDF
            from PIL import Image
            import pytesseract
        except Exception as e:
            # If OCR stack isn't available, return empty → caller will keep original text
            print(f"[OCR disabled] Missing dependency: {e}")
            return []

        docs: List[Document] = []
        with fitz.open(file_path) as pdf:
            indexes = list(page_indexes) if page_indexes is not None else list(range(len(pdf)))
            # safety: bound indices
            indexes = [i for i in indexes if 0 <= i < len(pdf)]

            for i in indexes:
                page = pdf[i]
                # Rasterize page
                zoom = self.ocr_dpi / 72.0
                mat = fitz.Matrix(zoom, zoom)
                pix = page.get_pixmap(matrix=mat, alpha=False)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

                # OCR
                text = pytesseract.image_to_string(img, lang=self.ocr_lang)
                text = self.clean_text(text)
                if text.strip():
                    docs.append(
                        Document(
                            page_content=text,
                            metadata={"source": file_path, "page_number": i + 1, "ocr": True},
                        )
                    )
        return docs

    def _load_pdf_with_ocr_fallback(self, file_path: str) -> List[Document]:
        """
        Load PDF pages via PyPDFLoader; OCR only those pages that came back too short.
        """
        base_docs = PyPDFLoader(file_path).load()  # usually returns one Document per page
        if not base_docs:
            # fully scanned? try OCR all pages
            return self._ocr_pdf_pages(file_path)

        # sanitize + normalize metadata
        page_texts = []
        pages_to_ocr = []
        for i, d in enumerate(base_docs):
            # clean text
            d.page_content = self.clean_text(d.page_content or "")
            # normalize page number metadata
            # PyPDFLoader puts 'page' (0-based) in metadata; we also add 1-based 'page_number'
            page_num = (d.metadata.get("page") or i) + 1
            d.metadata = {**d.metadata, "source": file_path, "page_number": page_num, "ocr": False}

            page_texts.append(d.page_content)
            if len(d.page_content.strip()) < _MIN_TEXT_PER_PAGE_CHARS:
                pages_to_ocr.append(i)  # 0-based index for this page

        if not pages_to_ocr:
            return base_docs  # all good, no OCR needed

        # OCR only the weak pages
        ocr_docs = self._ocr_pdf_pages(file_path, page_indexes=pages_to_ocr)
        if not ocr_docs:
            # OCR unavailable/failed: return original docs
            return base_docs

        # Merge: replace weak pages with their OCR text (by page_number)
        ocr_map = {d.metadata["page_number"]: d for d in ocr_docs}
        merged: List[Document] = []
        for d in base_docs:
            pn = d.metadata.get("page_number")
            merged.append(ocr_map.get(pn, d))
        return merged

    # ---------- Public API ----------

    def load_and_process_files(self, file_paths: List[str]):
        """Optimized file loading and processing with OCR fallback for PDFs"""
        if not file_paths or not any(file_paths):
            return None

        all_docs: List[Document] = []
        for file_path in file_paths:
            file_path = (file_path or "").strip()
            if not file_path:
                continue

            try:
                if file_path.lower().endswith(".pdf"):
                    documents = self._load_pdf_with_ocr_fallback(file_path)
                elif file_path.lower().endswith(".docx"):
                    loader = Docx2txtLoader(file_path)
                    documents = loader.load()
                elif file_path.lower().endswith(".txt"):
                    loader = TextLoader(file_path)
                    documents = loader.load()
                else:
                    # unsupported extension: skip silently (consistent with your original code)
                    continue

                # sanitize content for non-PDF loaders as well
                for doc in documents:
                    doc.page_content = self.clean_text(doc.page_content)
                    # ensure minimal metadata consistency
                    if "source" not in doc.metadata:
                        doc.metadata["source"] = file_path
                    if "page_number" not in doc.metadata:
                        # treat non-paged docs as page 1
                        doc.metadata["page_number"] = doc.metadata.get("page", 0) + 1
                    if "ocr" not in doc.metadata:
                        doc.metadata["ocr"] = False

                all_docs.extend(documents)
            except Exception as e:
                # match original behavior: skip failed files, but log once
                print(f"[load warning] Skipped '{file_path}': {e}")
                continue

        if not all_docs:
            return None

        # Chunk
        splits = self.text_splitter.split_documents(all_docs)
        return splits

    # =============================================================================
    # PHASE B: CAPABILITY DETECTION (Document Intelligence)
    # =============================================================================

    @staticmethod
    def detect_capabilities(text: str) -> ChunkCapabilities:
        """
        Deterministic capability detection using regex patterns.

        Fast, offline detection of content types in document chunks.
        Enables intelligent retrieval filtering and slide gating.

        Args:
            text: Chunk text content

        Returns:
            ChunkCapabilities with detected boolean flags
        """
        t = text.lower()

        return ChunkCapabilities(
            # Short chunks likely introduce concepts (< 120 words)
            introduces_concepts=(len(text.split()) < 120),

            # Definitions: "means", "defined as", "refers to"
            defines_terms=bool(re.search(r'\b(means|defined as|refers to|is defined|definition of)\b', t)),

            # Processes: "step", "procedure", "process", "workflow"
            describes_process=bool(re.search(r'\b(step|procedure|process|workflow|method|approach)\b', t)),

            # Comparisons: "vs", "versus", "whereas", "compared to"
            compares_entities=bool(re.search(r'\b(vs|versus|whereas|compared to|in contrast|difference between)\b', t)),

            # Temporal: dates with event context (PHASE F FIX)
            contains_temporal_info=DocumentProcessor._has_temporal_event_sequence(text),

            # Rules/Constraints: "shall", "must", "required", "prohibited"
            contains_rules_or_constraints=bool(re.search(r'\b(shall|must|required|prohibited|mandatory|forbidden)\b', t)),

            # Examples: "for example", "e.g.", "illustration"
            contains_examples=bool(re.search(r'\b(for example|e\.g\.|illustration|such as|instance)\b', t)),

            # Data/Metrics: percentages, numbers
            contains_data_or_metrics=bool(re.search(r'\b\d+%|\b\d+\.\d+\b|\b\d{1,3}(,\d{3})*\b', t))
        )

    @staticmethod
    def _has_temporal_event_sequence(text: str) -> bool:
        """
        Detect actual timeline events (not just year mentions).

        PHASE F FIX: Require event context + temporal marker to prevent
        over-detection of temporal content. Matches "Income Tax Act 2025" → FALSE,
        but "enacted in 2025" → TRUE.

        Args:
            text: Chunk text content

        Returns:
            True if text contains actual temporal event sequences
        """
        t = text.lower()

        # Event verbs indicating temporal events
        event_verbs = r'\b(occurred|happened|scheduled|planned|effective|started|ended|completed|began|launched|established|introduced|implemented|enacted|adopted|replaced|amended|founded|initiated|released|published|passed|created|formed|changed|revised|updated)\b'

        # Temporal markers
        temporal_markers = r'\b(19\d{2}|20\d{2}|january|february|march|april|may|june|july|august|september|october|november|december)\b'

        # Time sequence patterns (e.g., "from 1961 to 2025")
        time_sequence = r'\b(from|between)\s+\d{4}\s+(to|and|through|until)\s+\d{4}\b'

        # Require BOTH event verb AND temporal marker, OR time sequence
        has_event = bool(re.search(event_verbs, t))
        has_temporal = bool(re.search(temporal_markers, t))
        has_sequence = bool(re.search(time_sequence, t))

        return (has_event and has_temporal) or has_sequence

    @staticmethod
    def group_chunks_by_section(chunks: List[ChunkInfo]) -> Dict[str, List[ChunkInfo]]:
        """
        Group chunks by section_id for downstream processing.

        Args:
            chunks: List of ChunkInfo objects

        Returns:
            Dict mapping section_id → List[ChunkInfo]
        """
        grouped = defaultdict(list)
        for c in chunks:
            grouped[c.section_id].append(c)

        print(f"\n[SECTION GROUPING] {len(grouped)} sections from {len(chunks)} chunks")
        for section_id, section_chunks in sorted(grouped.items()):
            print(f"  - {section_id}: {len(section_chunks)} chunks")

        return dict(grouped)

    def create_chunk_infos(self, splits: List[Document]) -> List[ChunkInfo]:
        """
        Convert raw document splits to ChunkInfo objects with capabilities.

        Phase B enhancement: Wraps chunks with intelligence for targeted retrieval.

        Args:
            splits: Raw document chunks from text_splitter

        Returns:
            List of ChunkInfo objects with capabilities
        """
        chunk_infos = []

        print(f"\n[CAPABILITY DETECTION] Analyzing {len(splits)} chunks...")

        # Phase C: Assign semantic sections (with page-based fallback)
        section_ids = self.assign_sections(splits)

        for i, split in enumerate(splits):
            # Extract metadata
            page_number = split.metadata.get('page_number', 1)

            # Use semantic section from Phase C
            section_id = section_ids[i]

            # Generate chunk ID
            chunk_id = f"{page_number}-{i}"

            # Detect capabilities
            capabilities = self.detect_capabilities(split.page_content)

            # Create ChunkInfo
            chunk_info = ChunkInfo(
                chunk_id=chunk_id,
                page=page_number,
                section_id=section_id,
                text=split.page_content,
                capabilities=capabilities
            )

            chunk_infos.append(chunk_info)

        # Summarize capabilities
        caps_summary = summarize_capabilities(chunk_infos)
        print(f"[CAPABILITY DETECTION] ✓ Completed:")
        print(f"  - Total chunks: {len(chunk_infos)}")
        print(f"  - Defines terms: {caps_summary['defines_terms']} chunks")
        print(f"  - Compares entities: {caps_summary['compares_entities']} chunks")
        print(f"  - Temporal info: {caps_summary['contains_temporal_info']} chunks")
        print(f"  - Rules/constraints: {caps_summary['contains_rules_or_constraints']} chunks")
        print(f"  - Processes: {caps_summary['describes_process']} chunks")
        print(f"  - Examples: {caps_summary['contains_examples']} chunks")
        print(f"  - Data/metrics: {caps_summary['contains_data_or_metrics']} chunks")

        return chunk_infos

    # =========================================================================
    # Phase C: Semantic Section Detection
    # =========================================================================

    @staticmethod
    def detect_section_boundary(text: str) -> Optional[str]:
        """
        Detect if text represents a section header/boundary.

        Uses heuristics:
        - Short text (< 100 chars)
        - Starts with number (1., 1.1, etc.)
        - All uppercase
        - Contains keywords (Chapter, Section, Part)

        Args:
            text: Text to analyze

        Returns:
            Section title if detected, None otherwise
        """
        text_stripped = text.strip()

        # Must be short to be a header
        if len(text_stripped) > 100:
            return None

        # Pattern 1: Numbered sections (1., 1.1, I., etc.)
        numbered_pattern = r'^\s*(\d+\.|\d+\.\d+\.?|[IVX]+\.)\s+(.+)'
        match = re.match(numbered_pattern, text_stripped)
        if match:
            return text_stripped  # Return full header

        # Pattern 2: ALL UPPERCASE (at least 5 chars)
        if text_stripped.isupper() and len(text_stripped) >= 5:
            return text_stripped

        # Pattern 3: Explicit keywords
        header_keywords = ['chapter', 'section', 'part', 'appendix', 'introduction', 'conclusion']
        text_lower = text_stripped.lower()
        if any(text_lower.startswith(kw) for kw in header_keywords):
            return text_stripped

        return None

    def assign_sections(self, splits: List[Document]) -> List[str]:
        """
        Assign section IDs to document splits using semantic detection.

        Returns list of section_ids parallel to splits.
        If no sections detected, falls back to page-based sections.

        Args:
            splits: Document chunks

        Returns:
            List of section_ids (same length as splits)
        """
        section_ids = []
        current_section = "section_0_introduction"
        section_counter = 0
        detected_sections = []

        for i, split in enumerate(splits):
            text = split.page_content.strip()

            # Check if this chunk is a section header
            section_title = self.detect_section_boundary(text)

            if section_title:
                section_counter += 1
                # Create clean section ID from title
                clean_title = re.sub(r'[^a-zA-Z0-9\s]', '', section_title.lower())
                clean_title = '_'.join(clean_title.split()[:5])  # Max 5 words
                current_section = f"section_{section_counter}_{clean_title}"
                detected_sections.append((section_counter, section_title))

            section_ids.append(current_section)

        # Fallback to page-based if no sections detected
        if len(detected_sections) == 0:
            print(f"[SECTION DETECTION] No semantic sections found, using page-based fallback")
            section_ids = [f"page_{split.metadata.get('page_number', 1)}" for split in splits]
        else:
            print(f"[SECTION DETECTION] ✓ Detected {len(detected_sections)} semantic sections:")
            for num, title in detected_sections[:5]:  # Show first 5
                print(f"  - Section {num}: {title[:60]}...")
            if len(detected_sections) > 5:
                print(f"  ... and {len(detected_sections) - 5} more")

        return section_ids

    # =========================================================================
    # Phase D: Section Summaries with LLM
    # =========================================================================

    def create_section_summaries(
        self,
        grouped_chunks: Dict[str, List[ChunkInfo]],
        topic: str = ""
    ) -> List[SectionSummary]:
        """
        Generate section-level summaries using LLM.

        Phase D: Creates structured summaries for each section with:
        - 3-5 bullet points capturing main ideas
        - Aggregated capabilities from all chunks
        - Max context guard (Fix #2)

        Args:
            grouped_chunks: Dict mapping section_id → list of ChunkInfo
            topic: Optional topic for focused summarization

        Returns:
            List of SectionSummary objects
        """
        print(f"\n[SECTION SUMMARIES] Generating summaries for {len(grouped_chunks)} sections...")

        # Initialize LLM (same model as document_understanding.py)
        llm = ChatOllama(
            model="gpt-oss:20b",
            base_url=OLLAMA_BASE_URL,
            temperature=0,
            format="json"
        )

        summaries = []

        for section_id, chunks in grouped_chunks.items():
            # Extract section title (from section_id or first chunk)
            section_title = self._extract_section_title(section_id, chunks)

            # Aggregate capabilities (all unique capabilities in section)
            capabilities_present = self._aggregate_capabilities(chunks)

            # FIX #2: Max context guard - select important chunks
            selected_chunks = self._select_chunks_for_summary(chunks, max_chars=3000)
            context = "\n\n".join(c.text for c in selected_chunks)

            # Truncate if still too large (safety)
            if len(context) > 3000:
                context = context[:3000]
                print(f"  [WARN] Section {section_id} truncated to 3000 chars (was {len(''.join(c.text for c in chunks))} chars)")

            # Generate summary with LLM
            try:
                summary_bullets = self._generate_summary_with_llm(
                    llm, section_title, context, topic
                )
            except Exception as e:
                print(f"  [ERROR] Summary generation failed for {section_id}: {e}")
                summary_bullets = [f"Section: {section_title}"]  # Fallback

            # Create SectionSummary
            summary = SectionSummary(
                section_id=section_id,
                title=section_title,
                summary=summary_bullets,
                capabilities_present=capabilities_present
            )
            summaries.append(summary)

        print(f"[SECTION SUMMARIES] ✓ Generated {len(summaries)} summaries")
        return summaries

    @staticmethod
    def _extract_section_title(section_id: str, chunks: List[ChunkInfo]) -> str:
        """Extract human-readable title from section_id or first chunk."""
        # If section_id is semantic (e.g., "section_1_introduction"), extract title
        if section_id.startswith("section_"):
            parts = section_id.split("_", 2)
            if len(parts) >= 3:
                return parts[2].replace("_", " ").title()

        # Fallback: use page-based or first chunk preview
        if section_id.startswith("page_"):
            return f"Page {section_id.split('_')[1]}"

        # Last resort: first 50 chars of first chunk
        if chunks:
            return chunks[0].text[:50].strip() + "..."

        return section_id

    @staticmethod
    def _aggregate_capabilities(chunks: List[ChunkInfo]) -> Set[str]:
        """Aggregate all capabilities present in section."""
        capabilities = set()

        for chunk in chunks:
            caps = chunk.capabilities
            if caps.introduces_concepts:
                capabilities.add("introduces_concepts")
            if caps.defines_terms:
                capabilities.add("defines_terms")
            if caps.describes_process:
                capabilities.add("describes_process")
            if caps.compares_entities:
                capabilities.add("compares_entities")
            if caps.contains_temporal_info:
                capabilities.add("contains_temporal_info")
            if caps.contains_rules_or_constraints:
                capabilities.add("contains_rules_or_constraints")
            if caps.contains_examples:
                capabilities.add("contains_examples")
            if caps.contains_data_or_metrics:
                capabilities.add("contains_data_or_metrics")

        return capabilities

    @staticmethod
    def _normalize_title(raw_title: str, topic: str, page_num: int) -> Optional[str]:
        """
        Clean and validate extracted section title.

        PHASE G FIX: 8-step pipeline to convert raw fragments into professional titles.
        Removes bullets (➢, •), fragments, validates length and completeness.

        Args:
            raw_title: Raw title text extracted from document
            topic: Presentation topic (for fallback context)
            page_num: Page number (for fallback)

        Returns:
            Cleaned title string, or None if validation fails
        """
        if not raw_title:
            return None

        # Step 1: Remove leading bullets/symbols
        title = re.sub(r'^[•➢▪▸■◆●○\-\*\+›»]+\s*', '', raw_title)

        # Step 2: Remove orphaned conjunctions/prepositions at start
        # Handle both "sections " and "sections," patterns
        title = re.sub(r'^(and|or|but|in|on|at|to|from|with|which|that|sections?|pages?)[,\s]+', '', title, flags=re.I)

        # Step 3: Remove trailing ellipsis/fragments
        title = re.sub(r'\.\.\.$', '', title).strip()

        # Step 4: Normalize whitespace
        title = re.sub(r'\s+', ' ', title)

        # Step 5: Capitalize first letter if lowercase
        if title and title[0].islower():
            title = title[0].upper() + title[1:]

        # Step 6: Validate length (30-80 chars after cleaning)
        if len(title) < 30 or len(title) > 80:
            return None

        # Step 7: Validate it's not a generic fallback pattern
        if re.match(r'^Page \d+ Content$', title):
            return None

        # Step 8: Check for sentence completeness (basic heuristic: at least 3 words)
        words = title.split()
        if len(words) < 3:
            return None

        # Step 8.5: Reject passive voice fragments without subject (have/has/had/been at start)
        if re.match(r'^(have|has|had|been)\s', title, flags=re.I):
            return None

        return title

    @staticmethod
    def _select_chunks_for_summary(chunks: List[ChunkInfo], max_chars: int = 3000) -> List[ChunkInfo]:
        """
        Select important chunks for summary (Fix #2: Max context guard).

        Strategy:
        - Prioritize chunks with high capability count
        - Include up to max_chars of text
        """
        # Score chunks by capability count
        def capability_count(chunk: ChunkInfo) -> int:
            caps = chunk.capabilities
            return sum([
                caps.introduces_concepts,
                caps.defines_terms,
                caps.describes_process,
                caps.compares_entities,
                caps.contains_temporal_info,
                caps.contains_rules_or_constraints,
                caps.contains_examples,
                caps.contains_data_or_metrics
            ])

        # Sort by capability count (descending)
        sorted_chunks = sorted(chunks, key=capability_count, reverse=True)

        # Select chunks up to max_chars
        selected = []
        current_chars = 0

        for chunk in sorted_chunks:
            if current_chars + len(chunk.text) <= max_chars:
                selected.append(chunk)
                current_chars += len(chunk.text)
            else:
                break

        # Always include at least one chunk
        if not selected and chunks:
            selected = [sorted_chunks[0]]

        return selected

    @staticmethod
    def _generate_summary_with_llm(
        llm: ChatOllama,
        section_title: str,
        context: str,
        topic: str
    ) -> List[str]:
        """Generate 3-5 bullet point summary using LLM."""
        topic_context = f" related to '{topic}'" if topic else ""

        prompt = f"""Summarize the following section{topic_context} in 3-5 concise bullet points.

Section Title: {section_title}

Content:
{context}

Return ONLY a JSON object with a "summary" key containing an array of 3-5 bullet points.
Each bullet point should be a concise statement (max 100 characters).

Example:
{{
  "summary": [
    "Defines key terms and concepts",
    "Explains the process workflow",
    "Provides regulatory constraints"
  ]
}}

JSON:"""

        response = llm.invoke(prompt)
        content = response.content.strip()

        # FIX #2: Use robust parse_llm_json with fallback (replaces manual JSON parsing)
        data = parse_llm_json(content, required_keys=['summary'])
        if data is None:
            print(f"[SECTION_SUMMARY] ✗ Failed to parse LLM response for '{section_title}'")
            return [f"Summary for {section_title}"]  # Graceful fallback (same as before)

        # Extract summary array
        if "summary" in data and isinstance(data["summary"], list):
            return data["summary"][:5]  # Max 5 bullets

        # Fallback (unchanged)
        return [f"Summary for {section_title}"]

    # =========================================================================
    # Phase D+: Lightweight Sections for FULL Strategy
    # =========================================================================

    def _create_lightweight_sections(
        self,
        chunks: List[ChunkInfo],
        topic: str
    ) -> List[SectionSummary]:
        """
        Create lightweight sections for FULL strategy (no LLM calls).

        Groups chunks by page and extracts titles from capability-rich chunks.
        Used when document is small enough (1-50 pages) to skip expensive LLM summaries.

        Phase A: Core fix for document-driven slide generation.
        FULL strategy was creating zero sections, causing generic slide titles.

        Args:
            chunks: List of ChunkInfo with capabilities
            topic: Presentation topic for context

        Returns:
            List of lightweight SectionSummary objects
        """
        from collections import defaultdict

        print(f"\n[LIGHTWEIGHT SECTIONS] Creating sections for FULL strategy ({len(chunks)} chunks)...")

        # Group chunks by page
        chunks_by_page = defaultdict(list)
        for chunk in chunks:
            chunks_by_page[chunk.page].append(chunk)

        sections = []

        for page_num in sorted(chunks_by_page.keys()):
            page_chunks = chunks_by_page[page_num]

            if not page_chunks:
                continue

            # Extract section title from first meaningful sentence of best chunk
            # Sort chunks by capability count
            sorted_chunks = sorted(
                page_chunks,
                key=lambda c: sum([
                    c.capabilities.introduces_concepts,
                    c.capabilities.defines_terms,
                    c.capabilities.describes_process,
                    c.capabilities.compares_entities,
                ]),
                reverse=True
            )

            # Extract title from highest-capability chunk
            # PHASE G: Use normalization pipeline to get clean titles
            title = None
            for chunk in sorted_chunks:
                sentences = chunk.text.split('.')
                for sent in sentences:
                    sent = sent.strip()
                    # Try to normalize before checking length (Phase G fix)
                    clean_title = DocumentProcessor._normalize_title(sent, topic, page_num)
                    if clean_title:  # Passed all 8 validation steps
                        title = clean_title
                        break
                if title:
                    break

            # Fallback title (Phase G: Better fallback using topic)
            if not title:
                title = f"{topic} - Page {page_num}" if topic else f"Page {page_num} Content"

            # Create summary bullets from first sentences of top chunks
            summary = []
            for chunk in sorted_chunks[:3]:  # Top 3 chunks per page
                first_sent = chunk.text.split('.')[0].strip()
                if first_sent and len(first_sent) > 20:
                    summary.append(first_sent)

            # Fallback: If no summaries found, use title as first bullet
            if not summary and title and title != f"Page {page_num} Content":
                summary.append(title)

            # Aggregate capabilities from all chunks in this page
            capabilities_present = self._aggregate_capabilities(page_chunks)

            # Create section
            section = SectionSummary(
                section_id=f"page_{page_num}",
                title=title,
                summary=summary,
                capabilities_present=capabilities_present
            )

            sections.append(section)

        print(f"[LIGHTWEIGHT SECTIONS] ✓ Created {len(sections)} sections")
        for i, section in enumerate(sections[:3], 1):
            print(f"  - Section {i}: {section.title[:50]}... ({len(section.summary)} bullets, {len(section.capabilities_present)} capabilities)")
        if len(sections) > 3:
            print(f"  ... and {len(sections) - 3} more")

        return sections

    # =========================================================================
    # Phase E: Semantic Index for Large Documents
    # =========================================================================

    def build_semantic_index(
        self,
        section_summaries: List[SectionSummary],
        topic: str = ""
    ) -> Dict[str, List[str]]:
        """
        Build global concept → section_id mapping for very large documents.

        Phase E: Creates semantic index for efficient concept-based retrieval.
        Used for SEMANTIC strategy (301+ pages).

        Includes Fix #3: JSON repair and empty fallback hardening.

        Args:
            section_summaries: List of SectionSummary objects
            topic: Optional topic for focused concept extraction

        Returns:
            Dict mapping concept → list of section_ids where concept appears
        """
        print(f"\n[SEMANTIC INDEX] Building index from {len(section_summaries)} sections...")

        # Initialize LLM
        llm = ChatOllama(
            model="gpt-oss:20b",
            base_url=OLLAMA_BASE_URL,
            temperature=0,
            format="json"
        )

        semantic_index: Dict[str, List[str]] = defaultdict(list)
        extraction_failures = 0

        for summary in section_summaries:
            # Extract key concepts from summary bullets
            try:
                concepts = self._extract_concepts_with_llm(
                    llm, summary.title, summary.summary, topic
                )
            except Exception as e:
                print(f"  [WARN] Concept extraction failed for {summary.section_id}: {e}")
                extraction_failures += 1
                # FIX #3: Empty fallback - use section title as concept
                concepts = [summary.title.lower()]

            # Map concepts to section_id
            for concept in concepts:
                if concept and len(concept) > 2:  # Ignore very short concepts
                    semantic_index[concept.lower()].append(summary.section_id)

        # Convert defaultdict to regular dict
        semantic_index = dict(semantic_index)

        print(f"[SEMANTIC INDEX] ✓ Built index:")
        print(f"  - Total concepts: {len(semantic_index)}")
        print(f"  - Extraction failures: {extraction_failures}/{len(section_summaries)}")

        # Show sample concepts
        sample_concepts = list(semantic_index.keys())[:5]
        if sample_concepts:
            print(f"  - Sample concepts: {', '.join(sample_concepts)}")

        return semantic_index

    @staticmethod
    def _extract_concepts_with_llm(
        llm: ChatOllama,
        section_title: str,
        summary_bullets: List[str],
        topic: str
    ) -> List[str]:
        """
        Extract 3-5 key concepts from section summary.

        Includes Fix #3: JSON repair for malformed responses.
        """
        topic_context = f" related to '{topic}'" if topic else ""
        summary_text = "\n".join(f"- {bullet}" for bullet in summary_bullets)

        prompt = f"""Extract 3-5 key concepts from this section summary{topic_context}.

Section Title: {section_title}

Summary:
{summary_text}

Return ONLY a JSON object with a "concepts" key containing an array of 3-5 short concepts/terms.
Each concept should be 1-3 words (e.g., "data privacy", "GDPR compliance", "encryption methods").

Example:
{{
  "concepts": ["data privacy", "GDPR compliance", "encryption methods"]
}}

JSON:"""

        response = llm.invoke(prompt)
        content = response.content.strip()

        # Clean JSON if needed
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        # FIX #3: JSON repair - try to fix common issues
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            print(f"    [JSON REPAIR] Attempting repair: {e}")
            # Try common fixes
            content = content.replace("'", '"')  # Single quotes
            content = content.strip().rstrip(",")  # Trailing comma
            try:
                data = json.loads(content)
                print(f"    [JSON REPAIR] ✓ Repaired successfully")
            except json.JSONDecodeError:
                # FIX #3: Empty fallback
                print(f"    [JSON REPAIR] ✗ Failed, using empty fallback")
                return []

        # Extract concepts array
        if "concepts" in data and isinstance(data["concepts"], list):
            return [c.strip() for c in data["concepts"][:5] if isinstance(c, str)]

        # FIX #3: Empty fallback
        return []

    # =========================================================================
    # Phase F: Strategy Router and DocumentIndex Assembly
    # =========================================================================

    def determine_context_strategy(self, page_count: int) -> str:
        """
        Determine context strategy based on document size.

        Strategy routing (Fix #7: Explicit AI-only):
        - AI_ONLY: 0 pages (no documents)
        - FULL: 1-50 pages (include all context)
        - SECTION: 51-150 pages (section-based retrieval)
        - HIERARCHICAL: 151-300 pages (section summaries + targeted chunks)
        - SEMANTIC: 301+ pages (concept-based retrieval via semantic index)

        Args:
            page_count: Total pages across all documents

        Returns:
            Strategy name
        """
        # FIX #7: Explicit AI-only routing
        if page_count == 0:
            strategy = "AI_ONLY"
        elif page_count <= 50:
            strategy = "FULL"
        elif page_count <= 150:
            strategy = "SECTION"
        elif page_count <= 300:
            strategy = "HIERARCHICAL"
        else:
            strategy = "SEMANTIC"

        # FIX #5: Structured downgrade logging
        print(f"\n[STRATEGY ROUTER] Determined strategy: {strategy}")
        print(f"  - Document pages: {page_count}")
        print(f"  - Rationale: {self._get_strategy_rationale(strategy, page_count)}")

        return strategy

    @staticmethod
    def _get_strategy_rationale(strategy: str, page_count: int) -> str:
        """Get human-readable rationale for strategy selection (Fix #5)."""
        rationales = {
            "AI_ONLY": "No documents provided - pure AI generation",
            "FULL": f"{page_count} pages - small enough for full context",
            "SECTION": f"{page_count} pages - use section-based retrieval",
            "HIERARCHICAL": f"{page_count} pages - use section summaries + chunks",
            "SEMANTIC": f"{page_count} pages - requires concept-based semantic index"
        }
        return rationales.get(strategy, "Unknown strategy")

    def assemble_document_index(
        self,
        chunks: List[ChunkInfo],
        page_count: int,
        topic: str = ""
    ) -> 'DocumentIndex':
        """
        Assemble complete DocumentIndex from chunks.

        Phase F: Orchestrates Phases C→E and assembles final DocumentIndex.

        Args:
            chunks: List of ChunkInfo objects (from create_chunk_infos)
            page_count: Total page count
            topic: Optional topic for focused processing

        Returns:
            DocumentIndex with sections, chunks, semantic_index, strategy, page_count
        """
        from .models import DocumentIndex

        print(f"\n[DOCUMENT INDEX] Assembling index for {page_count} pages...")

        # Determine strategy first (Fix #7: Explicit routing)
        strategy = self.determine_context_strategy(page_count)

        # FIX #7: AI-only shortcut - no processing needed
        if strategy == "AI_ONLY":
            print(f"[DOCUMENT INDEX] ✓ AI_ONLY mode - skipping section/semantic processing")
            return DocumentIndex(
                sections=[],
                chunks=[],
                semantic_index={},
                strategy="AI_ONLY",
                page_count=0
            )

        # Phase C: Group chunks by section (Fix #1: Explicit grouping)
        grouped_chunks = self.group_chunks_by_section(chunks)

        # Phase D: Generate section summaries (conditionally)
        if strategy in ["SECTION", "HIERARCHICAL", "SEMANTIC"]:
            # Deep section analysis with LLM
            section_summaries = self.create_section_summaries(grouped_chunks, topic)
        elif strategy == "FULL":
            # FULL: Create lightweight sections without LLM calls
            # FIX: Phase A - Document-driven architecture requires sections for FULL strategy
            section_summaries = self._create_lightweight_sections(chunks, topic)
            print(f"[DOCUMENT INDEX] Created {len(section_summaries)} lightweight sections for FULL strategy")
        else:
            # AI_ONLY: No sections needed
            section_summaries = []

        # Phase E: Build semantic index (only for SEMANTIC strategy)
        if strategy == "SEMANTIC":
            semantic_index = self.build_semantic_index(section_summaries, topic)
        else:
            print(f"[DOCUMENT INDEX] Skipping semantic index for {strategy} strategy")
            semantic_index = {}

        # Assemble final DocumentIndex
        doc_index = DocumentIndex(
            sections=section_summaries,
            chunks=chunks,
            semantic_index=semantic_index,
            strategy=strategy,
            page_count=page_count
        )

        print(f"[DOCUMENT INDEX] ✓ Assembly complete:")
        print(f"  - Strategy: {strategy}")
        print(f"  - Sections: {len(section_summaries)}")
        print(f"  - Chunks: {len(chunks)}")
        print(f"  - Semantic concepts: {len(semantic_index)}")

        return doc_index
