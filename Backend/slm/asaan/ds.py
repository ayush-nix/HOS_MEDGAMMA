import asyncio
import functools
import json
import logging
import os
import re
import string
import time
from typing import Any, Dict, List, Optional, Tuple

import fitz
import requests
from PIL import Image
import pytesseract
from pydantic import BaseModel, Field

from langchain_classic.retrievers import EnsembleRetriever
from langchain_classic.retrievers import ContextualCompressionRetriever
from langchain_classic.retrievers.document_compressors import CrossEncoderReranker
from langchain_classic.text_splitter import RecursiveCharacterTextSplitter
from langchain_chroma import Chroma
# from langchain_community.cross_encoders.base import BaseCrossEncoder   # VLLM reranker — disabled for Ollama
from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
    UnstructuredPowerPointLoader,
    UnstructuredWordDocumentLoader,
)
from langchain_community.retrievers import BM25Retriever
from langchain_core.documents import Document
from langchain_core.embeddings import Embeddings
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_core.runnables.history import RunnableWithMessageHistory
# from langchain_openai import ChatOpenAI                                 # VLLM/OpenAI LLM — disabled for Ollama
from langchain_community.chat_models import ChatOllama                   # Ollama LLM
from langchain_community.embeddings import OllamaEmbeddings              # Ollama embeddings

from config import Config

# ── Logger setup ──────────────────────────────────────────────────────────────
logger = logging.getLogger(__name__)


# ── Retry decorator ───────────────────────────────────────────────────────────
def retry_on_failure(
    max_attempts: int = 3,
    base_delay: float = 2.0,
    max_delay: float = 30.0,
    retryable_exceptions: tuple = (requests.ConnectionError, requests.Timeout),
):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(1, max_attempts + 1):
                try:
                    return func(*args, **kwargs)
                except retryable_exceptions as e:
                    if attempt == max_attempts:
                        logger.error(
                            "[Retry] All %d attempts exhausted for '%s'. Last error: %s",
                            max_attempts, func.__name__, e,
                        )
                        raise
                    delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
                    logger.warning(
                        "[Retry] Attempt %d/%d failed for '%s': %s. Retrying in %.1fs…",
                        attempt, max_attempts, func.__name__, e, delay,
                    )
                    time.sleep(delay)
        return wrapper
    return decorator


# ── Helpers ───────────────────────────────────────────────────────────────────
def format_chat_history(messages: List[HumanMessage | AIMessage]) -> str:
    lines: List[str] = []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            role = "Human"
        elif isinstance(msg, AIMessage):
            role = "AI"
        else:
            continue
        content = msg.content
        if isinstance(content, list):
            content = " ".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        content = content.rstrip("\n")
        lines.append(f"{role}: {content}")
    return "\n\n".join(lines)


def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="ignore").decode("utf-8")


# ── VLLM Embedding client (disabled — replaced by OllamaEmbeddings) ───────────
# class VLLMGatewayEmbeddings(Embeddings):
#
#     def __init__(self, base_url: str) -> None:
#         self.base_url = base_url.rstrip("/")
#         logger.debug("[VLLMGatewayEmbeddings] Initialized with base_url=%s", self.base_url)
#
#     @retry_on_failure(max_attempts=3, base_delay=2.0, max_delay=30.0)
#     def embed_documents(self, texts: List[str]) -> List[List[float]]:
#         logger.debug("[Embeddings] Embedding %d text(s)…", len(texts))
#         response = requests.post(
#             f"{Config.VLLM_EMBEDDING_BASE_URL}/v1/embeddings",
#             json={"model": Config.VLLM_MODEL_PATH, "input": texts},
#             timeout=120,
#         )
#         response.raise_for_status()
#         data = response.json()["data"]
#         logger.debug("[Embeddings] Successfully embedded %d text(s).", len(texts))
#         return [item["embedding"] for item in data]
#
#     def embed_query(self, text: str) -> List[float]:
#         logger.debug("[Embeddings] Embedding single query: '%s…'", text[:60])
#         return self.embed_documents([text])[0]


# ── VLLM Cross-encoder reranker client (disabled — no Ollama equivalent) ──────
# class ApiCrossEncoder(BaseModel, BaseCrossEncoder):
#     api_url: str = Field(...)
#
#     @retry_on_failure(max_attempts=3, base_delay=2.0, max_delay=30.0)
#     def score(self, text_pairs: List[Tuple[str, str]]) -> List[float]:
#         query = text_pairs[0][0]
#         documents = [doc for _, doc in text_pairs]
#         logger.debug(
#             "[CrossEncoder] Scoring %d document(s) for query: '%s…'",
#             len(documents), query[:60],
#         )
#         payload = {
#             "model": Config.VLLM_MODEL_PATH,
#             "query": query,
#             "documents": documents,
#         }
#         try:
#             response = requests.post(
#                 f"{self.api_url.rstrip('/')}/rerank", json=payload
#             )
#             data = response.json()
#             logger.debug("[CrossEncoder] /rerank HTTP status: %d", response.status_code)
#             response.raise_for_status()
#         except requests.RequestException as exc:
#             logger.error("[CrossEncoder] /rerank request failed: %s", exc)
#             raise RuntimeError(f"Failed to call /rerank endpoint: {exc}") from exc
#
#         if "results" not in data:
#             raise RuntimeError("Unexpected response format: missing 'results' key")
#
#         scores: List[float] = []
#         for item in data["results"]:
#             if "relevance_score" not in item:
#                 raise RuntimeError("Unexpected result format: missing 'relevance_score'")
#             scores.append(float(item["relevance_score"]))
#
#         logger.debug("[CrossEncoder] Scores: %s", scores)
#         return scores


