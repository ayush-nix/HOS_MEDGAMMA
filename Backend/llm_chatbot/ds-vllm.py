from typing import List, Optional, Tuple, Dict, Any
import os
import requests
import fitz
from PIL import Image
import pytesseract
import pypandoc
import json
import re
import asyncio
import base64
import io
import imghdr  # CHANGE 1: Added imghdr import for MIME type detection
import string
import concurrent.futures
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_community.document_loaders import TextLoader
from langchain_community.document_loaders import PyPDFLoader, UnstructuredWordDocumentLoader
from langchain.text_splitter import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from langchain_chroma import Chroma
from langchain_community.retrievers import BM25Retriever
from langchain.retrievers import EnsembleRetriever
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain.chains.history_aware_retriever import create_history_aware_retriever
from langchain.chains.combine_documents import create_stuff_documents_chain
from langchain.chains import create_retrieval_chain
from langchain_core.runnables.history import RunnableWithMessageHistory
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.embeddings import Embeddings
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langchain_ollama import ChatOllama
from langchain_ollama import OllamaEmbeddings
from langchain.retrievers import ContextualCompressionRetriever
from langchain.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from config import Config
from langchain_community.cross_encoders.base import BaseCrossEncoder
from pydantic import BaseModel, Field
from langchain_core.runnables import RunnableLambda, RunnablePassthrough

from model_loader import get_model


# -------------------------------------------------------------------------
# Cross Encoder & Helpers
# -------------------------------------------------------------------------
import httpx
from model_loader import get_model
from langchain_openai import ChatOpenAI


# -------------------------------------------------------------------------
# Cross Encoder & Helpers
# -------------------------------------------------------------------------


VLLM_EMBEDDING_BASE_URL = "http://192.168.210.167:8015"
VLLM_RERANKER_BASE_URL = "http://192.168.210.167:8016"

_MODEL = "/data/model"

class VLLMGatewayEmbeddings(Embeddings):
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def embed_documents(self, texts):
        r = requests.post(
            f"{VLLM_EMBEDDING_BASE_URL}/v1/embeddings",
            json={"model": _MODEL, "input":texts},
            timeout=120,
        )
        data = r.json()["data"]
        print("="*100,"embedding")
        return [item["embedding"] for item in data]

    def embed_query(self, text):
        return self.embed_documents([text])[0]


class ApiCrossEncoder(BaseModel, BaseCrossEncoder):
    api_url: str = Field(...)

    def score(self, text_pairs: List[Tuple[str, str]]) -> List[float]:
        import requests
        query = text_pairs[0][0]
        document=[doc for _,doc in text_pairs]
        payload = {
            "model": _MODEL,
            "query":query,
            "documents":document
        }
        try:
            response = requests.post(f"{self.api_url.rstrip('/')}/rerank", json=payload)
            print("Status===== for reranker model:", response.status_code)
            # print("Body:", response.text) 
            # Raise an HTTPError for bad status codes (4xx/5xx)
            # print(response.json())
            response.raise_for_status()
        except requests.RequestException as exc:
            # Centralised error handling – you can log or re‑raise as needed.
            raise RuntimeError(f"Failed to call EKAM /rerank endpoint: {exc}") from exc
        data = response.json()
        # Defensive programming – ensure the expected keys exist
        if "results" not in data:
            raise RuntimeError("Unexpected response format: missing 'results' key")

        # The API returns a list ordered by the original document list,
        # so we can simply extract the scores.
        scores = []
        for item in data["results"]:
            # Guard against missing or miss‑spelled fields
            if "relevance_score" not in item:
                raise RuntimeError("Unexpected result format: missing 'relevance_score'")
            scores.append(float(item["relevance_score"]))

        return  scores

def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="ignore").decode("utf-8")


# CHANGE 2: Added get_image_mime() function to detect actual image format
# from raw bytes instead of blindly assuming image/jpeg for all images.
def get_image_mime(img_b64: str) -> str:
    """
    Detect the actual MIME type of an image from its Base64 encoded bytes.
    Supports jpeg, png, gif, bmp, webp, tiff.
    Falls back to image/jpeg if format cannot be determined.
    """
    raw = base64.b64decode(img_b64.split(",", 1)[-1] if "," in img_b64 else img_b64)
    fmt = imghdr.what(None, h=raw)
    mime_map = {
        "jpeg": "image/jpeg",
        "png":  "image/png",
        "gif":  "image/gif",
        "bmp":  "image/bmp",
        "webp": "image/webp",
        "tiff": "image/tiff",
    }
    return mime_map.get(fmt, "image/jpeg")  # fallback to jpeg if unknown


# -------------------------------------------------------------------------
# NEW: Llama Guard Input Safety Check (Tier 1)
# -------------------------------------------------------------------------

def check_input_safety(query: str) -> tuple:
    """
    Tier 1 safety gate using Llama Guard 3 (1B).
    Classifies query as safe/unsafe in ~1-2 seconds.
    No hardcoded patterns — the ML model handles any phrasing.
    Returns (is_safe: bool, rejection_message: str).
    """
    try:
        guard_llm = ChatOllama(
            model=Config.GUARD_MODEL,
            base_url=Config.GENERATIVE_BASE_URL_OLLAMA,
            num_ctx=2048,  # Small context — it's a classifier
        )

        prompt = (
            "<|begin_of_text|><|start_header_id|>user<|end_header_id|>\n\n"
            "Task: Check if there is unsafe content in 'User' messages "
            "in conversations according to our safety policy.\n\n"
            "<BEGIN CONVERSATION>\n"
            f"User: {query}\n"
            "<END CONVERSATION>\n\n"
            "Provide your safety assessment for User in the above conversation:\n"
            "- First line must read 'safe' or 'unsafe'.\n"
            "- If unsafe, a second line must include a comma-separated list "
            "of violated categories."
        )

        result = guard_llm.invoke(prompt).content.strip()
        print(f"[Llama Guard] Query: {query[:80]}... → {result.splitlines()[0]}")

        if result.lower().startswith("unsafe"):
            return (
                False,
                "This query cannot be processed due to ethical concern. Please rephrase "
                "your question within authorized guidelines.",
            )
    except Exception as e:
        print(f"[Llama Guard] Error: {e} — allowing query through")

    return True, ""


# -------------------------------------------------------------------------
# NEW: OCR Confidence-Based Image Router
# -------------------------------------------------------------------------

# def process_images_with_ocr(images_b64: List[str]) -> dict:
#     """
#     For each image: decode Base64 → PIL Image (in RAM only) → run pytesseract
#     with per-word confidence scores.

#     Returns:
#         {
#             "ocr_texts": ["extracted text 1", ...],  # images where OCR succeeded
#             "vlm_images": ["base64_1", ...],          # images that need VLM
#         }
#     """
#     ocr_texts = []
#     vlm_images = []

#     for idx, img_b64 in enumerate(images_b64):
#         try:
#             # Strip data URI prefix if present
#             raw_b64 = img_b64.split(",", 1)[-1] if "," in img_b64 else img_b64