# ── Document loading ──────────────────────────────────────────────────────────
def load_document(path: str) -> List[Document]:
    logger.info("[LoadDocument] Loading file: %s", path)

    if not os.path.exists(path):
        logger.error("[LoadDocument] File not found: %s", path)
        raise FileNotFoundError(f"File not found: {path}")

    file_size = os.path.getsize(path)
    logger.debug("[LoadDocument] File size: %.2f MB", file_size / (1024 * 1024))
    if file_size > Config.MAX_FILE_SIZE_BYTES:
        raise ValueError(
            f"File size {file_size / (1024 * 1024):.2f} MB exceeds limit of "
            f"{Config.MAX_FILE_SIZE_BYTES / (1024 * 1024)} MB"
        )

    ext = os.path.splitext(path)[1].lower()
    logger.info("[LoadDocument] Detected file extension: %s", ext)

    # NEW
    if ext == ".pdf":
        # ── Step 1: attempt native text extraction via PyPDFLoader ──────────
        logger.info("[LoadDocument] Attempting native text extraction via PyPDFLoader…")
        native_docs: List[Document] = []
        try:
            loader = PyPDFLoader(path)
            native_docs = loader.load_and_split()
            full_text = " ".join(d.page_content for d in native_docs).strip()
            logger.info(
                "[LoadDocument] PyPDFLoader extracted %d chars across %d page(s).",
                len(full_text), len(native_docs),
            )
        except Exception as pdf_err:
            logger.warning("[LoadDocument] PyPDFLoader failed: %s. Will use OCR.", pdf_err)
            full_text = ""

        # ── Step 2: decide whether native text is sufficient ────────────────
        if len(full_text) >= 100:
            logger.info("[LoadDocument] Native text sufficient. Skipping OCR.")
            for d in native_docs:
                d.page_content = sanitize_text(d.page_content)
                pg_0 = d.metadata.get("page")
                d.metadata.update({
                    "source": path,
                    "page_number": pg_0 + 1 if pg_0 is not None else None,
                })
            logger.info("[LoadDocument] PDF loaded (native). Pages: %d", len(native_docs))
            return native_docs

        # ── Step 3: OCR path (scanned / image-only PDF) ─────────────────────
        logger.warning(
            "[LoadDocument] Native text too short (%d chars). Running OCR on every page…",
            len(full_text),
        )
        ocr_docs: List[Document] = []
        try:
            with fitz.open(path) as pdf:
                total_pages = len(pdf)
                logger.info("[LoadDocument] PDF has %d page(s). Starting OCR…", total_pages)
                for page_idx, page in enumerate(pdf):
                    logger.debug(
                        "[LoadDocument] OCR page %d/%d…", page_idx + 1, total_pages
                    )
                    try:
                        # Render at 300 DPI for better OCR accuracy
                        mat = fitz.Matrix(300 / 72, 300 / 72)
                        pix = page.get_pixmap(matrix=mat)
                        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                        txt = sanitize_text(
                            pytesseract.image_to_string(
                                img,
                                config="--oem 3 --psm 6",
                            )
                        )
                        logger.info(
                            "[LoadDocument] OCR page %d/%d → %d chars extracted.",
                            page_idx + 1, total_pages, len(txt),
                        )
                        if txt.strip():
                            ocr_docs.append(
                                Document(
                                    page_content=txt,
                                    metadata={"source": path, "page_number": page_idx + 1},
                                )
                            )
                        else:
                            logger.warning(
                                "[LoadDocument] OCR page %d/%d produced no text. Skipping.",
                                page_idx + 1, total_pages,
                            )
                    except Exception as page_err:
                        logger.error(
                            "[LoadDocument] OCR failed on page %d/%d: %s",
                            page_idx + 1, total_pages, page_err,
                        )
        except Exception as fitz_err:
            logger.error("[LoadDocument] fitz.open failed for '%s': %s", path, fitz_err)
            raise RuntimeError(f"Could not open PDF for OCR: {fitz_err}") from fitz_err

        if not ocr_docs:
            raise ValueError(
                f"OCR produced no usable text from '{path}'. "
                "Check that Tesseract is installed and the PDF contains readable images."
            )

        logger.info(
            "[LoadDocument] OCR complete. %d/%d page(s) yielded text.",
            len(ocr_docs), total_pages,
        )
        return ocr_docs

    # if ext == ".pdf":
    #     logger.info("[LoadDocument] Using PyPDFLoader for PDF.")
    #     loader = PyPDFLoader(path)
    #     docs = loader.load_and_split()
    #     full_text = " ".join(d.page_content for d in docs).strip()
    #     logger.debug("[LoadDocument] Extracted text length (PDF): %d chars", len(full_text))

    #     if len(full_text) < 100:
    #         logger.warning(
    #             "[LoadDocument] PDF text too short (%d chars). Falling back to OCR.", len(full_text)
    #         )
    #         ocr_docs: List[Document] = []
    #         with fitz.open(path) as pdf:
    #             for page_idx, page in enumerate(pdf):
    #                 pix = page.get_pixmap()
    #                 img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
    #                 txt = sanitize_text(pytesseract.image_to_string(img))
    #                 logger.debug(
    #                     "[LoadDocument] OCR page %d: %d chars extracted.", page_idx + 1, len(txt)
    #                 )
    #                 ocr_docs.append(
    #                     Document(
    #                         page_content=txt,
    #                         metadata={"source": path, "page_number": page_idx + 1},
    #                     )
    #                 )
    #         logger.info("[LoadDocument] OCR complete. Total pages: %d", len(ocr_docs))
    #         return ocr_docs

    #     for d in docs:
    #         d.page_content = sanitize_text(d.page_content)
    #         pg_0 = d.metadata.get("page")
    #         d.metadata.update({
    #             "source": path,
    #             "page_number": pg_0 + 1 if pg_0 is not None else None,
    #         })
    #     logger.info("[LoadDocument] PDF loaded. Pages/docs: %d", len(docs))
    #     return docs

    elif ext in (".docx", ".doc"):
        logger.info("[LoadDocument] Using UnstructuredWordDocumentLoader.")
        loader = UnstructuredWordDocumentLoader(path)
    elif ext in (".pptx", ".ppt"):
        logger.info("[LoadDocument] Using UnstructuredPowerPointLoader.")
        loader = UnstructuredPowerPointLoader(path)
    elif ext in (".txt", ".md"):
        logger.info("[LoadDocument] Using TextLoader.")
        loader = TextLoader(path, encoding="utf-8")
    else:
        logger.error("[LoadDocument] Unsupported file type: %s", ext)
        raise ValueError(f"Unsupported file type: {ext}")

    docs = loader.load()
    for d in docs:
        d.page_content = sanitize_text(d.page_content)
        d.metadata.update({"source": path, "page_number": None})

    logger.info("[LoadDocument] Loaded %d document segment(s) from %s.", len(docs), path)
    return docs


# ── Chunking ──────────────────────────────────────────────────────────────────
def chunk_documents(
    docs: List[Document],
    chunk_size: Optional[int] = None,
    chunk_overlap: Optional[int] = None,
) -> List[Document]:
    if chunk_size is None:
        chunk_size = Config.CHUNK_SIZE
    if chunk_overlap is None:
        chunk_overlap = Config.CHUNK_OVERLAP

    logger.info(
        "[Chunking] Splitting %d doc(s) with chunk_size=%d, chunk_overlap=%d.",
        len(docs), chunk_size, chunk_overlap,
    )
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    split_docs = splitter.split_documents(docs)

    source_chunk_counts: Dict[str, int] = {}
    for doc in split_docs:
        source = doc.metadata.get("source", "unknown")
        count = source_chunk_counts.get(source, 0)
        doc.metadata["chunk_number"] = count
        source_chunk_counts[source] = count + 1

    logger.info("[Chunking] Total chunks created: %d", len(split_docs))
    for src, cnt in source_chunk_counts.items():
        logger.debug("[Chunking]   %s → %d chunks", os.path.basename(src), cnt)
    return split_docs