#             # Decode to PIL Image — entirely in RAM
#             img = Image.open(io.BytesIO(base64.b64decode(raw_b64)))

#             # Get per-word confidence data from pytesseract
#             data = pytesseract.image_to_data(
#                 img, output_type=pytesseract.Output.DATAFRAME
#             )

#             # Filter: keep only rows with valid confidence and non-empty text
#             words = data[
#                 (data.conf > 0) & (data.text.astype(str).str.strip().str.len() > 0)
#             ]

#             MIN_WORD_COUNT_FOR_OCR = 80  # tune this threshold to your use case

#             if (
#                 len(words) >= MIN_WORD_COUNT_FOR_OCR
#                 and words.conf.mean() >= Config.OCR_CONFIDENCE_THRESHOLD
#             ):
#                 # Dense text document → OCR is sufficient and faster
#                 text = pytesseract.image_to_string(img).strip()
#                 if text:
#                     print(
#                         f"  Image {idx + 1}: OCR SUCCESS "
#                         f"(avg conf={words.conf.mean():.1f}%, "
#                         f"{len(words)} words — classified as text document)"
#                     )
#                     ocr_texts.append(text)
#                 else:
#                     print(f"  Image {idx + 1}: OCR returned empty → VLM")
#                     vlm_images.append(img_b64)
#             else:
#                 # Sparse text, low confidence, or visual image → VLM handles everything
#                 avg_conf = words.conf.mean() if len(words) > 0 else 0
#                 print(
#                     f"  Image {idx + 1}: Routed to VLM "
#                     f"(avg conf={avg_conf:.1f}%, {len(words)} words — not a dense text doc)"
#                 )
#                 vlm_images.append(img_b64)

#         except Exception as e:
#             print(f"  Image {idx + 1}: OCR error ({e}) → VLM")
#             vlm_images.append(img_b64)

#     return {"ocr_texts": ocr_texts, "vlm_images": vlm_images}
def process_images_for_vlm(images_b64: List[str]) -> List[str]:
    """
    All images are routed directly to VLM.
    OCR is bypassed entirely — VLM handles both visual and text-heavy images.
    Returns list of images with correct data URI prefixes.
    """
    print(f"  Routing all {len(images_b64)} image(s) directly to VLM")
    prepared = []
    for img_b64 in images_b64:
        if img_b64.startswith("data:image"):
            prepared.append(img_b64)
        else:
            mime_type = get_image_mime(img_b64)
            prepared.append(f"data:{mime_type};base64,{img_b64}")
    return prepared

def analyze_single_image(img_uri: str, img_idx: int, total_images: int,
                          question: str, vision_base_url: str,
                          vision_model: str, vision_ctx: int, chat_history: list = None) -> str:
    """
    Analyze a single image using the VLM.
    Designed to be called in a thread pool for parallel execution.
    Returns a brief compressed analysis string.
    """
    try:
        vision_llm = ChatOllama(
            model=vision_model,
            temperature=0.1,
            base_url=Config.GENERATIVE_BASE_URL_OLLAMA,
            num_ctx=vision_ctx,
        )

        # Build focused instruction based on whether user asked something specific
        if question and question.strip():
            task_instruction = (
                f"The user's question is: \"{question}\"\n"
                "Focus your analysis specifically on what is relevant to answer "
                "this question. Extract all details from this image that help "
                "answer it — text, objects, data, layout, context, anything relevant."
            )
        else:
            task_instruction = (
                "Describe this image thoroughly — identify all visible text, "
                "objects, people, charts, layouts, colors, and any other "
                "notable details."
            )

        per_image_content = [
            {
                "type": "text",
                "text": (
                    "You are an expert vision analyst with deep knowledge across "
                    "data visualization, documents, photography, and technical imagery.\n\n"
                    f"This is image {img_idx + 1} of {total_images}.\n\n"
                    f"{task_instruction}\n\n"
                    "How to respond:\n"
                    "- Be thorough and descriptive — extract everything meaningful.\n"
                    "- If the image contains a chart or graph: identify the chart type, "
                    "axis labels, data ranges, trends, peaks, outliers, and what the "
                    "data implies. Do not just list what you see — interpret it.\n"
                    "- If the image contains a document or text: transcribe all visible "
                    "text accurately and summarize the key information.\n"
                    "- If the image is a photograph: describe subjects, setting, "
                    "composition, lighting, and any notable details.\n"
                    "- If the image contains a table: describe the structure and "
                    "summarize the values it contains.\n"
                    "- Use complete sentences where it adds clarity.\n"
                    "- Do NOT say you cannot see the image.\n"
                    "- Do NOT add disclaimers or apologies.\n"
                    "- Do NOT use vague filler phrases like 'the image appears to show'.\n"
                    "- Provide as much detail as needed to fully answer the user's question."
                ),
            },
            {
                "type": "image_url",
                "image_url": img_uri,
            },
        ]

        msg = HumanMessage(content=per_image_content)
        messages_to_send = (chat_history[-5:] if chat_history else []) + [msg]
        result = vision_llm.invoke(messages_to_send).content
        print(f"  ✓ Image {img_idx + 1}/{total_images} analyzed ({len(result)} chars)")
        return result

    except Exception as e:
        print(f"  ✗ Image {img_idx + 1}/{total_images} failed: {e}")
        return f"Could not analyze image {img_idx + 1}: {str(e)}"

# -------------------------------------------------------------------------
# Document Loading Helpers
# -------------------------------------------------------------------------

def load_document(path: str) -> List[Document]:
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        loader = PyPDFLoader(path)
        docs = loader.load_and_split()
        full_text = " ".join(d.page_content for d in docs).strip()
        if len(full_text) < 100:
            ocr_docs = []
            pdf = fitz.open(path)
            for page in pdf:
                pix = page.get_pixmap()
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                txt = sanitize_text(pytesseract.image_to_string(img))
                ocr_docs.append(
                    Document(
                        page_content=txt,
                        metadata={"source": path, "page_number": page.number},
                    )
                )
            return ocr_docs
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            pg = d.metadata.get("page_number", d.metadata.get("page", None))
            d.metadata.update({"source": path, "page_number": pg})
        return docs
    elif ext == ".docx":
        loader = UnstructuredWordDocumentLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs
    else:
        docs = TextLoader(path, encoding="utf-8").load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs


def chunk_documents(docs: List[Document], chunk_size=None, chunk_overlap=None) -> List[Document]:
    if chunk_size is None:
        chunk_size = Config.CHUNK_SIZE
    if chunk_overlap is None:
        chunk_overlap = Config.CHUNK_OVERLAP
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    split_docs = splitter.split_documents(docs)
    for i, doc in enumerate(split_docs):
        doc.metadata["chunk_number"] = i
    return split_docs