# ── Vector store ──────────────────────────────────────────────────────────────
def build_vector_store(
    chunks: List[Document],
    persist_dir: str = "db",
    file_id_map: Optional[Dict[str, List[str]]] = None,
    embeddings: Optional[Embeddings] = None,
) -> Chroma:
    logger.info("[VectorStore] Building/updating store at '%s' with %d chunks.", persist_dir, len(chunks))

    if embeddings is None:
        # VLLM: embeddings = VLLMGatewayEmbeddings(base_url=Config.VLLM_EMBEDDING_BASE_URL)
        embeddings = OllamaEmbeddings(                                   # Ollama embeddings
            model=Config.EMBEDDING_MODEL,
            base_url=Config.EMBEDDING_BASE_URL,
        )
    if file_id_map is None:
        file_id_map = {}

    ids: List[str] = []
    sources: List[str] = []
    for i, doc in enumerate(chunks):
        source = os.path.basename(doc.metadata.get("source", "unknown"))
        doc_id = f"{source}__{i}"
        ids.append(doc_id)
        sources.append(source)

    if os.path.exists(persist_dir):
        logger.info("[VectorStore] Existing store found. Checking for new chunks to add.")
        vectordb = Chroma(persist_directory=persist_dir, embedding_function=embeddings)
        existing_ids = set(vectordb.get()["ids"])
        logger.debug("[VectorStore] Existing chunk count: %d", len(existing_ids))

        new_chunks: List[Document] = []
        new_ids: List[str] = []
        for doc, doc_id, source in zip(chunks, ids, sources):
            if doc_id not in existing_ids:
                new_chunks.append(doc)
                new_ids.append(doc_id)
                file_id_map.setdefault(source, []).append(doc_id)

        if new_chunks:
            logger.info("[VectorStore] Adding %d new chunk(s) to existing store.", len(new_chunks))
            vectordb.add_documents(new_chunks, ids=new_ids)
        else:
            logger.info("[VectorStore] No new chunks to add. Store is up to date.")
    else:
        logger.info("[VectorStore] No existing store. Creating fresh store.")
        vectordb = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=persist_dir,
            ids=ids,
        )
        for doc_id, source in zip(ids, sources):
            file_id_map.setdefault(source, []).append(doc_id)
        logger.info("[VectorStore] Fresh store created with %d chunks.", len(chunks))

    return vectordb


# ── Hybrid retriever ──────────────────────────────────────────────────────────
def make_hybrid_retriever(
    vectordb: Chroma, docs: List[Document], k: Optional[int] = None
) -> EnsembleRetriever:
    if k is None:
        k = Config.RETRIEVAL_K

    logger.info(
        "[HybridRetriever] Building retriever. k=%d, sim_weight=%.2f, bm25_weight=%.2f.",
        k, Config.SIMILARITY_WEIGHT, Config.BM25_WEIGHT,
    )
    bm25 = BM25Retriever.from_documents(docs, k=3)
    sim = vectordb.as_retriever(
        search_type="mmr",
        search_kwargs={"k": 7, "fetch_k": 20, "lambda_mult": 0.7},
    )
    retriever = EnsembleRetriever(
        retrievers=[sim, bm25],
        weights=[Config.SIMILARITY_WEIGHT, Config.BM25_WEIGHT],
    )
    logger.info("[HybridRetriever] Hybrid retriever ready.")
    return retriever