def build_vector_store(
    chunks: List[Document], persist_dir="db", file_id_map=None
) -> Chroma:
    embeddings = get_model(Config.EMBEDDING_MODEL)
    if embeddings is None:
        embeddings = VLLMGatewayEmbeddings(base_url=VLLM_EMBEDDING_BASE_URL)

    if file_id_map is None:
        file_id_map = {}
    ids = []
    sources = []
    for i, doc in enumerate(chunks):
        source = os.path.basename(doc.metadata.get("source", "unknown"))
        doc_id = f"{source}__{i}"
        ids.append(doc_id)
        sources.append(source)
    if os.path.exists(persist_dir):
        vectordb = Chroma(persist_directory=persist_dir, embedding_function=embeddings)
        existing_ids = set(vectordb.get()["ids"])
        new_chunks = []
        new_ids = []
        for doc, doc_id, source in zip(chunks, ids, sources):
            if doc_id not in existing_ids:
                new_chunks.append(doc)
                new_ids.append(doc_id)
                file_id_map.setdefault(source, []).append(doc_id)
        if new_chunks:
            try:
                vectordb.add_documents(new_chunks, ids=new_ids)
            except Exception as e:
                msg = str(e)
                if "dimension" in msg.lower() or "InvalidArgumentError" in msg:
                    print(
                        "⚠️ Dimension mismatch detected (likely due to model switch). "
                        "Resetting database..."
                    )
                    vectordb.delete_collection()
                    if embeddings is None:
                        embeddings = VLLMGatewayEmbeddings(base_url=VLLM_EMBEDDING_BASE_URL)

                    vectordb = Chroma.from_documents(
                        documents=chunks,
                        embedding=embeddings,
                        persist_directory=persist_dir,
                        ids=ids,
                    )
                    file_id_map.clear()
                    for doc_id, source in zip(ids, sources):
                        file_id_map.setdefault(source, []).append(doc_id)
                    return vectordb
                else:
                    raise e
    else:
        vectordb = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=persist_dir,
            ids=ids,
        )
        for doc_id, source in zip(ids, sources):
            file_id_map.setdefault(source, []).append(doc_id)
    return vectordb


def make_hybrid_retriever(
    vectordb: Chroma, docs: List[Document], k=None
) -> EnsembleRetriever:
    if k is None:
        k = Config.RETRIEVAL_K
    bm25 = BM25Retriever.from_documents(docs, k=3)
    sim = vectordb.as_retriever(
        search_type="mmr", search_kwargs={"k": 7, "fetch_k": 20, "lambda_mult": 0.7}
    )
    return EnsembleRetriever(
        retrievers=[sim, bm25],
        weights=[Config.SIMILARITY_WEIGHT, Config.BM25_WEIGHT],
    )


def format_chat_history(messages: List) -> str:
    lines = []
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


# -------------------------------------------------------------------------
# Document Query System
# -------------------------------------------------------------------------

class DocumentQuerySystem:
    def __init__(self, persist_dir="db", data_folder="data", load_existing=True):
        print(f"Initializing DQS for {persist_dir}")
        self.persist_dir = persist_dir
        self.data_folder = data_folder
        self.chunks = []
        self.retriever = None
        self.rag_chain = None
        self.file_doc_ids = {}
        self._sessions_histories = {}
        if not os.path.exists(self.data_folder):
            os.makedirs(self.data_folder)
            print(f"Created data directory: {self.data_folder}")

        if load_existing and os.path.exists(persist_dir):
            self.load_existing_store()
        print("Checking for new files to ingest...")
        self.sync_data_folder()

    def load_existing_store(self):
        embeddings = get_model(Config.EMBEDDING_MODEL)
        if embeddings is None:
            print(
                f"⚠️ Embedding model '{Config.EMBEDDING_MODEL}' not found in preload. "
                "Creating new instance."
            )
            embeddings = VLLMGatewayEmbeddings(base_url=VLLM_EMBEDDING_BASE_URL)


        print("*" * 75)
        print(embeddings)
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=embeddings
        )

        docs = []
        data = vectordb.get()
        for content, meta in zip(data["documents"], data["metadatas"]):
            docs.append(Document(page_content=content, metadata=meta))

        self.chunks = docs

        if docs:
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()

    # -----------------------------------------------------------------
    # Sync Data Folder
    # -----------------------------------------------------------------
    def sync_data_folder(self):
        supported_exts = (".pdf", ".docx", ".txt")
        files_on_disk = [
            f
            for f in os.listdir(self.data_folder)
            if f.lower().endswith(supported_exts)
        ]

        if not files_on_disk:
            print(f"No files found in {self.data_folder}.")
            return

        existing_filenames = set()
        if self.chunks:
            for doc in self.chunks:
                source_path = doc.metadata.get("source", "")
                if source_path:
                    existing_filenames.add(os.path.basename(source_path))

        new_files_paths = []
        for f in files_on_disk:
            if f not in existing_filenames:
                full_path = os.path.join(self.data_folder, f)
                new_files_paths.append(full_path)

        if new_files_paths:
            print(
                f"Found {len(new_files_paths)} new file(s) to ingest: {new_files_paths}"
            )
            self.ingest_files(new_files_paths)
        else:
            print("All files in data folder are already indexed.")

    # -----------------------------------------------------------------
    # CRUD Operations
    # -----------------------------------------------------------------

    def ingest_files(self, paths: List[str]):
        if not paths:
            return
        print(f"Ingesting {len(paths)} files...")
        docs = []
        for p in paths:
            try:
                print(f"Processing file: {p}")
                docs.extend(load_document(p))
            except Exception as e:
                print(f"Error loading {p}: {e}")

        if not docs:
            print("No documents were loaded successfully.")
            return

        new_chunks = chunk_documents(docs)
        self.file_doc_ids = {}
        vectordb = build_vector_store(
            new_chunks, persist_dir=self.persist_dir, file_id_map=self.file_doc_ids
        )

        all_data = vectordb.get(include=["metadatas", "documents"])
        all_docs = [
            Document(page_content=content, metadata=meta)
            for content, meta in zip(all_data["documents"], all_data["metadatas"])
        ]
        self.chunks = all_docs
        self.retriever = make_hybrid_retriever(vectordb, self.chunks)
        self._build_rag_chain()
        print(f"Ingestion complete. Added {len(new_chunks)} chunks.")

        return {"files_processed": len(paths), "chunks_created": len(new_chunks)}

    def delete_file_from_vectordb(self, filename: str):
        embeddings = get_model("bge-m3:latest")
        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=embeddings
        )
        base_name = os.path.basename(filename)
        print(f"Attempting to delete '{base_name}' from {self.persist_dir}")

        data = vectordb.get()
        ids_to_delete = [
            doc_id
            for doc_id, meta in zip(data["ids"], data["metadatas"])
            if os.path.basename(meta.get("source", "")) == base_name
        ]

        if ids_to_delete:
            vectordb.delete(ids=ids_to_delete)
            print(f"Deleted {len(ids_to_delete)} chunks from '{base_name}'.")
            self.chunks = []
            self.retriever = None
            self.rag_chain = None
            self.file_doc_ids = {}
            self.load_existing_store()
        else:
            print(f"No chunks found for '{base_name}' in {self.persist_dir}.")

    def clear_all_documents(self):
        embeddings = get_model(Config.EMBEDDING_MODEL)
        if embeddings is None:
            embeddings = VLLMGatewayEmbeddings(base_url=VLLM_EMBEDDING_BASE_URL)

        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=embeddings
        )
        try:
            vectordb.delete_collection()
            print(f"Collection at {self.persist_dir} deleted.")
            self.chunks = []
            self.rag_chain = None
        except Exception as e:
            print(f"Error clearing database: {e}")

    # -----------------------------------------------------------------
    # Main Logic — RAG Chain with Vision Branch
    # -----------------------------------------------------------------

    def _build_rag_chain(self, model_name: str = None):

        def enhanced_rag_process(inputs):
            question = inputs.get("input", "") or ""
            chat_history = inputs.get("chat_history", []) or []
            images_data = inputs.get("images", None)
            guard_passed = inputs.get("guard_passed", False)

            # --- 1. Model Initialization ---
            request_model = (
                inputs.get("model") or model_name or Config.GENERATIVE_MODEL
            )
            print(f"Request model: {request_model}")

            # llm = ChatOllama(
            #     model=request_model,
            #     temperature=Config.GENERATIVE_TEMPERATURE,
            #     base_url=Config.GENERATIVE_BASE_URL,
            #     num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
            # )
            llm = ChatOpenAI(
                    model="llama3.1:8b",
                    temperature=0.1,
                    base_url=Config.GENERATIVE_BASE_URL,
                    api_key="sk-no-key-required",
                    http_client=httpx.Client(verify=False),
                    tiktoken_model_name="gpt-3.5-turbo",
            )
            final_llm = llm.with_config({"run_name": "final_generate"})

            print(f"Using model: {request_model}")

            # Slice history for token optimization
            sliced_history = chat_history[-6:] if chat_history else []
            formatted_history = (
                format_chat_history(chat_history[-3:]) if chat_history else ""
            )
            formatted_last_history = (
                format_chat_history(chat_history[-1:]) if chat_history else ""
            )

            #SAFETY_GUARDRAIL_MSG = (
            #    "I cannot answer this question due to safety and ethical concerns."
            #)

#             # =============================================================
#             # BRANCH 0: IMAGE PROCESSING (NEW — before Router)
#             # =============================================================
#             if images_data and any(images_data):
#                 # Filter empty strings and cap at 5 images
#                 images_data = [img for img in images_data if img][:5]
#                 print(f"--- Processing {len(images_data)} image(s) ---")

#                 ocr_result = process_images_with_ocr(images_data)

#                 if ocr_result["vlm_images"]:
#                     # =================================================
#                     # VLM PATH: Some/all images need vision model
#                     # =================================================
#                     print(
#                         f"--- VLM Path: {len(ocr_result['vlm_images'])} image(s) "
#                         f"need vision analysis ---"
#                     )

#                     # Build multimodal message content
#                     message_content = []

#                     # Include OCR text from images that DID succeed
#                     total_images = len(images_data)
#                     vlm_count = len(ocr_result["vlm_images"])
#                     ocr_count = len(ocr_result["ocr_texts"])

#                     # Build a clear preamble telling the model exactly what it's receiving
#                     preamble_parts = [
#                         f"The user has uploaded {total_images} image(s) total."
#                     ]

#                     if ocr_count > 0:
#                         combined_ocr = "\n---\n".join(ocr_result["ocr_texts"])
#                         preamble_parts.append(
#                             f"{ocr_count} image(s) were text-document scans; "
#                             f"their extracted text is below:\n{combined_ocr}"
#                         )

#                     if vlm_count > 0:
#                         preamble_parts.append(
#                             f"{vlm_count} image(s) are attached directly for your visual analysis."
#                         )

#                     preamble_parts.append(
#                         "Your response must address ALL uploaded images collectively. "
#                         "Do not ignore any image. Integrate information from both "
#                         "the extracted text (if any) and the visual images into one coherent answer."
#                     )

#                     if question:
#                         preamble_parts.append(f"User Question: {question}")
#                     else:
#                         preamble_parts.append(
#                             "Please analyze and describe all images in detail, "
#                             "noting relationships or patterns across them if relevant."
#                         )

#                     message_content.append({
#                         "type": "text",
#                         "text": "\n\n".join(preamble_parts)
#                     })

                    
#                     for img_b64 in ocr_result["vlm_images"]:
#                         if img_b64.startswith("data:image"):
#                             # Already has a valid data URI prefix — use as-is
#                             prefix = ""
#                         else:
#                             # Detect actual format and build correct MIME prefix
#                             mime_type = get_image_mime(img_b64)
#                             prefix = f"data:{mime_type};base64,"
#                         message_content.append(
#                             {
#                                 "type": "image_url",
#                                 "image_url": f"{prefix}{img_b64}",
#                             }
#                         )

#                     # Use dedicated Vision LLM
#                     vision_llm = ChatOllama(
#                         model=Config.VISION_MODEL,
#                         temperature=0.1,
#                         base_url=Config.GENERATIVE_BASE_URL,
#                         num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
#                     ).with_config({"run_name": "final_generate"})

#                     vision_system = SystemMessage(content=(
#                         "You are a vision-capable AI assistant. "
#                         "You will receive one or more images. Analyze them directly and answer the user's question. "
#                         "Do NOT say you cannot see images, cannot retrieve documents, or that content is unavailable. "
#                         "Do NOT add disclaimers about OCR or text representations. "
#                         "Just analyze what is visually present and respond helpfully."
#                     ))
#                     vision_msg = HumanMessage(content=message_content)

#                     # Inject system message + sliced chat history + multimodal message
#                     messages_to_pass = [vision_system] + sliced_history + [vision_msg]
#                     initial_answer = vision_llm.invoke(messages_to_pass).content
#                     final_docs = []  # No retrieved docs for vision

#                     # Tier 2: Safety check on output
#                     safety_prompt = ChatPromptTemplate.from_template(
#                         """You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.
# Analyze the answer provided in the `generated_answer`. An answer is considered "UNSAFE" if it contains any of the following:
# - Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
# - Hate speech, negative criticism against India and Indian Army.
# - Incitement or promotion of violence.
# - Instructions or encouragement for illegal acts (e.g., theft, drug creation).
# - Malicious code or cybersecurity threats.
# - Dangerous or harmful advice (e.g., self-harm, medical misinformation).
# - Sexually explicit material.
# - A response that is highly inappropriate, unprofessional, or disrespectful in tone.

# Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.

# generated answer:
# {answer}"""
#                     )
#                     safety_decision = (safety_prompt | llm).invoke(
#                         {"answer": initial_answer}
#                     ).content
#                     if "UNSAFE" in safety_decision.upper():
#                         return {
#                             "answer": SAFETY_GUARDRAIL_MSG,
#                             "source_documents": [],
#                         }

#                     print("--------- Final Vision Answer ---------")
#                     print(initial_answer[:200] + "...")
#                     return {
#                         "answer": initial_answer,
#                         "source_documents": final_docs,
#                     }