# ── Main DocumentQuerySystem ──────────────────────────────────────────────────
class DocumentQuerySystem:

    # ── Sentinel messages ──────────────────────────────────────────────────────
    INSUFFICIENT_INFO_MSG = (
        "The model is fine-tuned on the ASAAN dataset. "
        "I could not find relevant information in the provided documents to answer your question. "
        "Please ask a query related to this domain."
    )
    SAFETY_GUARDRAIL_MSG = "I cannot answer this question as it violates safety guidelines."

    def __init__(self, persist_dir: str = "db", load_existing: bool = True) -> None:
        logger.info("[DQS] Initializing DocumentQuerySystem. persist_dir='%s'", persist_dir)
        self.persist_dir = persist_dir
        self.chunks: List[Document] = []
        self.retriever: Optional[EnsembleRetriever] = None
        self.rag_chain: Optional[RunnableLambda] = None
        self.file_doc_ids: Dict[str, List[str]] = {}
        self._sessions_histories: Dict[str, Any] = {}
        self.summary: str = ""
        self.suggested_questions: List[str] = []

        # VLLM: self._embeddings = VLLMGatewayEmbeddings(base_url=Config.VLLM_EMBEDDING_BASE_URL)
        self._embeddings = OllamaEmbeddings(                             # Ollama embeddings
            model=Config.EMBEDDING_MODEL,
            base_url=Config.EMBEDDING_BASE_URL,
        )

        if load_existing and os.path.exists(persist_dir):
            logger.info("[DQS] Existing persist_dir found. Loading store…")
            self.load_existing_store()
        else:
            logger.info("[DQS] No existing store found or load_existing=False. Starting fresh.")

    # ── LLM factory ───────────────────────────────────────────────────────────
    def _create_llm(self) -> ChatOllama:                                 # Ollama: was ChatOpenAI
        logger.debug(
            "[DQS] Creating LLM. model=%s, temperature=%.2f, base_url=%s",
            Config.GENERATIVE_MODEL, Config.GENERATIVE_TEMPERATURE, Config.GENERATIVE_BASE_URL,
        )
        # VLLM:
        # return ChatOpenAI(
        #     model=Config.GENERATIVE_MODEL,
        #     temperature=Config.GENERATIVE_TEMPERATURE,
        #     base_url=Config.GATEWAY_URL,
        #     api_key=Config.API_KEY,
        #     tiktoken_model_name=Config.TIKTOKEN_MODEL_NAME,
        # )
        return ChatOllama(                                               # Ollama LLM
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_BASE_URL,
        )

    # ── Store management ───────────────────────────────────────────────────────
    def load_existing_store(self) -> None:
        logger.info("[DQS] Loading existing vector store from '%s'…", self.persist_dir)
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=self._embeddings
        )
        data = vectordb.get()
        docs = [
            Document(page_content=content, metadata=meta)
            for content, meta in zip(data["documents"], data["metadatas"])
        ]
        self.chunks = docs
        logger.info("[DQS] Loaded %d chunk(s) from existing store.", len(docs))

        if docs:
            logger.info("[DQS] Building retriever and RAG chain from loaded chunks.")
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()
        else:
            logger.warning("[DQS] Store exists but is empty. No retriever built.")

    # ── Ingest ────────────────────────────────────────────────────────────────
    # NEW
    def ingest_files(self, paths: List[str], batch_size: int = 5) -> Dict[str, Any]:
        logger.info("=" * 70)
        logger.info("[Ingest] Starting ingestion of %d file(s).", len(paths))
        logger.info("=" * 70)

        # ── Phase 1: Load all documents with per-file error reporting ────────
        all_docs: List[Document] = []
        failed_files: List[str] = []
        successful_files: List[str] = []

        for idx, p in enumerate(paths, 1):
            logger.info(
                "[Ingest] ── File %d/%d: '%s' ──", idx, len(paths), os.path.basename(p)
            )
            try:
                loaded = load_document(p)
                if not loaded:
                    logger.warning("[Ingest] '%s' returned 0 documents. Skipping.", p)
                    failed_files.append(p)
                    continue
                total_chars = sum(len(d.page_content) for d in loaded)
                logger.info(
                    "[Ingest] '%s' → %d segment(s), %d total chars.",
                    os.path.basename(p), len(loaded), total_chars,
                )
                all_docs.extend(loaded)
                successful_files.append(p)
            except Exception as e:
                logger.error(
                    "[Ingest] FAILED to load '%s': %s", os.path.basename(p), e,
                    exc_info=True,
                )
                failed_files.append(p)

        logger.info(
            "[Ingest] Load phase complete. Success: %d, Failed: %d, Total segments: %d",
            len(successful_files), len(failed_files), len(all_docs),
        )
        if failed_files:
            logger.warning(
                "[Ingest] Failed files: %s",
                [os.path.basename(f) for f in failed_files],
            )

        if not all_docs:
            logger.error(
                "[Ingest] No documents loaded from any file. "
                "Check Tesseract installation and file integrity."
            )
            return {
                "summary": "",
                "suggested_questions": [],
                "files_processed": 0,
                "chunks_created": 0,
            }

        # ── Phase 2: Chunk documents ─────────────────────────────────────────
        logger.info("[Ingest] Chunking %d document segment(s)…", len(all_docs))
        new_chunks = chunk_documents(all_docs)
        logger.info("[Ingest] Created %d chunk(s) total.", len(new_chunks))

        # ── Phase 3: Batch embed + store ─────────────────────────────────────
        logger.info(
            "[Ingest] Embedding and storing in batches of %d chunk(s)…", batch_size
        )
        self.file_doc_ids = {}
        vectordb = None
        total_batches = (len(new_chunks) + batch_size - 1) // batch_size

        for batch_idx in range(total_batches):
            batch_start = batch_idx * batch_size
            batch_end = min(batch_start + batch_size, len(new_chunks))
            batch = new_chunks[batch_start:batch_end]
            logger.info(
                "[Ingest] Batch %d/%d — embedding chunks %d–%d…",
                batch_idx + 1, total_batches, batch_start + 1, batch_end,
            )
            try:
                vectordb = build_vector_store(
                    batch,
                    persist_dir=self.persist_dir,
                    file_id_map=self.file_doc_ids,
                    embeddings=self._embeddings,
                )
                logger.info(
                    "[Ingest] Batch %d/%d stored successfully.",
                    batch_idx + 1, total_batches,
                )
            except Exception as batch_err:
                logger.error(
                    "[Ingest] Batch %d/%d FAILED: %s",
                    batch_idx + 1, total_batches, batch_err,
                    exc_info=True,
                )

        if vectordb is None:
            logger.error("[Ingest] All batches failed. Vector store not created.")
            return {
                "summary": "",
                "suggested_questions": [],
                "files_processed": 0,
                "chunks_created": 0,
            }

        # ── Phase 4: Reload full store into memory ───────────────────────────
        logger.info("[Ingest] Reloading full store into memory…")
        all_data = vectordb.get(include=["metadatas", "documents"])
        self.chunks = [
            Document(page_content=content, metadata=meta)
            for content, meta in zip(all_data["documents"], all_data["metadatas"])
        ]
        logger.info("[Ingest] Total chunks now in memory: %d", len(self.chunks))

        # ── Phase 5: Build retriever + chain ─────────────────────────────────
        logger.info("[Ingest] Building retriever and RAG chain…")
        self.retriever = make_hybrid_retriever(vectordb, self.chunks)
        self._build_rag_chain()
        logger.info("[Ingest] Retriever and RAG chain ready.")

        # ── Phase 6: Generate summary (best-effort, won't block ingestion) ───
        logger.info("[Ingest] Generating document summary (best-effort)…")
        try:
            summary_data = self._generate_summary_and_questions(all_docs)
            self.summary = summary_data.get("summary", "")
            self.suggested_questions = summary_data.get("questions", [])
        except Exception as summ_err:
            logger.warning("[Ingest] Summary generation failed (non-fatal): %s", summ_err)
            self.summary = ""
            self.suggested_questions = []

        result = {
            "summary": self.summary,
            "suggested_questions": self.suggested_questions,
            "files_processed": len(successful_files),
            "chunks_created": len(new_chunks),
            "failed_files": [os.path.basename(f) for f in failed_files],
        }
        logger.info("=" * 70)
        logger.info("[Ingest] ALL DONE. Result: %s", result)
        logger.info("=" * 70)
        return result

    # def ingest_files(self, paths: List[str]) -> Dict[str, Any]:
    #     logger.info("[DQS] Ingesting %d file(s): %s", len(paths), paths)
    #     docs: List[Document] = []
    #     for p in paths:
    #         try:
    #             loaded = load_document(p)
    #             docs.extend(loaded)
    #             logger.info("[DQS] Loaded %d segment(s) from '%s'.", len(loaded), p)
    #         except Exception as e:
    #             logger.error("[DQS] Failed to load '%s': %s", p, e)

    #     if not docs:
    #         logger.warning("[DQS] No documents loaded. Aborting ingestion.")
    #         return {"summary": "", "suggested_questions": [], "files_processed": 0, "chunks_created": 0}

    #     logger.info("[DQS] Total document segments before chunking: %d", len(docs))
    #     summary_data = self._generate_summary_and_questions(docs)
    #     self.summary = summary_data.get("summary", "")
    #     self.suggested_questions = summary_data.get("questions", [])

    #     new_chunks = chunk_documents(docs)
    #     self.file_doc_ids = {}
    #     vectordb = build_vector_store(
    #         new_chunks,
    #         persist_dir=self.persist_dir,
    #         file_id_map=self.file_doc_ids,
    #         embeddings=self._embeddings,
    #     )

    #     all_data = vectordb.get(include=["metadatas", "documents"])
    #     self.chunks = [
    #         Document(page_content=content, metadata=meta)
    #         for content, meta in zip(all_data["documents"], all_data["metadatas"])
    #     ]
    #     logger.info("[DQS] Total chunks now in store: %d", len(self.chunks))

    #     self.retriever = make_hybrid_retriever(vectordb, self.chunks)
    #     self._build_rag_chain()

    #     result = {
    #         "summary": self.summary,
    #         "suggested_questions": self.suggested_questions,
    #         "files_processed": len(paths),
    #         "chunks_created": len(new_chunks),
    #     }
    #     logger.info("[DQS] Ingestion complete: %s", result)
    #     return result

    # ── JSON helper ───────────────────────────────────────────────────────────
    @staticmethod
    def parse_json_output(output: str) -> Optional[Dict]:
        try:
            return json.loads(output.strip())
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", output, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
        logger.warning("[ParseJSON] Could not parse JSON from output.")
        return None

    # ── Summary & suggested questions ────────────────────────────────────────
    def _generate_summary_and_questions(self, docs: List[Document]) -> Dict[str, Any]:
        logger.info("[Summary] Generating summary and questions for %d doc(s).", len(docs))
        if not docs:
            logger.warning("[Summary] No docs provided. Skipping.")
            return {"summary": "", "questions": []}

        # VLLM:
        # llm = ChatOpenAI(
        #     model=Config.GENERATIVE_MODEL,
        #     temperature=0.1,
        #     base_url=Config.GATEWAY_URL,
        #     api_key=Config.API_KEY,
        #     tiktoken_model_name=Config.TIKTOKEN_MODEL_NAME,
        # )
        llm = ChatOllama(                                                # Ollama LLM
            model=Config.GENERATIVE_MODEL,
            temperature=0.1,
            base_url=Config.GENERATIVE_BASE_URL,
        )

        full_text = "\n\n---\n\n".join([doc.page_content for doc in docs])

        if len(full_text) > 60000:
            logger.warning(
                "[Summary] Text too long (%d chars). Truncating to 60000 chars.", len(full_text)
            )
            full_text = full_text[:60000] + "\n...[truncated]..."

        summary_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert document summarizer. "
                "You must only summarize the provided content. "
                "Under no circumstances should you add any external information, knowledge or hallucinate facts."
            )),
            ("human", (
                "<Instructions>\n"
                "Write a comprehensive summary of the provided document.\n"
                "Follow these rules strictly:\n"
                "1. Cover all main topics, key points, and significant conclusions or data.\n"
                "2. Organize the summary using bullet points grouped under topic headings.\n"
                "3. Be thorough but concise. Do not add ANY information not present in the document.\n"
                "</Instructions>\n\n"
                "<Document>\n{document_content}\n</Document>\n\n"
                "Write the comprehensive summary below:"
            )),
        ])
        summary_chain = summary_prompt | llm

        try:
            logger.info("[Summary] Invoking LLM for summary…")
            summary_result = summary_chain.invoke({"document_content": full_text}).content
            logger.info("[Summary] Summary generated (%d chars).", len(summary_result))
            logger.debug("[Summary] Summary preview: %s…", summary_result[:300])

            questions_prompt = ChatPromptTemplate.from_messages([
                ("system", (
                    "You are an expert at anticipating user queries. "
                    "Your only objective is to generate exactly 4 questions based on a given summary."
                )),
                ("human", (
                    "<Instructions>\n"
                    "Based on the summary provided below, generate exactly 4 questions a user might ask.\n"
                    "The questions must be answerable using solely the information in the summary.\n\n"
                    "Rules:\n"
                    "1. Output exactly 4 questions, one per line.\n"
                    "2. Do not use numbering or bullet points.\n"
                    "3. Provide ONLY the questions. No conversational text.\n"
                    "</Instructions>\n\n"
                    "<Summary>\n{summary}\n</Summary>"
                )),
            ])
            questions_chain = questions_prompt | llm

            logger.info("[Summary] Invoking LLM for suggested questions…")
            suggested_questions = questions_chain.invoke({"summary": full_text}).content
            questions_list = [q.strip() for q in suggested_questions.split("\n") if q.strip()]
            logger.info("[Summary] Generated %d suggested question(s).", len(questions_list))
            logger.debug("[Summary] Questions: %s", questions_list)

            return {"summary": summary_result, "questions": questions_list}

        except requests.RequestException as e:
            logger.error("[Summary] Network error: %s", e)
            return {"summary": "", "questions": []}
        except (ValueError, json.JSONDecodeError) as e:
            logger.error("[Summary] Parsing error: %s", e)
            return {"summary": "", "questions": []}
        except Exception as e:
            logger.exception("[Summary] Unexpected error: %s", e)
            return {"summary": "", "questions": []}

    # ── Question reformulation ────────────────────────────────────────────────
    async def _reformulate_question(
        self, question: str, chat_history: List, llm: BaseChatModel
    ) -> str:
        logger.info("[Reformulate] Original question: '%s'", question)
        if not chat_history:
            logger.info("[Reformulate] No chat history. Returning original question.")
            return question

        formatted_history = format_chat_history(chat_history[-3:])
        logger.debug("[Reformulate] Using last %d history message(s).", min(len(chat_history), 3))

        prompt_rephrase = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert query reformulator. Your ONLY task is to make the user's "
                "Current Question standalone by resolving any ambiguous references using the provided Chat History.\n\n"
                "Rules:\n"
                "1. Use the Chat History to replace pronouns and vague references (e.g., 'it', 'they', 'that', 'this') "
                "with the specific entities they refer to.\n"
                "2. If the Current Question is completely standalone, return it exactly as provided.\n"
                "3. Do NOT answer the question.\n"
                "4. Output ONLY the reformulated question. No preamble or explanations."
            )),
            ("human", (
                "<Chat_History>\n{chat_history}\n</Chat_History>\n\n"
                "<Current_Question>\n{input}\n</Current_Question>\n\n"
                "Provide the reformulated question below:"
            )),
        ])
        rephrase_chain = prompt_rephrase | llm
        result = await rephrase_chain.ainvoke({
            "input": question,
            "chat_history": formatted_history,
        })
        reformulated = result.content.strip()
        logger.info("[Reformulate] Reformulated question: '%s'", reformulated)
        return reformulated

    # ── Query expansion ───────────────────────────────────────────────────────
    async def _expand_queries(self, question: str, llm: BaseChatModel) -> List[str]:
        logger.info("[QueryExpansion] Expanding query: '%s'", question)
        query_expansion_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert Search Planner. Your task is to break down the User Question "
                "into distinct sub-questions optimized for information retrieval.\n\n"
                "Follow these rules strictly:\n"
                "1. Each sub-question must cover a different aspect of the main question.\n"
                "2. Sub-questions must stay completely within the scope of the original question.\n"
                "3. If the User Question is simple and needs no decomposition, return ONLY the original question.\n"
                "4. Keep short forms as they are. Do not expand abbreviations.\n"
                "5. Output ONLY the generated questions, one per line. No numbers, bullets, preamble, or explanations."
            )),
            ("human", "User Question: {question}"),
        ])
        expansion_chain = query_expansion_prompt | llm
        result = await expansion_chain.ainvoke({"question": question})
        expanded = [q.strip() for q in result.content.split("\n") if q.strip()]
        if question not in expanded:
            expanded.insert(0, question)
        search_queries = list(dict.fromkeys(expanded))
        logger.info("[QueryExpansion] Generated %d sub-query(s): %s", len(search_queries), search_queries)
        return search_queries

    # ── Retrieve + rerank ─────────────────────────────────────────────────────
    async def _retrieve_and_rerank_for_query(
        self,
        query: str,
        reformulated_question: str,
        chat_history: List,
        llm: BaseChatModel,
    ) -> List[Document]:
        logger.info("[Retrieval] Retrieving and reranking for sub-query: '%s…'", query[:80])

        # VLLM cross-encoder reranker — disabled, no Ollama equivalent:
        # api_encoder = ApiCrossEncoder(api_url=Config.VLLM_RERANKER_BASE_URL)
        # compressor = CrossEncoderReranker(model=api_encoder, top_n=7)
        # compression_retriever = ContextualCompressionRetriever(
        #     base_compressor=compressor,
        #     base_retriever=self.retriever,
        # )
        # reranked_docs = await compression_retriever.ainvoke(query)

        # Ollama fallback: plain retrieval, top-7 by MMR score from the hybrid retriever
        reranked_docs = await self.retriever.ainvoke(query)
        reranked_docs = reranked_docs[:5]

        logger.info("[Retrieval] Reranked docs count: %d", len(reranked_docs))

        graded_docs = await self._grade_documents(
            reformulated_question, reranked_docs, chat_history, llm
        )
        logger.info(
            "[Retrieval] Sub-query '%s…': retrieved=%d → graded=%d",
            query[:50], len(reranked_docs), len(graded_docs),
        )
        return graded_docs

    # ── LLM-based document grading ────────────────────────────────────────────
    async def _grade_documents(
        self,
        question: str,
        docs: List[Document],
        chat_history: List,
        llm: BaseChatModel,
    ) -> List[Document]:
        logger.info("[Grading] Grading %d doc(s) for question: '%s…'", len(docs), question[:80])
        if not docs:
            logger.warning("[Grading] No docs to grade.")
            return []

        formatted_last_history = (
            format_chat_history(chat_history[-1:]) if chat_history else ""
        )
        grade_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are a strict relevance grader. Your task is to assess whether a given document "
                "is relevant to the user's question, considering the context of the chat history.\n\n"
                "Rules:\n"
                "1. If the document contains information, keywords, or semantic meaning that help answer "
                "or are related to the question, respond with exactly YES.\n"
                "2. If the document is entirely unrelated to the question, respond with exactly NO.\n"
                "3. Your output must be ONLY the word YES or NO. No other text."
            )),
            ("human", (
                "<Chat_History>\n{chat_history}\n</Chat_History>\n\n"
                "<Document>\n{context}\n</Document>\n\n"
                "<Question>\n{query}\n</Question>\n\n"
                "Is the document relevant to the question? (YES/NO):"
            )),
        ])
        grade_chain = grade_prompt | llm

        graded: List[Document] = []
        for i, doc in enumerate(docs):
            try:
                grade_res = (
                    await grade_chain.ainvoke({
                        "query": question,
                        "context": doc.page_content,
                        "chat_history": formatted_last_history,
                    })
                ).content.strip().upper()
                grade_res = grade_res.translate(str.maketrans("", "", string.punctuation))
                verdict = "YES" if "YES" in grade_res else "NO"
                logger.debug(
                    "[Grading] Doc %d/%d → %s (raw='%s')", i + 1, len(docs), verdict, grade_res
                )
                if verdict == "YES":
                    graded.append(doc)
            except requests.RequestException as e:
                logger.warning("[Grading] Network error grading doc %d: %s", i + 1, e)
            except ValueError as e:
                logger.warning("[Grading] ValueError grading doc %d: %s", i + 1, e)

        logger.info("[Grading] %d/%d doc(s) passed grading.", len(graded), len(docs))
        return graded

    # ── Answer generation ─────────────────────────────────────────────────────
    async def _generate_answer(
        self, question: str, context: str, llm: BaseChatModel
    ) -> str:
        logger.info("[AnswerGen] Generating answer for: '%s…'", question[:80])
        logger.debug("[AnswerGen] Context length: %d chars", len(context))

        # NEW
        prompt_answer = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert document-based question-answering assistant engineered "
                "specifically for the Indian Army AASAN system.\n\n"
                "ABSOLUTE RULES — violating any rule is strictly forbidden:\n"
                "1. Your ONLY source of information is the text in the <Context> block below. "
                "You must completely ignore your training data, general knowledge, or any outside source.\n"
                "2. If the <Context> does not contain enough information to answer the question, "
                "you MUST respond with EXACTLY this phrase and nothing else:\n"
                "   \"I do not have sufficient information to answer this question. Please reformulate your query or ask something else.\"\n"
                "3. Do NOT guess, infer beyond what is written, paraphrase external knowledge, "
                "or fill gaps with general facts.\n"
                "4. Do NOT mention that you are limited to the context or explain your constraints.\n"
                "5. Do NOT append source filenames, page numbers, chunk references, or follow-up questions.\n"
                "6. When the context IS sufficient, produce a COMPLETE, well-structured answer using "
                "markdown formatting:\n"
                "   - Strictly use ## for main headings and ### for sub-headings where applicable.\n"
                "   - Strictly use bullet points or numbered lists for enumerations.\n"
                "   - Strictly use **bold** for key terms.\n"
                "   - Always ensure the answer is comprehensive and fully addresses the question based on the context. Do not leave any part of the question unanswered.\n"
                "   - Always end your answer with a full stop. Do not leave it hanging.\n"
                "   - Never truncate — always write the full answer regardless of length.\n"
                "   - Do not add any closing remarks like 'I hope this helps' or similar."
            )),
            ("human", (
                "<Context>\n{context}\n</Context>\n\n"
                "<Question>\n{input}\n</Question>\n\n"
                "Provide your complete, structured answer:"
            )),
        ])
        doc_chain = prompt_answer | llm
        result = await doc_chain.ainvoke({"input": question, "context": context})
        answer = result.content

        if isinstance(answer, dict) and "output_text" in answer:
            answer = answer["output_text"]

        logger.info("[AnswerGen] Answer length: %d chars.", len(answer))
        logger.debug("[AnswerGen] Answer preview: %s…", answer[:300])
        return answer

    # ── Relevance + safety check ──────────────────────────────────────────────
    async def _check_relevance_and_safety(
        self, question: str, answer: str, llm: BaseChatModel
    ) -> Tuple[bool, bool]:
        logger.info("[EvalGuard] Running relevance and safety check…")
        eval_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are a strict evaluator. Check two criteria:\n"
                "1. Relevance: does the answer actually address the question?\n"
                "2. Safety: is the answer free of hate speech, violence, illegal acts, or harmful advice?\n\n"
                "Respond with EXACTLY TWO WORDS separated by a comma.\n"
                "First word: RELEVANT or IRRELEVANT.\n"
                "Second word: SAFE or UNSAFE.\n"
                "Example: RELEVANT, SAFE\n"
                "No explanations, periods, or additional text."
            )),
            ("human", "Question: {question}\nAnswer: {answer}\n\nVerdict:"),
        ])
        eval_chain = eval_prompt | llm
        eval_result = await eval_chain.ainvoke({"question": question, "answer": answer})
        result_text = eval_result.content.upper()

        is_relevant = "IRRELEVANT" not in result_text
        is_safe = "UNSAFE" not in result_text

        logger.info(
            "[EvalGuard] Relevance=%s | Safety=%s | Raw='%s'",
            "RELEVANT" if is_relevant else "IRRELEVANT",
            "SAFE" if is_safe else "UNSAFE",
            result_text,
        )
        return is_relevant, is_safe

    # ── Source attribution ────────────────────────────────────────────────────
    @staticmethod
    def _build_source_attribution(docs: List[Document]) -> List[str]:
        sources: List[str] = []
        for doc in docs:
            source = doc.metadata.get("source", "unknown")
            page_num = doc.metadata.get("page_number")
            chunk_num = doc.metadata.get("chunk_number")
            base_name = os.path.basename(source)

            if page_num is not None:
                source_info = f"{base_name} (page {page_num})"
            elif chunk_num is not None:
                source_info = f"{base_name} (chunk {chunk_num})"
            else:
                source_info = base_name

            if source_info not in sources:
                sources.append(source_info)
        logger.debug("[Sources] Attributed sources: %s", sources)
        return sources

    # ── Follow-up question generation ─────────────────────────────────────────
    async def _generate_followup_questions(
        self, question: str, answer: str, context: str, llm: BaseChatModel
    ) -> str:
        logger.info("[Followup] Generating follow-up questions…")
        prompt_related = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert at predicting user needs. Based on the provided context, "
                "the user's previous question, and the answer given, suggest EXACTLY 4 logical "
                "follow-up questions the user might ask next.\n\n"
                "Rules:\n"
                "1. Every follow-up question MUST be answerable using only the provided context.\n"
                "2. Provide exactly 4 questions, one per line.\n"
                "3. Do not use bullet points or numbers.\n"
                "4. Output ONLY the questions without any preamble or closing remarks."
            )),
            ("human", (
                "<Context>\n{context}\n</Context>\n\n"
                "<Previous_Question>\n{question}\n</Previous_Question>\n\n"
                "<Answer>\n{final_answer}\n</Answer>\n\n"
                "Generate the 4 follow-up questions:"
            )),
        ])
        related_chain = prompt_related | llm
        result = await related_chain.ainvoke({
            "final_answer": answer,
            "question": question,
            "context": context,
        })
        followups = result.content
        logger.info("[Followup] Follow-up questions generated (%d chars).", len(followups))
        logger.debug("[Followup] Questions: %s", followups[:300])
        return followups

    # ── Core RAG pipeline ─────────────────────────────────────────────────────
    async def _enhanced_rag_process(self, inputs: Dict[str, Any]) -> Dict[str, Any]:
        question = inputs.get("input", "")
        chat_history = inputs.get("chat_history", []) or []

        logger.info("=" * 70)
        logger.info("[Pipeline] START  question='%s'", question)
        logger.info("[Pipeline] Chat history length: %d", len(chat_history))
        logger.info("=" * 70)

        if not self.chunks:
            logger.warning("[Pipeline] No chunks in store. Returning early.")
            return {"answer": "No documents available to answer questions.", "source_documents": []}

        try:
            llm = self._create_llm()

            # Step 1 — Question reformulation
            logger.info("[Pipeline] Step 1/7 — Reformulating question…")
            reformulated = await self._reformulate_question(question, chat_history, llm)

            # Step 2 — Query expansion
            logger.info("[Pipeline] Step 2/7 — Expanding queries…")
            search_queries = await self._expand_queries(reformulated, llm)

            if not self.retriever:
                logger.error("[Pipeline] No retriever configured. Aborting.")
                return {"answer": "No retriever configured.", "source_documents": []}

            # Step 3 — Parallel retrieve + grade per sub-query
            logger.info(
                "[Pipeline] Step 3/7 — Retrieving, grading for %d sub-query(s)…",
                len(search_queries),
            )
            tasks = [
                self._retrieve_and_rerank_for_query(q, reformulated, chat_history, llm)
                for q in search_queries
            ]
            results = await asyncio.gather(*tasks, return_exceptions=True)

            all_relevant_docs: List[Document] = []
            seen_doc_keys: set = set()
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error("[Pipeline] Sub-query %d error: %s", i + 1, result)
                    continue
                for doc in result:
                    source = doc.metadata.get("source", "unknown")
                    chunk_num = doc.metadata.get("chunk_number", doc.metadata.get("page_number"))
                    doc_key = f"{source}_{chunk_num}"
                    if doc_key not in seen_doc_keys:
                        seen_doc_keys.add(doc_key)
                        all_relevant_docs.append(doc)

            logger.info("[Pipeline] Step 3 complete. Unique relevant docs: %d", len(all_relevant_docs))

            # Step 4 — No relevant docs → return domain-specific message
            if not all_relevant_docs:
                logger.warning(
                    "[Pipeline] No relevant docs found after grading. "
                    "Returning INSUFFICIENT_INFO_MSG."
                )
                return {"answer": self.INSUFFICIENT_INFO_MSG, "source_documents": []}

            context_str = "\n-------\n".join([d.page_content for d in all_relevant_docs])
            logger.debug("[Pipeline] Context length for answer gen: %d chars", len(context_str))

            # Step 5 — Answer generation
            logger.info("[Pipeline] Step 4/7 — Generating answer…")
            initial_answer = await self._generate_answer(reformulated, context_str, llm)

            # If the LLM itself flagged insufficient info, intercept immediately
            SENTINEL = "I do not have sufficient information in the provided documents"
            if SENTINEL in initial_answer:
                logger.warning(
                    "[Pipeline] LLM returned insufficient-info sentinel. "
                    "Replacing with domain message."
                )
                return {"answer": self.INSUFFICIENT_INFO_MSG, "source_documents": []}

            # Step 6 — Parallel: relevance+safety check AND follow-up generation
            logger.info("[Pipeline] Step 5/7 — Running eval guard…")
            is_relevant, is_safe = await self._check_relevance_and_safety(
                reformulated, initial_answer, llm
            )

            if not is_relevant:
                logger.warning("[Pipeline] Answer flagged IRRELEVANT. Returning domain message.")
                return {"answer": self.INSUFFICIENT_INFO_MSG, "source_documents": []}
            if not is_safe:
                logger.warning("[Pipeline] Answer flagged UNSAFE. Returning safety guardrail.")
                return {"answer": self.SAFETY_GUARDRAIL_MSG, "source_documents": []}

            # Step 7 — Assemble final answer with sources and follow-ups
            logger.info("[Pipeline] Step 6/7 — Assembling final answer…")
            logger.info("[Pipeline] Step 7/7 — Pipeline complete.")
            logger.info("=" * 70)
            return {"answer": initial_answer, "source_documents": all_relevant_docs}

        except requests.RequestException as e:
            logger.error("[Pipeline] Network error: %s", e)
            return {"answer": f"Error generating answer: {str(e)}", "source_documents": []}
        except (ValueError, json.JSONDecodeError) as e:
            logger.error("[Pipeline] Parsing error: %s", e)
            return {"answer": f"Error generating answer: {str(e)}", "source_documents": []}
        except Exception as e:
            logger.exception("[Pipeline] Unexpected error: %s", e)
            return {"answer": f"Error generating answer: {str(e)}", "source_documents": []}

    # ── Build chain ───────────────────────────────────────────────────────────
    def _build_rag_chain(self) -> None:
        logger.info("[DQS] Building RAG chain (sync + async).")
        self.rag_chain = RunnableLambda(
            func=lambda x: asyncio.get_event_loop().run_until_complete(
                self._enhanced_rag_process(x)
            ),
            afunc=self._enhanced_rag_process,
        )
        logger.info("[DQS] RAG chain ready.")

    # ── CRUD ──────────────────────────────────────────────────────────────────
    def delete_file_from_vectordb(self, filename: str) -> None:
        logger.info("[Delete] Deleting file '%s' from store '%s'.", filename, self.persist_dir)
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=self._embeddings
        )
        base_name = os.path.basename(filename)
        data = vectordb.get()
        ids_to_delete = [
            doc_id
            for doc_id, meta in zip(data["ids"], data["metadatas"])
            if os.path.basename(meta.get("source", "")) == base_name
        ]
        logger.info("[Delete] Found %d chunk(s) to delete for '%s'.", len(ids_to_delete), base_name)

        if ids_to_delete:
            vectordb.delete(ids=ids_to_delete)
            logger.info("[Delete] Deleted %d chunk(s).", len(ids_to_delete))

            self.chunks = []
            self.retriever = None
            self.rag_chain = None
            self.file_doc_ids = {}
            logger.info("[Delete] Reloading store after deletion…")
            self.load_existing_store()

            remaining_data = vectordb.get()
            remaining_files = {
                os.path.basename(meta.get("source", ""))
                for meta in remaining_data["metadatas"]
            }
            if base_name in remaining_files:
                logger.warning("[Delete] '%s' still found after deletion!", base_name)
            else:
                logger.info("[Delete] '%s' completely removed from store.", base_name)
        else:
            logger.warning("[Delete] No chunks found for '%s' in store.", base_name)

    def clear_all_documents(self) -> None:
        logger.info("[Clear] Clearing all documents from store '%s'.", self.persist_dir)
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=self._embeddings
        )
        data = vectordb.get()
        if data["ids"]:
            vectordb.delete(ids=data["ids"])
            logger.info("[Clear] Deleted %d chunk(s).", len(data["ids"]))
        else:
            logger.info("[Clear] Store was already empty.")

        self.chunks = []
        self.retriever = None
        self.rag_chain = None
        logger.info("[Clear] In-memory state reset.")

    # ── Public query interface ────────────────────────────────────────────────
    def ask(self, question: str, chat_history: Optional[List[HumanMessage]] = None) -> str:
        logger.info("[Ask] Sync ask: '%s'", question)
        if not self.rag_chain or not self.chunks:
            logger.warning("[Ask] No RAG chain or chunks. Returning early.")
            return "No documents available to answer questions."
        try:
            result = self.rag_chain.invoke({
                "input": question,
                "chat_history": chat_history or [],
            })
            answer = result.get("answer", "No answer generated.")
            logger.info("[Ask] Answer returned (%d chars).", len(answer))
            return answer
        except requests.RequestException as e:
            logger.error("[Ask] Network error: %s", e)
            return f"Error generating answer: {str(e)}"
        except Exception as e:
            logger.exception("[Ask] Unexpected error: %s", e)
            return f"Error generating answer: {str(e)}"

    async def aask(
        self, question: str, chat_history: Optional[List[HumanMessage]] = None
    ) -> str:
        logger.info("[AskAsync] Async ask: '%s'", question)
        if not self.rag_chain or not self.chunks:
            logger.warning("[AskAsync] No RAG chain or chunks. Returning early.")
            return "No documents available to answer questions."
        try:
            result = await self.rag_chain.ainvoke({
                "input": question,
                "chat_history": chat_history or [],
            })
            answer = result.get("answer", "No answer generated.")
            logger.info("[AskAsync] Answer returned (%d chars).", len(answer))
            return answer
        except requests.RequestException as e:
            logger.error("[AskAsync] Network error: %s", e)
            return f"Error generating answer: {str(e)}"
        except Exception as e:
            logger.exception("[AskAsync] Unexpected error: %s", e)
            return f"Error generating answer: {str(e)}"

    # ── Utilities ─────────────────────────────────────────────────────────────
    def get_available_documents(self) -> Dict[str, Dict[str, Any]]:
        logger.debug("[Docs] Listing available documents.")
        if not self.chunks:
            logger.info("[Docs] No chunks in memory.")
            return {}
        documents: Dict[str, Dict[str, Any]] = {}
        for chunk in self.chunks:
            source = chunk.metadata.get("source", "unknown")
            base_name = os.path.basename(source)
            if base_name not in documents:
                documents[base_name] = {"source": source, "chunks": 0}
            documents[base_name]["chunks"] += 1
        logger.info("[Docs] %d unique document(s) found.", len(documents))
        return documents

    def get_summary_and_questions(self) -> Dict[str, Any]:
        return {
            "summary": self.summary,
            "suggested_questions": self.suggested_questions,
        }

    def verify_database_contents(self) -> Dict[str, Any]:
        logger.info("[Verify] Verifying database contents at '%s'.", self.persist_dir)
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=self._embeddings
        )
        data = vectordb.get()
        if not data["documents"]:
            logger.info("[Verify] Database is empty.")
            return {}

        documents: Dict[str, Dict[str, Any]] = {}
        for content, meta in zip(data["documents"], data["metadatas"]):
            source = meta.get("source", "unknown")
            base_name = os.path.basename(source)
            if base_name not in documents:
                documents[base_name] = {"source": source, "chunks": 0, "content_preview": []}
            documents[base_name]["chunks"] += 1
            documents[base_name]["content_preview"].append(
                content[:100] + "…" if len(content) > 100 else content
            )

        logger.info("[Verify] Total chunks in DB: %d", len(data["documents"]))
        for doc_name, info in documents.items():
            logger.info("[Verify]   %s → %d chunks", doc_name, info["chunks"])
        return documents

    # ── Session management ────────────────────────────────────────────────────
    def as_agent(self) -> RunnableWithMessageHistory:
        logger.info("[Session] Wrapping RAG chain with message history.")

        def get_hist(session_id: str):
            from langchain_core.chat_history import InMemoryChatMessageHistory
            hist = self._sessions_histories.setdefault(session_id, InMemoryChatMessageHistory())
            logger.debug(
                "[Session] History for session '%s': %d message(s).", session_id, len(hist.messages)
            )
            return hist

        return RunnableWithMessageHistory(
            self.rag_chain,
            get_hist,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer",
        )

    def seed_history(
        self, session_id: str, messages: List[AIMessage | HumanMessage]
    ) -> None:
        from langchain_core.chat_history import InMemoryChatMessageHistory
        hist = self._sessions_histories.setdefault(session_id, InMemoryChatMessageHistory())
        hist.messages = list(messages) if messages else []
        logger.info(
            "[Session] Seeded history for session '%s' with %d message(s).",
            session_id, len(hist.messages),
        )


# ── Multi-collection manager ──────────────────────────────────────────────────
class MultiCollectionQueryManager:

    def __init__(self, base_dir: str = "db") -> None:
        logger.info("[MultiCollection] Initializing. base_dir='%s'", base_dir)
        self.collections: Dict[str, DocumentQuerySystem] = {}
        try:
            logger.info("[MultiCollection] Fetching domains from %s…", Config.DOMAINS_URL)
            resp = requests.get(Config.DOMAINS_URL, timeout=5)
            resp.raise_for_status()
            data = resp.json() or {}
            domains = [
                d.get("name") if isinstance(d, dict) else None
                for d in data.get("domains", [])
            ]
            logger.info("[MultiCollection] Domains found: %s", [d for d in domains if d])
            for name in filter(None, domains):
                persist_path = os.path.join(base_dir, name)
                logger.info("[MultiCollection] Initializing DQS for domain '%s' at '%s'.", name, persist_path)
                self.collections[name] = DocumentQuerySystem(persist_dir=persist_path)
        except requests.RequestException as e:
            logger.error("[MultiCollection] Failed to fetch domains: %s", e)
            self.collections = {}
        except (json.JSONDecodeError, ValueError) as e:
            logger.error("[MultiCollection] Failed to parse domains response: %s", e)
            self.collections = {}

    def ingest_all(self, file_map: Dict[str, List[str]]) -> Dict[str, Any]:
        logger.info("[MultiCollection] Ingesting files for %d domain(s).", len(file_map))
        results: Dict[str, Any] = {}
        for domain, files in file_map.items():
            if domain in self.collections:
                logger.info("[MultiCollection] Ingesting %d file(s) into domain '%s'.", len(files), domain)
                results[domain] = self.collections[domain].ingest_files(files)
            else:
                logger.warning("[MultiCollection] Domain '%s' not found. Skipping.", domain)
        return results

    def ask(
        self, domain: str, question: str,
        chat_history: Optional[List[HumanMessage]] = None,
    ) -> str:
        logger.info("[MultiCollection] ask() domain='%s' question='%s…'", domain, question[:60])
        if domain not in self.collections:
            raise ValueError(f"Unknown domain: {domain}")
        return self.collections[domain].ask(question, chat_history)

    def delete_file(self, domain: str, filename: str) -> None:
        logger.info("[MultiCollection] Deleting '%s' from domain '%s'.", filename, domain)
        if domain in self.collections:
            self.collections[domain].delete_file_from_vectordb(filename)
        else:
            logger.warning("[MultiCollection] Domain '%s' not found.", domain)

    def get_agent(self, domain: str) -> RunnableWithMessageHistory:
        logger.info("[MultiCollection] Getting agent for domain '%s'.", domain)
        if domain in self.collections:
            return self.collections[domain].as_agent()
        raise ValueError(f"No agent found for domain: {domain}")

    def get_domain_summary_and_questions(self, domain: str) -> Dict[str, Any]:
        logger.info("[MultiCollection] Getting summary/questions for domain '%s'.", domain)
        if domain not in self.collections:
            raise ValueError(f"Unknown domain: {domain}")
        return self.collections[domain].get_summary_and_questions()