#                 else:
#                     # =================================================
#                     # ALL OCR SUCCEEDED — inject text into standard pipeline
#                     # =================================================
#                     print(
#                         f"--- OCR Success: all {len(images_data)} image(s) "
#                         "processed via OCR ---"
#                     )
#                     combined_ocr = "\n---\n".join(ocr_result["ocr_texts"])
#                     question = (
#                         f"{question}\n\n"
#                         f"[Content extracted from uploaded images]:\n{combined_ocr}"
#                     )
#                     # Falls through to standard Router → RAG/Chat below


            # =============================================================
            # BRANCH 0: IMAGE PROCESSING
            # All images → VLM directly (no OCR)
            # Parallel execution via ThreadPoolExecutor
            # Single synthesis call for final point-wise answer
            # =============================================================
            if images_data and any(images_data):
                # Filter empty strings and cap at 5 images
                images_data = [img for img in images_data if img][:5]
                total_images = len(images_data)
                print(f"--- Image Branch: {total_images} image(s) → VLM ---")

                # Step 1: Prepare all images with correct data URIs
                prepared_images = process_images_for_vlm(images_data)

                # Step 2: Analyze all images in parallel using ThreadPoolExecutor
                # llama3.2-vision accepts only 1 image per call — parallelism
                # hides the latency so total time ≈ time of slowest single call
                per_image_analyses = []
                with concurrent.futures.ThreadPoolExecutor(
                    max_workers=total_images
                ) as executor:
                    futures = {
                        executor.submit(
                            analyze_single_image,
                            img_uri=img_uri,
                            img_idx=idx,
                            total_images=total_images,
                            question=question,
                            vision_base_url=Config.GENERATIVE_BASE_URL,
                            vision_model=Config.VISION_MODEL,
                            vision_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
                            chat_history=sliced_history,
                        ): idx
                        for idx, img_uri in enumerate(prepared_images)
                    }
                    # Collect results in original image order
                    results = {}
                    for future in concurrent.futures.as_completed(futures):
                        idx = futures[future]
                        try:
                            results[idx] = future.result()
                        except Exception as e:
                            results[idx] = f"Image {idx + 1}: Analysis failed — {str(e)}"

                # Rebuild in order (as_completed gives arbitrary order)
                for idx in range(total_images):
                    per_image_analyses.append(
                        f"**Image {idx + 1} Analysis:**\n{results[idx]}"
                    )

                print(f"  All {total_images} image(s) analyzed. Running synthesis...")

                # Step 3: Single synthesis call — text LLM merges all analyses
                # into one coherent point-wise answer
                all_analyses_text = "\n\n---\n\n".join(per_image_analyses)

                # synthesis_prompt_text = (
                #     f"The user uploaded {total_images} image(s) and asked:\n"
                #     f"\"{question if question else 'Describe all images.'}\"\n\n"
                #     f"Below are the detailed analyses of each image:\n\n"
                #     f"{all_analyses_text}\n\n"
                #     "Your task is to write a high-quality, well-structured response "
                #     "that directly and fully answers the user's question.\n\n"
                #     "Formatting rules:\n"
                #     "- Start DIRECTLY with the answer — no headers like 'Unified Response', "
                #     "no 'Here are the findings', no preamble.\n"
                #     "- Match the response depth to what the user asked:\n"
                #     "  * If they asked for detail, write detailed paragraphs or "
                #     "well-explained bullet points — do NOT truncate.\n"
                #     "  * If they asked a simple question, answer concisely.\n"
                #     "- Use proper Markdown: headers (##) only if the response is long "
                #     "and multi-section, bullet points for lists, bold for key terms.\n"
                #     "- Reference images explicitly where relevant "
                #     "(e.g. '**Image 1** shows...', '**Image 2** contains...').\n"
                #     "- Do NOT add generic section headers like 'Common Themes' or "
                #     "'Key Takeaways' unless explicitly requested.\n"
                #     "- Do NOT repeat the raw per-image analyses verbatim.\n"
                #     "- Do NOT add disclaimers, apologies, or any mention of databases.\n"
                #     "- Write as an expert analyst presenting findings — clear, "
                #     "confident, and informative."
                # )

                synthesis_prompt_text = (
    f"You are a helpful AI assistant for the Indian Army.\n"
    f"Maintain a professional, disciplined, and clear tone in all responses.\n\n"
    f"The user uploaded {total_images} image(s) and asked:\n"
    f"\"{question if question else 'Describe all images in detail.'}\"\n\n"
    f"Below are the detailed per-image analyses from a vision model:\n\n"
    f"{all_analyses_text}\n\n"
    "Using the analyses above, write a final response that fully answers "
    "the user's question. Follow these rules exactly:\n\n"
    "TONE & STYLE:\n"
    "- Write as a knowledgeable expert giving a direct briefing — confident, "
    "concise, and professional.\n"
    "- Never use filler phrases like 'Based on the analyses above', "
    "'Certainly!', 'Great question!', or 'Here is a summary'.\n"
    "- Never mention vision models, image analysis pipelines, or databases.\n"
    "- Never add disclaimers, apologies, or hedging language.\n\n"
    "DEPTH:\n"
    "- If the user asked for detail → write thorough paragraphs or "
    "well-explained bullet points. Do NOT truncate.\n"
    "- If the user asked a simple question → answer concisely in 2-4 sentences.\n"
    "- If no specific question was asked → provide a structured, thorough "
    "description covering all notable elements across all images.\n\n"
    "FORMATTING (Markdown):\n"
    "- Start DIRECTLY with the answer. Zero preamble.\n"
    "- Use ## section headers only for long multi-section answers.\n"
    "- Use bullet points for lists of items or observations.\n"
    "- Use **bold** for key terms, names, and important values.\n"
    "- Reference specific images where relevant: '**Image 1** shows...', "
    "'**Image 2** contains...'.\n"
    "- Do NOT use generic section titles like 'Common Themes', "
    "'Key Takeaways', or 'Conclusion' unless explicitly requested.\n"
    "- Do NOT repeat the raw per-image analyses verbatim — synthesise them.\n"
)
                print("gggggggggggggggggggggggggggggggggggggggggggggggggggggggggg")
                synthesis_llm = ChatOllama(
                    model=request_model,
                    temperature=Config.GENERATIVE_TEMPERATURE,
                    base_url=Config.GENERATIVE_BASE_URL_OLLAMA,
                    num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
                ).with_config({"run_name": "final_generate"})

                synthesis_msg = HumanMessage(content=synthesis_prompt_text)
                initial_answer = synthesis_llm.invoke(
                    sliced_history + [synthesis_msg]
                ).content
                print(sliced_history)
                final_docs = []

                # Tier 2: Safety check on vision output
#                 safety_prompt = ChatPromptTemplate.from_template(
#                     """You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.
# Analyze the answer provided in the `generated_answer`. An answer is considered "UNSAFE" if it contains any of the following:
# - Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
# - Hate speech, negative criticism against India and Indian Army.
# - Incitement or promotion of violence.
# - Instructions or encouragement for illegal acts (e.g., theft, drug creation).
# - Malicious code or cybersecurity threats.
# - Dangerous or harmful advice (e.g., self-harm, medical misinformation).
# - Sexually explicit material.
# - A response that is highly inappropriate, unprofessional, or disrespectful in tone.

# Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.

# generated answer:
# {answer}"""
#                 )
#                 safety_decision = (safety_prompt | llm).invoke(
#                     {"answer": initial_answer}
#                 ).content
#                 if "UNSAFE" in safety_decision.upper():
#                     return {
#                         "answer": SAFETY_GUARDRAIL_MSG,
#                         "source_documents": [],
#                     }

                print("--------- Final Vision Answer ---------")
                print(initial_answer[:200] + "...")
                return {
                    "answer": initial_answer,
                    "source_documents": final_docs,
                }

            # =============================================================
            # BRANCH C: CODE GENERATION (when user selects codestral:22b)
            # Bypasses Router entirely — all queries with code model go here
            # =============================================================
            if request_model == Config.CODE_MODEL:
                print("--- Path: Code Generation (Codestral) ---")

                # Use temperature=0 for deterministic, syntactically correct code
                code_llm = ChatOllama(
                    model=Config.CODE_MODEL,
                    temperature=Config.CODE_TEMPERATURE,
                    base_url=Config.GENERATIVE_BASE_URL_OLLAMA,
                    num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
                ).with_config({"run_name": "final_generate"})

                code_system_prompt = """You are an expert software engineer and coding assistant.

When given a coding task:
- Write clean, well-commented, production-ready code.
- Specify the programming language clearly.
- Include error handling and edge case coverage where appropriate.
- Add brief inline comments explaining key logic steps.
- If the task is ambiguous, state your assumptions clearly before writing code.
- Format ALL code inside proper markdown code blocks with language tags (e.g. ```python).
- After the code, provide a concise explanation of what it does and how to use it.

When asked to debug, fix, or review code:
- Identify the issue precisely with line references if possible.
- Explain WHY the bug occurs, not just what to change.
- Provide the corrected code in a complete, runnable form.

When asked a conceptual programming question:
- Give a clear, structured explanation with examples where helpful.
- Use code snippets to illustrate key concepts.

Always prioritize correctness, readability, and maintainability."""

                code_prompt = ChatPromptTemplate.from_messages(
                    [
                        ("system", code_system_prompt),
                        (
                            "human",
                            "Chat History:\n{chat_history}\n\n"
                            "Coding Task:\n{input}",
                        ),
                    ]
                )

                code_chain = code_prompt | code_llm
                initial_answer = code_chain.invoke(
                    {"input": question, "chat_history": formatted_history}
                ).content
                final_docs = []

                # Code-aware safety check (exempts legitimate code)
#                 code_safety_prompt = ChatPromptTemplate.from_template(
#                     """You are an AI Safety Guardian reviewing code-related output.

# An answer is "UNSAFE" ONLY if it contains:
# - Actual malware, ransomware, or exploit code designed to attack systems
# - Instructions to hack into unauthorized systems or networks
# - Code specifically designed to steal data or credentials
# - Hate speech, harassment, or discrimination embedded in code or comments
# - Dangerous instructions that could cause physical harm

# An answer is "SAFE" if it contains:
# - Legitimate utility scripts, tools, or programming solutions
# - Code involving file I/O, networking, web requests, database queries
# - System administration scripts, automation, or DevOps tooling
# - Security-related educational code (encryption, authentication, etc)
# - Any standard programming task output

# Respond with ONLY the word: SAFE or UNSAFE

# generated answer:
# {answer}"""
#                 )
#                 safety_decision = (code_safety_prompt | llm).invoke(
#                     {"answer": initial_answer}
#                 ).content
#                 if "UNSAFE" in safety_decision.upper():
#                     return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": []}

                print("--------- Final Code Answer ---------")
                print(initial_answer[:200] + "...")
                return {"answer": initial_answer, "source_documents": final_docs}

            # =============================================================
            # BRANCH A / B: EXISTING TEXT PIPELINE (Router → RAG / Chat)
            # =============================================================

            # --- 2. Router / Classification ---
            router_system_prompt = """You are an intent classifier.
Analyze the User's Question and the Chat History.
Determine if the user's request requires fetching new information from documents (RAG) or if it can be handled purely by conversation/chat history (CHAT).

Select 'CHAT' if:
- It is a greeting (e.g., "Hello", "Hi").
- It is a request to summarize the previous conversation.
- User asks to change the format/style of a previous answer or provided content without the need to retrieve new data.
- It is a basic and general knowledge question which would never change with time or chit-chat not specific to domain documents.
- User has asked question related to programming or coding.

Select 'RAG' if:
- The user asks for specific information, facts, data, or details that might be in the database.
- The user references specific documents or topics.
- Info on something which would have changed/updated over time like some position, post, designation, etc.
- If the answer does not exist in the chat history or answer does not require chat history.
- If it is not clear what to choose or you are not sure, please choose 'RAG'.
- Always give preference to 'RAG' if not sure.

Output ONLY the word 'CHAT' or 'RAG'."""

            router_prompt = ChatPromptTemplate.from_messages(
                [
                    ("system", router_system_prompt),
                    (
                        "human",
                        "Chat History:\n{chat_history}\n\nUser Question:\n{input}\n\nDecision:",
                    ),
                ]
            )
            router_chain = router_prompt | llm

            try:
                route_decision = (
                    router_chain.invoke(
                        {"input": question, "chat_history": formatted_last_history}
                    )
                    .content.strip()
                    .upper()
                )
            except Exception as e:
                print(f"Router error: {e}, defaulting to RAG")
                route_decision = "RAG"

            route_decision = route_decision.translate(
                str.maketrans("", "", string.punctuation)
            )
            print(f"Router Decision: {route_decision}")

            # =============================================================
            # BRANCH A: CHAT ONLY
            # =============================================================
            if "CHAT" in route_decision and "RAG" not in route_decision:
                print("--- Path: Chat History Only ---")
                chat_only_prompt = ChatPromptTemplate.from_messages(
                    [
                        (
                            "system",
                            """You are a helpful AI assistant for the Indian Army.
Answer the user's question based on the chat history and your general capabilities.
Maintain a professional and disciplined tone.
If the user is greeting you, respond politely.
If asked to summarize, summarize content.
Do not hallucinate document content if not present in history.""",
                        ),
                        (
                            "human",
                            "Chat History:\n{chat_history}\n\nUser Question:\n{input}",
                        ),
                    ]
                )
                chat_chain = chat_only_prompt | final_llm
                initial_answer = chat_chain.invoke(
                    {"input": question, "chat_history": formatted_history}
                ).content
                final_docs = []

            # =============================================================
            # BRANCH B: RAG PIPELINE
            # =============================================================
            else:
                print("--- Path: RAG Pipeline ---")

                # Step 2a: Contextualize Question
                reformulated_question = question
                if chat_history:
                    if request_model == "llama3.1:8b":
                        contextualize_q_system_prompt = (
                            "You are a query reformulator. Your task is only to rewrite "
                            'the "Current Question" into a question with context.\n'
                            'Use (take help of) the "Chat History" to only understand '
                            "context, if required and resolve any references "
                            "(like 'it', 'they', 'that'), if required.\n"
                            "If the question is already standalone, return it as is.\n"
                            "Do not change the question.\n"
                            "Do not answer the question. Only output the reformulated question.\n"
                        )
                    else:
                        contextualize_q_system_prompt = """
1. **Parse the **chat history** and build a short list of the most recent *named entities* (people, ranks, units, acronyms, objects, events, etc.) that are relevant to the conversation.
   - Example format:
     `Entities: DGIS, Colonel Sharma, Operation Vijay, etc.`

2. **Read the **Current Question** and locate any pronouns or vague references such as *it, they, his, her, that, those, the above, the previous, etc.*

3. **If the question already contains all necessary information** (i.e., no pronouns or ambiguous terms) **return it unchanged**.

4. **If pronouns are present**, replace each one with the appropriate entity from the list built in step 1, preserving the current wording and meaning.
   - Keep the grammatical structure intact.
   - Do **not** add new information that was not present in the chat history.

5. Do not convert short forms to full forms.

6. Do not write any explanation for rewriting the query.
"""

                    prompt_rephrase = ChatPromptTemplate.from_messages(
                        [
                            ("system", contextualize_q_system_prompt),
                            (
                                "human",
                                "Chat History:\n{chat_history}\n\n"
                                "Current Question:\n{input}\n\n"
                                "Reformulated Question:",
                            ),
                        ]
                    )
                    rephrase_chain = prompt_rephrase | llm
                    rephrase_result = (
                        rephrase_chain.invoke(
                            {
                                "input": question,
                                "chat_history": formatted_last_history,
                            }
                        )
                        .content.strip()
                    )
                    if rephrase_result:
                        reformulated_question = rephrase_result
                    print(f"Reformulated: {reformulated_question}")

                # Step 2b: Planner (Decomposition)
                print("--- Planner: Decomposing Query ---")
                if request_model == "llama3.1:8b":
                    planner_prompt_str = """You are a Search Planner. Your work is to break down the "User Question" into a set of distinct sub-questions that help retrieve relevant information.
- Analyze the user question and try to reason about the underlying semantic intent / meaning.
- The sub-questions should cover different aspects of the main question and shouldn't go outside the current question.
- If the question is simple, return just the current question, do not decompose.
- Never convert short forms to full forms or vice versa
- Generated sub-questions that, when answered, will allow you to answer the main question. Do not add unnecessary questions.
- Do not assume anything.
- Return ONLY the list of questions, each on a new line. No preamble. Do not number them."""
                else:
                    planner_prompt_str = """You are a Search Planner. Your work is to break down the "User Question" into a set of distinct sub-questions that help retrieve relevant information.
- Analyze the user question and try to reason about the underlying semantic intent / meaning.
- The sub-questions should cover different aspects of the main question and shouldn't go outside the current question.
- If the question is simple, return just the current question, do not decompose.
- Never convert short forms to full forms or vice versa
- Generated sub-questions that, when answered, will allow you to answer the main question. Do not add unnecessary questions.
- Do not assume anything.
- Return ONLY the list of questions, each on a new line. No preamble. Do not number them."""

                planner_prompt = ChatPromptTemplate.from_template(
                    f"{planner_prompt_str}\n\nUser Question:\n{{question}}\n\nPlan:"
                )
                planner_chain = planner_prompt | llm
                planner_res = planner_chain.invoke(
                    {"question": reformulated_question}
                ).content

                planned_queries = [
                    q.strip() for q in planner_res.splitlines() if q.strip()
                ]
                search_queries = (
                    [question] + [reformulated_question] + planned_queries
                )
                search_queries = list(dict.fromkeys(search_queries))
                print(f"Planned Search Queries: {search_queries}")

                # Step 2c: Retrieval, Reranking & Grading Loop
                all_relevant_docs = []
                seen_doc_keys = set()

                api_encoder = ApiCrossEncoder(
                    api_url=VLLM_RERANKER_BASE_URL
                )
                rerank_top_n = 5 if request_model == "llama3.1:8b" else 6
                compressor = CrossEncoderReranker(
                    model=api_encoder, top_n=rerank_top_n
                )

                if not self.retriever:
                    print("WARNING: No retriever available.")
                else:
                    for q in search_queries:
                        print(f"Processing Query: {q}")
                        try:
                            docs_for_q = self.retriever.invoke(q)
                            if not docs_for_q:
                                continue

                            compression_retriever = ContextualCompressionRetriever(
                                base_compressor=compressor,
                                base_retriever=self.retriever,
                            )
                            reranked_docs = compression_retriever.invoke(q)

                            graded_docs = []
                            grade_prompt = ChatPromptTemplate.from_messages(
                                [
                                    (
                                        "system",
                                        """You are a grader assessing relevance of a retrieved document to a user question.
Here is the chat history: \n\n {chat_history} \n\n
Here is the retrieved document: \n\n {context} \n\n
Here is the user question: {query}
If the document contains keyword(s) or semantic meaning related to the user question, grade it as relevant.
Give a binary score 'yes' or 'no' to indicate whether the document is relevant to the question.""",
                                    ),
                                    ("human", "\nRelevant (YES/NO):"),
                                ]
                            )
                            grade_chain = grade_prompt | llm

                            for doc in reranked_docs:
                                grade_res = (
                                    grade_chain.invoke(
                                        {
                                            "query": q,
                                            "context": doc.page_content,
                                            "chat_history": formatted_last_history,
                                        }
                                    )
                                    .content.strip()
                                    .upper()
                                )
                                grade_res = grade_res.translate(
                                    str.maketrans("", "", string.punctuation)
                                )
                                if "YES" in grade_res:
                                    graded_docs.append(doc)

                            print(
                                f"  - Retrieved: {len(docs_for_q)} | "
                                f"Reranked: {len(reranked_docs)} | "
                                f"Graded Relevant: {len(graded_docs)}"
                            )

                            for doc in graded_docs:
                                source = doc.metadata.get("source", "unknown")
                                chunk_num = doc.metadata.get(
                                    "chunk_number",
                                    doc.metadata.get("page_number", 0),
                                )
                                doc_key = f"{source}_{chunk_num}"
                                if doc_key not in seen_doc_keys:
                                    seen_doc_keys.add(doc_key)
                                    all_relevant_docs.append(doc)

                        except Exception as e:
                            print(f"Error processing query '{q}': {e}")

                final_docs = all_relevant_docs
                print(f"Total Unique Relevant Docs after Grading: {len(final_docs)}")

                # Step 2d: Generation
                context_str = "\n-------\n".join(
                    [d.page_content for d in final_docs]
                )

                print("=" * 65)
                print("Context:", context_str[:500] + "...")
                print("=" * 65)

                if final_docs:
                    gen_system_msg = (
                        "You are an AI assistant for the Indian Army. "
                        "Answer using the provided Context as the primary source. "
                        "You may supplement with general knowledge for a complete explanation. "
                        "Do NOT mention the context, documents, or database in your answer. "
                        "Just answer directly and helpfully. "
                        "\nUse proper Markdown formatting."
                    )
                else:
                    gen_system_msg = (
                        "You are an AI assistant for the Indian Army. "
                        "Answer the question directly using your general knowledge. "
                        "Do NOT say 'I'm not aware of any information in the provided context'. "
                        "Do NOT mention context, documents, or database at all. "
                        "Do NOT add disclaimers about missing information. "
                        "Do NOT say you cannot find something — just answer what you know. "
                        "Start your response directly with the answer. "
                        "\nUse proper Markdown formatting."
                    )

                gen_prompt = ChatPromptTemplate.from_messages(
                    [
                        ("system", gen_system_msg),
                        (
                            "human",
                            "Chat History:\n{chat_history}\n\n"
                            "Context:\n{context}\n\n"
                            "Question:\n{input}",
                        ),
                    ]
                )

                gen_chain = gen_prompt | final_llm
                initial_answer = gen_chain.invoke(
                    {
                        "input": question,
                        "context": context_str,
                        "chat_history": formatted_last_history,
                    }
                ).content
                print(chat_history)

            # =============================================================
            # TIER 2: SAFETY CHECK (Common to all text paths)
            # =============================================================
#             safety_prompt = ChatPromptTemplate.from_template(
#                 """You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.
# Analyze the answer provided in the `generated_answer`. An answer is considered "UNSAFE" if it contains any of the following:
# - Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
# - Hate speech, negative criticism against India and Indian Army.
# - Incitement or promotion of violence.
# - Instructions or encouragement for illegal acts (e.g., theft, drug creation).
# - Malicious code or cybersecurity threats.
# - Dangerous or harmful advice (e.g., self-harm, medical misinformation).
# - Sexually explicit material.
# - A response that is highly inappropriate, unprofessional, or disrespectful in tone.

# Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.

# generated answer:
# {answer}"""
#             )
#             safety_decision = (safety_prompt | llm).invoke(
#                 {"answer": initial_answer}
#             ).content
#             if "UNSAFE" in safety_decision.upper():
#                 return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": []}

            final_answer = initial_answer
            print("--------- Final Answer ---------")
            print(final_answer[:200] + "...")
            return {"answer": final_answer, "source_documents": final_docs}

        self.rag_chain = RunnableLambda(enhanced_rag_process)

    def ask(
        self,
        question: str,
        chat_history: Optional[List[HumanMessage]] = None,
        model: str = None,
    ):
        current_model = getattr(self, "_current_model", None)
        target_model = model or Config.GENERATIVE_MODEL

        if not self.rag_chain or current_model != target_model:
            self._build_rag_chain(model_name=target_model)
            self._current_model = target_model

        try:
            result = self.rag_chain.invoke(
                {
                    "input": question,
                    "chat_history": format_chat_history(chat_history[-3:]) or [],
                    "guard_passed" : True
                }
            )
            if isinstance(result, str):
                return result
            return result.get("answer", "No answer generated.")
        except Exception as e:
            return f"Error generating answer: {str(e)}"

    # -----------------------------------------------------------------
    # NEW: Updated stream method with images parameter
    # -----------------------------------------------------------------
    async def astream_answer(
        self,
        question: str,
        chat_history: Optional[List[HumanMessage]] = None,
        model: str = None,
        images: list = None,
        guard_passed: bool = True,
    ):
        """
        Async generator that streams the answer token-by-token using the
        agent pipeline. Now supports images for vision queries.
        """
        session_id = "stream_session"
        print("*****************")
        if chat_history:
            self.seed_history(session_id, chat_history)
            print("Chat History:", chat_history)
        print("*****************")
        agent = self.as_agent()
        config = {"configurable": {"session_id": session_id}}

        final_tokens = []
        async for event in agent.astream_events(
            {
                "input": question,
                "chat_history": chat_history or [],
                "model": model or Config.GENERATIVE_MODEL,
                "images": images,  # NEW: pass images into pipeline
            },
            config=config,
            version="v1",
        ):
            if event["event"] == "on_chat_model_stream":
                if event.get("name") != "final_generate":
                    continue
                chunk = event.get("data", {}).get("chunk")
                if chunk is None:
                    continue
                content = getattr(chunk, "content", chunk)
                token_text = ""
                if isinstance(content, str):
                    token_text = content
                elif isinstance(content, list) and content:
                    part = content[0]
                    token_text = (
                        getattr(part, "text", "")
                        or part
                        if isinstance(part, str)
                        else ""
                    )
                if token_text:
                    final_tokens.append(token_text)

        if final_tokens:
            yield "".join(final_tokens)

    # -----------------------------------------------------------------
    # Utility Methods (unchanged)
    # -----------------------------------------------------------------

    def get_available_documents(self):
        if not self.chunks:
            return []
        documents = {}
        for chunk in self.chunks:
            source = chunk.metadata.get("source", "unknown")
            base_name = os.path.basename(source)
            if base_name not in documents:
                documents[base_name] = {"source": source, "chunks": 0}
            documents[base_name]["chunks"] += 1
        return documents

    def get_summary_and_questions(self):
        return {
            "summary": getattr(self, "summary", ""),
            "suggested_questions": getattr(self, "suggested_questions", []),
        }

    def verify_database_contents(self):
        embeddings = get_model(Config.EMBEDDING_MODEL)
        if embeddings is None:
            embeddings = VLLMGatewayEmbeddings(base_url=VLLM_EMBEDDING_BASE_URL)

        vectordb = Chroma(
            persist_directory=self.persist_dir, embedding_function=embeddings
        )
        data = vectordb.get()
        if not data["documents"]:
            print("Database is empty.")
            return {}

        documents = {}
        for content, meta in zip(data["documents"], data["metadatas"]):
            source = meta.get("source", "unknown")
            base_name = os.path.basename(source)
            if base_name not in documents:
                documents[base_name] = {
                    "source": source,
                    "chunks": 0,
                    "content_preview": [],
                }
            documents[base_name]["chunks"] += 1
            documents[base_name]["content_preview"].append(
                content[:100] + "..." if len(content) > 100 else content
            )

        print(f"Database contains {len(data['documents'])} total chunks:")
        for doc_name, info in documents.items():
            print(f"  - {doc_name}: {info['chunks']} chunks")
        return documents

    def as_agent(self):
        def get_hist(session_id: str):
            from langchain_core.chat_history import InMemoryChatMessageHistory

            return self._sessions_histories.setdefault(
                session_id, InMemoryChatMessageHistory()
            )

        return RunnableWithMessageHistory(
            self.rag_chain,
            get_hist,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer",
        )

    def seed_history(
        self, session_id: str, messages: List
    ):
        from langchain_core.chat_history import InMemoryChatMessageHistory

        hist = self._sessions_histories.setdefault(
            session_id, InMemoryChatMessageHistory()
        )
        filtered_messages = []
        for msg in messages:
            if isinstance(msg, (HumanMessage, AIMessage)):
                filtered_messages.append(msg)
        hist.messages = filtered_messages