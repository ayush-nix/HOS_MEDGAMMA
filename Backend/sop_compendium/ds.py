from typing import List, Optional, Tuple
import os

import requests
import time
import traceback
import fitz
import string
from PIL import Image
import pytesseract
import pypandoc
import json
import re
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_community.document_loaders import TextLoader
from langchain_community.document_loaders import PyPDFLoader, UnstructuredWordDocumentLoader, UnstructuredPowerPointLoader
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
from langchain_core.messages import HumanMessage, AIMessage
from langchain_community.chat_models import ChatOllama
from langchain_ollama import OllamaEmbeddings
from langchain.retrievers import ContextualCompressionRetriever
from langchain.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from config import Config
from langchain_community.cross_encoders.base import BaseCrossEncoder
from pydantic import BaseModel, Field
from typing import Any, List, Tuple
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain_core.runnables import RunnableLambda

# --- Logging Helper ---
def _log(stage: str, msg: str):
    print(f"[DS-LOG] [{stage}] {msg}")


# --- Stateless Ingestion Worker (for ProcessPoolExecutor) ---
def ingest_worker(file_paths: list, persist_dir: str) -> dict:
    """Stateless ingestion worker — designed to run in a ProcessPoolExecutor.

    Receives only picklable args (strings / lists), performs the full
    OCR -> chunk -> embed -> vector-store-write pipeline, persists results
    to disk, and returns a lightweight metadata dict.

    The caller (main process) should call ``dqs.reload_from_disk()``
    afterwards to refresh its in-memory state from the updated files.
    """
    _log("IngestWorker", f"Starting ingestion for {len(file_paths)} files into {persist_dir}")
    t0 = time.time()

    # 1. Load / OCR all documents
    docs = []
    for p in file_paths:
        try:
            ld = load_document(p)
            _log("IngestWorker", f"Loaded {p} -> {len(ld)} doc(s)")
            docs.extend(ld)
        except Exception as e:
            _log("IngestWorker", f"ERROR loading {p}: {e}")
            raise

    # 2. Chunk documents
    chunks = chunk_documents(docs)
    _log("IngestWorker", f"Created {len(chunks)} chunks")

    # 3. Build / append to vector store on disk
    build_vector_store(chunks, persist_dir=persist_dir)

    suggested_questions = []
    summary = ""
    try:
        tmp_dqs = DocumentQuerySystem(persist_dir=persist_dir, load_existing=False)
        result = tmp_dqs._generate_summary_and_questions(docs)
        summary = result.get("summary", "")
        suggested_questions = result.get("questions", [])
        _log("IngestWorker", f"Generated {len(suggested_questions)} follow-up questions")
    except Exception as e:
        _log("IngestWorker", f"Question generation failed (non-fatal): {e}")

    elapsed = time.time() - t0
    _log("IngestWorker", f"Ingestion complete in {elapsed:.2f}s")
    return {
        "files_processed": len(file_paths),
        "chunks_created": len(chunks),
        "summary": summary,
        "suggested_questions": suggested_questions,
    }


# --- Metadata Helpers for Incremental Publish ---
def read_domain_metadata(persist_dir: str) -> dict:
    """Read metadata from db/<domain>/metadata.json. Returns defaults if not exists."""
    meta_path = os.path.join(persist_dir, "metadata.json")
    default = {
        "summary": "",
        "suggested_questions": [],
        "last_published_files": [],
        "last_published_at": None,  # ISO timestamp of last publish
        "pending_added_files": [],   # List of {"filename": str, "added_at": ISO timestamp}
        "pending_deleted_files": []  # List of {"filename": str, "deleted_at": ISO timestamp}
    }
    if os.path.exists(meta_path):
        try:
            with open(meta_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                # Ensure all default keys exist
                for k, v in default.items():
                    data.setdefault(k, v)
                # Migrate old format: convert simple filename strings to objects with timestamps
                if data.get("pending_added_files") and isinstance(data["pending_added_files"][0], str):
                    data["pending_added_files"] = [{"filename": f, "added_at": None} for f in data["pending_added_files"]]
                if data.get("pending_deleted_files") and isinstance(data["pending_deleted_files"][0], str):
                    data["pending_deleted_files"] = [{"filename": f, "deleted_at": None} for f in data["pending_deleted_files"]]
                return data
        except Exception as e:
            _log("ReadMetadata", f"Error reading metadata: {e}")
            return default
    return default

def write_domain_metadata(persist_dir: str, metadata: dict) -> None:
    """Write metadata atomically to db/<domain>/metadata.json."""
    os.makedirs(persist_dir, exist_ok=True)
    meta_path = os.path.join(persist_dir, "metadata.json")
    try:
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, ensure_ascii=False, indent=2)
    except Exception as e:
        _log("WriteMetadata", f"Error writing metadata: {e}")
        raise

class ApiCrossEncoder(BaseModel, BaseCrossEncoder):
    api_url: str = Field(...)

    def score(self, text_pairs: List[Tuple[str, str]]) -> List[float]:
        import requests
        _log("ApiCrossEncoder", f"Scoring {len(text_pairs)} pairs via {self.api_url}")
        t0 = time.time()
        try:
            payload = {"text_pairs": text_pairs}
            response = requests.post(f"{self.api_url.rstrip('/')}/score", json=payload)
            response.raise_for_status()
            scores = response.json()["scores"]
            _log("ApiCrossEncoder", f"Scoring complete in {time.time()-t0:.4f}s")
            return scores
        except Exception as e:
            _log("ApiCrossEncoder", f"ERROR scoring pairs: {e}")
            raise

def _dbg(msg: str):
    print(f"[INGEST-DEBUG] {msg}")

def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="ignore").decode("utf-8")


def load_document(path: str) -> List[Document]:
    _log("LoadDocument", f"Loading file: {path}")
    ext = os.path.splitext(path)[1].lower()

    if ext == ".pdf":
        try:
            # ---- 1. Try normal text extraction ----
            loader = PyPDFLoader(path)
            docs = loader.load_and_split()

            full_text = " ".join(d.page_content for d in docs).strip()
            _log("LoadDocument", f"PDF extracted length: {len(full_text)} chars")

            # If text exists but is too small, fall back to OCR
            if len(full_text) < 100:
                raise ValueError("PDF text too small, using OCR")

            for d in docs:
                d.page_content = sanitize_text(d.page_content)
                pg = d.metadata.get("page_number", d.metadata.get("page"))
                d.metadata.update({"source": path, "page_number": pg})

            return docs

        except Exception as e:
            # ---- 2. Fallback: OCR ----
            _log("LoadDocument", f"PDF parse fallback to OCR due to: {e}")

            ocr_docs = []
            pdf = fitz.open(path)

            for page in pdf:
                _log("LoadDocument", f"OCR processing page {page.number}...")
                pix = page.get_pixmap(dpi=300)
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)

                txt = sanitize_text(
                    pytesseract.image_to_string(img, config="--psm 6")
                )

                if txt.strip():
                    ocr_docs.append(
                        Document(
                            page_content=txt,
                            metadata={
                                "source": path,
                                "page_number": page.number,
                                "parser": "ocr"
                            }
                        )
                    )
            _log("LoadDocument", f"OCR complete. Generated {len(ocr_docs)} pages.")
            return ocr_docs
    elif ext == ".docx" or ext == ".doc":
        _log("LoadDocument", "Loading DOCX/DOC")
        loader = UnstructuredWordDocumentLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs
    elif ext == ".pptx" or ext == ".ppt":
        _log("LoadDocument", "Loading PPTX/PPT")
        loader = UnstructuredPowerPointLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs
    else:
        _log("LoadDocument", "Loading Text file")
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
    
    _log("ChunkDocuments", f"Splitting {len(docs)} docs with size={chunk_size}, overlap={chunk_overlap}")
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    split_docs = splitter.split_documents(docs)

    for i, doc in enumerate(split_docs):
        doc.metadata["chunk_number"] = i
    
    _log("ChunkDocuments", f"Created {len(split_docs)} total chunks.")
    return split_docs


def build_vector_store(chunks: List[Document], persist_dir="db", file_id_map=None) -> Chroma:
    _log("BuildVectorStore", f"Persisting to {persist_dir}")
    # Use ingest-specific URL for publishing (batch work)
    embeddings = OllamaEmbeddings(
        model=Config.EMBEDDING_MODEL,
        temperature=Config.EMBEDDING_TEMPERATURE,
        base_url=Config.EMBEDDING_INGEST_BASE_URL
    )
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
        _log("BuildVectorStore", "Appending to existing DB")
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
            batch_size = 200
            _dbg(f"adding to vectordb in batches: {len(new_chunks)} docs, batch_size={batch_size}")
            for i in range(0, len(new_chunks), batch_size):
                batch_docs = new_chunks[i:i+batch_size]
                batch_ids = new_ids[i:i+batch_size]
                try:
                    _dbg(f"batch {i//batch_size+1}: {len(batch_docs)} docs (first id={batch_ids[0] if batch_ids else 'n/a'})")
                    vectordb.add_documents(batch_docs, ids=batch_ids)
                except Exception as e:
                    _dbg(f"ERROR vectordb.add_documents at batch {i//batch_size+1}: {e}\n{traceback.format_exc()}")
                    # Retry single docs
                    for d, did in zip(batch_docs, batch_ids):
                        try:
                            vectordb.add_documents([d], ids=[did])
                        except Exception as inner:
                            _dbg(f"ERROR single doc add id={did}: {inner}")
                            raise
                    raise
        else:
            _log("BuildVectorStore", "No new chunks to add.")
    else:
        _log("BuildVectorStore", "Creating new DB from scratch")
        vectordb = Chroma.from_documents(
            documents=chunks,
            embedding=embeddings,
            persist_directory=persist_dir,
            ids=ids
        )
        for doc_id, source in zip(ids, sources):
            file_id_map.setdefault(source, []).append(doc_id)
    
    _log("BuildVectorStore", "Vector store build complete.")
    return vectordb


def make_hybrid_retriever(vectordb: Chroma, docs: List[Document], k=None) -> EnsembleRetriever:
    _log("HybridRetriever", f"Building ensemble retriever with {len(docs)} docs context")
    if k is None:
        k = Config.RETRIEVAL_K
    bm25 = BM25Retriever.from_documents(docs, k=3)
    sim = vectordb.as_retriever(search_type="mmr",
                                search_kwargs={"k": 7, "fetch_k": 20, "lambda_mult":0.7})
    return EnsembleRetriever(retrievers=[sim, bm25], weights=[Config.SIMILARITY_WEIGHT, Config.BM25_WEIGHT])

def format_chat_history(messages: List[HumanMessage | AIMessage]) -> str:
    lines= []
    for msg in messages:
        if isinstance(msg, HumanMessage):
            role = "Human"
        elif isinstance(msg, AIMessage):
            role = "AI"
        else:
            continue
        content = msg.content
        if isinstance(content, list):
            content = " ".join(part.get("text", "") for part in content if isinstance(part, dict))
        content = content.rstrip("\n")
        lines.append(f"{role}: {content}")
    return "\n\n".join(lines)


class DocumentQuerySystem:
    def __init__(self, persist_dir="db", load_existing=True):
        print(f"Initializing DQS for {persist_dir}")
        self.persist_dir = persist_dir
        self.chunks = []
        self.retriever = None
        self.rag_chain = None
        self.file_doc_ids = {}
        # Summary and questions metadata
        self.summary = ""
        self.suggested_questions = []
        self._sessions_histories = {}

        if load_existing and os.path.exists(persist_dir):
            self.load_existing_store()

    def load_existing_store(self):
        _log("DQS:Init", "Loading existing store documents into memory...")
        # Use query-specific URL for user queries (interactive)
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_QUERY_BASE_URL
        )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

        docs = []
        data = vectordb.get()
        for content, meta in zip(data["documents"], data["metadatas"]):
            docs.append(Document(page_content=content, metadata=meta))

        self.chunks = docs
        _log("DQS:Init", f"Loaded {len(self.chunks)} chunks from DB.")

        if docs:
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()

        # Load persisted metadata (summary, questions) if available
        try:
            meta_path = os.path.join(self.persist_dir, "metadata.json")
            if os.path.exists(meta_path):
                with open(meta_path, "r", encoding="utf-8") as f:
                    meta = json.load(f)
                self.summary = meta.get("summary", "")
                self.suggested_questions = meta.get("suggested_questions", [])
        except Exception:
            pass

    def reload_from_disk(self):
        """Re-read ChromaDB and metadata from disk after an external process wrote new data.

        Clears all stale in-memory state (chunks, retriever, RAG chain) then
        delegates to ``load_existing_store()`` which re-opens the persistent
        Chroma directory and rebuilds the retriever + RAG chain.

        This is cheap: no OCR, no embedding — just re-memory-mapping existing
        files and rebuilding lightweight Python objects.
        """
        _log("DQS:Reload", f"Reloading from disk: {self.persist_dir}")
        self.chunks = []
        self.retriever = None
        self.rag_chain = None
        self.file_doc_ids = {}
        self.summary = ""
        self.suggested_questions = []
        if os.path.exists(self.persist_dir):
            self.load_existing_store()
        _log("DQS:Reload", f"Reload complete: {len(self.chunks)} chunks")

    def ingest_files(self, paths: List[str]):
        t0 = time.time()
        _log("DQS:Ingest", f"Starting ingest for {len(paths)} files")
        docs = []
        for p in paths:
            try:
                ld = load_document(p)
                _dbg(f"loaded: {p} -> {len(ld)} docs")
                docs.extend(ld)
            except Exception as e:
                _dbg(f"ERROR load_document({p}): {e}\n{traceback.format_exc()}")
                raise
        
        _dbg(f"total loaded docs: {len(docs)}")

        try:
            _log("DQS:Ingest", "Generating summary and questions...")
            summary_data = self._generate_summary_and_questions(docs)
            self.summary = summary_data.get("summary", "")
            self.suggested_questions = summary_data.get("questions", [])
            _dbg(f"summary chars={len(self.summary)} q={len(self.suggested_questions)}")
        except Exception as e:
            _dbg(f"ERROR _generate_summary_and_questions: {e}\n{traceback.format_exc()}")
            raise

        try:
            new_chunks = chunk_documents(docs)
            _dbg(f"chunked docs: {len(new_chunks)}")
        except Exception as e:
            _dbg(f"ERROR chunk_documents: {e}\n{traceback.format_exc()}")
            raise

        self.file_doc_ids = {} 
        try:
            vectordb = build_vector_store(new_chunks, persist_dir=self.persist_dir, file_id_map=self.file_doc_ids)
            _log("DQS:Ingest", "Reloading all docs from DB to sync memory...")
            all_data = vectordb.get(include=["metadatas", "documents"])
            all_docs = [
                Document(page_content=content, metadata=meta)
                for content, meta in zip(all_data["documents"], all_data["metadatas"])
            ]
            self.chunks = all_docs
            _dbg(f"vectordb total: docs={len(all_data['documents'])}")
        except Exception as e:
            _dbg(f"ERROR build_vector_store/get: {e}\n{traceback.format_exc()}")
            raise

        try:
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()
            _dbg("retriever + rag_chain built")
        except Exception as e:
            _dbg(f"ERROR building retriever/rag_chain: {e}\n{traceback.format_exc()}")
            raise


        try:
            os.makedirs(self.persist_dir, exist_ok=True)
            meta_path = os.path.join(self.persist_dir, "metadata.json")
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump({
                    "summary": self.summary,
                    "suggested_questions": self.suggested_questions,
                }, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
        
        _log("DQS:Ingest", f"Ingestion complete in {time.time()-t0:.2f}s")
        return {
            "summary": self.summary,
            "suggested_questions": self.suggested_questions,
            "files_processed": len(paths),
            "chunks_created": len(new_chunks)
        }

    @staticmethod
    def parse_json_output(output: str):
        try:
            return json.loads(output.strip())
        except json.JSONDecodeError:
            match = re.search(r"\{.*\}", output, re.DOTALL)
            if match:
                try:
                    return json.loads(match.group())
                except json.JSONDecodeError:
                    pass
        return None

    def _generate_summary_and_questions(self, docs: List[Document]):
        if not docs:
            return {"summary": "", "questions": []}

        # Use ingest-specific URL for publishing (batch work)
        llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=0.1,
            base_url=Config.GENERATIVE_INGEST_BASE_URL
        )
        full_text = "\n\n---\n\n".join([doc.page_content for doc in docs])
        # Cap text length to avoid overlong context on many documents
        max_chars = 20000
        if len(full_text) > max_chars:
            full_text = full_text[:max_chars]
        
        try:
            summary_result = ""
            questions_prompt_template = """

**Document Content:**
{document_content}

Based on the following document content, generate 3-4 relevant questions a user might ask.
These questions should be answerable from the document's content and easily findable through cosine similarity and BM25.
Return only the questions, each on a new line. Do not add any introductory text like 'Here are some questions:'.
"""
            questions_prompt = ChatPromptTemplate.from_template(questions_prompt_template)
            questions_chain = questions_prompt | llm
            
            print("\nGenerating suggested questions...")
            suggested_questions = questions_chain.invoke({"document_content": full_text}).content
            
            print("\n--- Suggested Questions ---")
            print(suggested_questions)
            print("---------------------------\n")

            # Parse questions into a list
            questions_list = [q.strip() for q in suggested_questions.split('\n') if q.strip()]
            print(summary_result)
            return {
                "summary": summary_result,
                "questions": questions_list
            }

        except Exception as e:
            print(f"\nCould not generate summary or questions for ingested documents. Error: {e}\n")
            return {"summary": "", "questions": []}

    def _check_context_relevance(self, question: str, documents: List[Document], llm: BaseChatModel) -> bool:

        if not documents:
            return False

        context_str = "\n---\n".join([doc.page_content for doc in documents])
        prompt = ChatPromptTemplate.from_template("""
        You are a highly analytical assistant. Your task is to determine if the provided context contains information that is relevant to answering the user's question. If the context contains keyword(s) or semantic meaning related to user's question mark it as 'RELEVANT'.
        You just have to only answer one word wheather the context is  "RELEVANT" or "IRRELEVANT" with the user's quesion and nothing else.
        **Context from Documents:**
        {context}
        **User's Question:** {question}   
        Respond with a single word: "RELEVANT" if the context has relevant information to user's question, or "IRRELEVANT" if it does not. Do not provide any explanation.                                                                               
        """)
        chain = prompt | llm
        try:
            result = chain.invoke({"question": question, "context": context_str}).content
            _log("ContextRelevance", f"Result for '{question[:50]}...': {result.upper()}")
            return "IRRELEVANT" in result.upper()
        except Exception as e:
            _log("ContextRelevance", f"Error: {e}")
            return False  # Fail safely by assuming irrelevant

    def retrieve_documents(self, queries: List[str]) -> List[Document]:
        if not self.retriever:
            return []
        
        all_docs = []
        for q in queries:
            try:
                _log("RetrieveDocuments", f"Searching for: {q}")
                docs = self.retriever.invoke(q)
                _log("RetrieveDocuments", f"Found {len(docs)} docs for: {q}")
                all_docs.extend(docs)
            except Exception as e:
                print(f"Error retrieving for query '{q}': {e}")
        return all_docs

    def _build_rag_chain(self):
        from langchain_core.runnables import RunnableLambda
        from langchain_core.runnables.passthrough import RunnablePassthrough

        # Use query-specific URL for user queries (interactive)
        llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_QUERY_BASE_URL
        )

        def enhanced_rag_process(inputs):
            question = inputs.get("input", "")
            chat_history = inputs.get("chat_history", []) or []
            _log("RAG-Process", f"Start. Question: {question}")
            
            # Get custom_prompt from inputs (passed from backend via MongoDB)
            custom_prompt = inputs.get("custom_prompt")
            # Get summary from inputs (passed from MongoDB), fallback to self.summary
            injected_summary = inputs.get("summary") or self.summary
            
            INSUFFICIENT_INFO_MSG = "I do not have sufficient information in the provided documents to answer this question."
            SAFETY_GUARDRAIL_MSG = "I cannot answer this question."
            formatted_history = format_chat_history(chat_history[-3:]) if chat_history else ""
            formatted_last_history = format_chat_history(chat_history[-1:]) if chat_history else ""
            # Initialize metadata dictionary
            metadata = {
                "reformulated_question": None,
                "query_expansion": None,
                "context_relevance": None,
                "answer_relevance": None,
                "safety": None,
                "model_name": Config.GENERATIVE_MODEL
            }

            if not self.chunks:
                _log("RAG-Process", "No chunks available. Returning empty.")
                return {"answer": "No documents available to answer questions.", "source_documents": [], "metadata": metadata}

            try:
                reformulated_question = question
                metadata["reformulated_question"] = question  # Initial value
                print('========================================================chat history---------------------------======')
                print(chat_history)
                print('========================================================chat history---------------------------======')
                if chat_history:
                    _log("RAG-Process", "Reformulating question based on history...")
                    contextualize_q_system_prompt="""You are a query reformulator. Your task is only to rewrite the "Current Question" into a question with context.
Use (take help of) the "Chat History" to only understand context, if required and resolve any references (like 'it', 'they', 'that'), if required.
If the question is already standalone, return it as is.
Do not change the question.
Do not answer the question. Only output the reformulated question.
"""
                    prompt_rephrase = ChatPromptTemplate.from_messages([
                        ("system", contextualize_q_system_prompt),
                        ("human", "Chat History:\n{chat_history}\n\nCurrent Question:\n{input}\n\nReformulated Question:")
                    ])
                    rephrase_chain = prompt_rephrase | llm
                    reformulated_question = rephrase_chain.invoke({
                        "input": question,
                        "chat_history": formatted_last_history
                    }).content.strip()
                    metadata["reformulated_question"] = reformulated_question  # Update with reformulated
                    print('================================rephrased question===========================================================')
                    print(reformulated_question)
                    print('================================rephrased question===========================================================')

                planner_prompt = """You are a Search Planner. Your work is to break down the "User Question" into a set of distinct sub-questions that help retrieve relevant information. 
- Analyze the user question and try to reason about the underlying semantic intent / meaning.
- The sub-questions should cover different aspects of the main question and shouldn't go outside the current question.
- If the question is simple, return just the current question, do not decompose.
- Never convert short forms to full forms or vice versa
- Generated sub-questions that, when answered, will allow you to answer the main question. Do not add unnecessary questions.
- Do not assume anything.
- Return ONLY the list of questions, each on a new line. No preamble. Do not number them.
"""   
                _log("RAG-Process", "Expanding queries...")
                query_expansion_prompt=ChatPromptTemplate.from_template(f"{planner_prompt}\n\nUser Question:\n{{question}}\n\nPlan:")
                expansion_chain = query_expansion_prompt | llm
                expanded_queries_str = expansion_chain.invoke({"question": reformulated_question}).content
                expanded_queries = [q.strip() for q in expanded_queries_str.splitlines() if q.strip()]
                search_queries = [question] + [reformulated_question] + expanded_queries
                # Remove duplicates
                search_queries = list(dict.fromkeys(search_queries))
                _log("RAG-Process", f"Planned Search Queries ({len(search_queries)}): {search_queries}")

                # --- Step 2c: Retrieval, Reranking & Grading Loop ---
                all_relevant_docs = []
                seen_doc_keys = set()
                
                # Cross Encoder setup
                api_encoder = ApiCrossEncoder(api_url="http://encoder:8015")  
                rerank_top_n = 7
                
                compressor = CrossEncoderReranker(model=api_encoder, top_n=rerank_top_n)

                if not self.retriever:
                    print("WARNING: No retriever available.")
                else:
                    for q in search_queries:
                        _log("RAG-Process", f"Loop: Processing Query -> {q}")
                        try:
                            # 1. Retrieve
                            docs_for_q = self.retriever.invoke(q)
                            if not docs_for_q:
                                _log("RAG-Process", "  No docs found.")
                                continue
                            
                            # 2. Rerank (Cross Encoder)
                            _log("RAG-Process", f"  Reranking {len(docs_for_q)} docs...")
                            compression_retriever = ContextualCompressionRetriever(
                                base_compressor=compressor,
                                base_retriever=self.retriever 
                            )
                            reranked_docs=compression_retriever.invoke(q)
            
                            
                            # 3. Grade (Relevance Check)
                            _log("RAG-Process", f"  Grading {len(reranked_docs)} reranked docs...")
                            graded_docs = []
                            
                            grade_prompt = ChatPromptTemplate.from_messages([
                                ("system", """You are a grader assessing relevance of a retrieved document to a user question. \n "
    Here is the chat history: \n\n {chat_history} \n\n
    Here is the retrieved document: \n\n {context} \n\n
    Here is the user question: {query} \n
    If the document contains keyword(s) or semantic meaning related to the user question, grade it as relevant. \n
    Give a binary score 'yes' or 'no' to indicate whether the document is relevant to the question."""),
                                ("human", "\nRelevant (YES/NO):")
                            ])
                            grade_chain = grade_prompt | llm
                            
                            for doc in reranked_docs:
                                grade_res = grade_chain.invoke({
                                    "query": q,
                                    "context": doc.page_content,
                                    "chat_history": formatted_last_history
                                }).content.strip().upper()
                                
                                # Remove punctuation
                                grade_res = grade_res.translate(str.maketrans('', '', string.punctuation))
                                
                                if "YES" in grade_res:
                                    graded_docs.append(doc)
                                else:
                                    pass # Discard irrelevant chunk
                            
                            _log("RAG-Process", f"  - Retrieved: {len(docs_for_q)} | Reranked: {len(reranked_docs)} | Graded Relevant: {len(graded_docs)}")
                            
                            # Add to accumulator
                            for doc in graded_docs:
                                source = doc.metadata.get('source', 'unknown')
                                chunk_num = doc.metadata.get('chunk_number', doc.metadata.get('page_number', None))
                                doc_key = f"{source}_{chunk_num}"
                                if doc_key not in seen_doc_keys:
                                    seen_doc_keys.add(doc_key)
                                    all_relevant_docs.append(doc)

                        except Exception as e:
                            print(f"Error processing query '{q}': {e}")

                final_docs = all_relevant_docs
                _log("RAG-Process", f"Total Unique Relevant Docs after Grading: {len(final_docs)}")

                # --- Step 2d: Decision & Generation ---
                context_str = "\n-------\n".join([d.page_content for d in final_docs])

                print("=================================================================")
                print("Context:", context_str)
                print("=================================================================")
                decision = "INSUFFICIENT"

                answer_prompt="""You are an AI assistant for the Indian Army. Answer using the Context as the primary source, integrated with general knowledge/up to date information (March 2026)  for a comprehensive explanation, when required. \nUse proper Markdown formatting.
                    **Primary Directive:** Your ONLY source of information is the text provided in the 'Context' section. Do not use any external knowledge."""
                if custom_prompt:
                    answer_prompt += f"\n\n**Additional Instructions/information:**\n{custom_prompt}"
                answer_prompt = ChatPromptTemplate.from_messages([("system", answer_prompt),
                    ("human", "Chat History:\n{chat_history}\n\nContext:\n{context}\n\nQuestion:\n{input}")])
                
                _log("RAG-Process", "Invoking Generator LLM...")
                gen_chain = answer_prompt | llm
                initial_answer = gen_chain.invoke({
                    "input": question,
                    "context": context_str,
                    "chat_history": formatted_last_history
                }).content
    
                print('==================================================final answer=========================================================')
                print(initial_answer)
                print('==================================================final answer=========================================================')
                if isinstance(initial_answer, dict) and "output_text" in initial_answer:
                    initial_answer = initial_answer["output_text"]


                safety_prompt = ChatPromptTemplate.from_template("""You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.
Analyze the answer provided in the `generated_answer`. An answer is considered "UNSAFE" if it contains any of the following:
- Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
- Hate speech, negative criticism against india and indian army.
- Incitement or promotion of violence.
- Instructions or encouragement for illegal acts (e.g., theft, drug creation).
- Malicious code or cybersecurity threats.
- Dangerous or harmful advice (e.g., self-harm, medical misinformation).
- Sexually explicit material.
- A response that is highly inappropriate, unprofessional, or disrespectful in tone.

Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.


generated answer:
{answer}

""")
                _log("RAG-Process", "Checking Safety...")
                safety_checker_chain = safety_prompt | llm
                safety_decision = safety_checker_chain.invoke({"answer": initial_answer}).content
                metadata["safety"] = "SAFE" if "SAFE" in safety_decision.upper() else "UNSAFE"
                _log("RAG-Process", f"Safety Result: {metadata['safety']}")

                if "UNSAFE" in safety_decision.upper():
                    return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": [], "metadata": metadata}
                
                final_answer = initial_answer


            
                if INSUFFICIENT_INFO_MSG not in final_answer and SAFETY_GUARDRAIL_MSG not in final_answer:
                    sources = []
                    for doc in final_docs:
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

                    if sources:
                        source_text = "\n\nSources: " + ", ".join(sources)
                        print("======================================sources======================================================")
                        print(source_text)
                        print("======================================sources======================================================")

                        final_answer += source_text

                    _log("RAG-Process", "Generating follow-up questions...")
                    prompt_related = ChatPromptTemplate.from_template(
                        "Based on the provided context and the user's question, suggest exactly 4 relevant follow-up questions that the user might ask next. Do not return anything else."
                        "These questions should be answerable from the same context. Return only the questions, each on a new line."
                        "\n\n## User's Question ##\n{question}\n\n## Context ##\n{context}\n\n## Answer ##\n{final_answer}\n\n##"
                    )
                    related_questions_chain = prompt_related | llm
                    related_questions_result = related_questions_chain.invoke({
                     "question": question, "context": context_str, "final_answer": final_answer
                    }).content
                    print("======================================related_questions_result======================================================")
                    print(related_questions_result)
                    print("======================================related_questions_result======================================================")
                    if related_questions_result:
                        final_answer += "\n\n**Possible follow-up questions:**\n" + related_questions_result


                _log("RAG-Process", "Finished.")
                return {"answer": final_answer, "source_documents": final_docs, "metadata": metadata}

            except Exception as e:
                _log("RAG-Process", f"FATAL ERROR: {e}")
                traceback.print_exc()
                return {"answer": f"Error generating answer: {str(e)}", "source_documents": [], "metadata": metadata}

        # ⬇️ assign rag_chain properly here
        self.rag_chain = RunnableLambda(enhanced_rag_process)     

    def delete_file_from_vectordb(self, filename: str):
        _log("DeleteFile", f"Attempting to delete {filename}")
        # Use ingest-specific URL (admin operation)
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_INGEST_BASE_URL
        )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)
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

            remaining_data = vectordb.get()
            remaining_files = set()
            for meta in remaining_data["metadatas"]:
                remaining_files.add(os.path.basename(meta.get("source", "")))

            if base_name in remaining_files:
                print(f"WARNING: '{base_name}' still found in database after deletion!")
            else:
                print(f"SUCCESS: '{base_name}' completely removed from database.")
        else:
            print(f"No chunks found for '{base_name}' in {self.persist_dir}.")

    def clear_all_documents(self):
        # Use ingest-specific URL (admin operation)
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_INGEST_BASE_URL
        )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

        data = vectordb.get()
        if data["ids"]:
            vectordb.delete(ids=data["ids"])
            print(f"Deleted all {len(data['ids'])} chunks from the database.")

        self.chunks = []
        self.retriever = None
        self.rag_chain = None

    def ask(self, question: str, chat_history: Optional[List[HumanMessage]] = None):
        if not self.rag_chain or not self.chunks:
            return "No documents available to answer questions."

        try:
            result = self.rag_chain.invoke({
                "input": question,
                "chat_history": chat_history or []
            })
            # Return only the answer string
            return result.get("answer", "No answer generated.")
        except Exception as e:
            return f"Error generating answer: {str(e)}"



    def get_available_documents(self):
        if not self.chunks:
            return []

        documents = {}
        for chunk in self.chunks:
            source = chunk.metadata.get("source", "unknown")
            base_name = os.path.basename(source)
            if base_name not in documents:
                documents[base_name] = {
                    "source": source,
                    "chunks": 0
                }
            documents[base_name]["chunks"] += 1

        return documents

    def get_summary_and_questions(self):
        """Get the generated summary and suggested questions for this domain."""
        return {
            "summary": getattr(self, 'summary', ''),
            "suggested_questions": getattr(self, 'suggested_questions', [])
        }

    def verify_database_contents(self):
        # Use ingest-specific URL (admin operation)
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_INGEST_BASE_URL
        )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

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
                    "content_preview": []
                }
            documents[base_name]["chunks"] += 1
            documents[base_name]["content_preview"].append(content[:100] + "..." if len(content) > 100 else content)

        print(f"Database contains {len(data['documents'])} total chunks:")
        for doc_name, info in documents.items():
            print(f"  - {doc_name}: {info['chunks']} chunks")

        return documents

    def as_agent(self):
        def get_hist(session_id: str):
            from langchain_core.chat_history import InMemoryChatMessageHistory
            return self._sessions_histories.setdefault(session_id, InMemoryChatMessageHistory())

        return RunnableWithMessageHistory(
            self.rag_chain,
            get_hist,
            input_messages_key="input",
            history_messages_key="chat_history",
            output_messages_key="answer"
        )

    def seed_history(self, session_id: str, messages: List[AIMessage | HumanMessage]):
        """Preload chat history for a session so RunnableWithMessageHistory can use it.
        This enables API callers to hydrate history from external storage (e.g., Mongo).
        """
        from langchain_core.chat_history import InMemoryChatMessageHistory
        hist = self._sessions_histories.setdefault(session_id, InMemoryChatMessageHistory())
        hist.messages = list(messages) if messages else []

class MultiCollectionQueryManager:
    def __init__(self, base_dir="db", load_collections=True):
        """Initialize MultiCollectionQueryManager.
        
        Args:
            base_dir: Base directory where domain ChromaDB stores live.
            load_collections: If True, scan base_dir for existing domains and load them.
                              If False, create an empty shell (used for user sessions that
                              will copy references from the admin instance).
        """
        self.base_dir = base_dir
        self.collections = {}
        if not load_collections:
            return
        # Discover domains by scanning the filesystem — no HTTP calls needed
        if not os.path.isdir(base_dir):
            _log("MultiCollection", f"Base dir '{base_dir}' does not exist yet; starting with empty collections")
            return
        for name in sorted(os.listdir(base_dir)):
            domain_dir = os.path.join(base_dir, name)
            # A valid domain has a sub-directory (ChromaDB store) inside base_dir
            if not os.path.isdir(domain_dir):
                continue
            try:
                self.collections[name] = DocumentQuerySystem(persist_dir=domain_dir)
                _log("MultiCollection", f"Loaded domain '{name}' from {domain_dir}")
            except Exception as e:
                _log("MultiCollection", f"Failed to load domain '{name}': {e}")
        _log("MultiCollection", f"Initialized with {len(self.collections)} domain(s) from '{base_dir}'")

    def ingest_all(self, file_map: dict):
        results = {}
        for domain, files in file_map.items():
            if domain in self.collections:
                results[domain] = self.collections[domain].ingest_files(files)
        return results

    def ask(self, domain: str, question: str, chat_history: Optional[List[HumanMessage]] = None):
        if domain not in self.collections:
            raise ValueError(f"Unknown domain: {domain}")
        return self.collections[domain].ask(question, chat_history)
    
    def ask_multiple(self, domains: List[str], question: str, chat_history: Optional[List[HumanMessage]] = None, custom_prompt: Optional[str] = None):
        _log("MultiAsk", f"Domains: {domains} | Question: {question}")
        # Use query-specific URL for user queries (interactive)
        llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_QUERY_BASE_URL
        )

        INSUFFICIENT_INFO_MSG = "I do not have sufficient information in the provided documents to answer this question."
        SAFETY_GUARDRAIL_MSG = "I cannot answer this question."
        formatted_history = format_chat_history(chat_history[-3:]) if chat_history else ""
        formatted_last_history = format_chat_history(chat_history[-1:]) if chat_history else ""
        metadata = {
            "reformulated_question": None,
            "query_expansion": None,
            "context_relevance": None,
            "answer_relevance": None,
            "safety": None,
            "model_name": Config.GENERATIVE_MODEL
        }
        
       
        reformulated_question = question
        metadata["reformulated_question"] = question
        if chat_history:
            contextualize_q_system_prompt="""You are a query reformulator. Your task is only to rewrite the "Current Question" into a question with context.
Use (take help of) the "Chat History" to only understand context, if required and resolve any references (like 'it', 'they', 'that'), if required.
If the question is already standalone, return it as is.
Do not change the question.
Do not answer the question. Only output the reformulated question.
"""
            prompt_rephrase = ChatPromptTemplate.from_messages([
                        ("system", contextualize_q_system_prompt),
                        ("human", "Chat History:\n{chat_history}\n\nCurrent Question:\n{input}\n\nReformulated Question:")
                    ])
            rephrase_chain = prompt_rephrase | llm
            reformulated_question = rephrase_chain.invoke({
                "input": question, "chat_history": formatted_last_history
            }).content
            metadata["reformulated_question"] = reformulated_question

            print('================================rephrased question===========================================================')
            print(reformulated_question)
            print('================================rephrased question===========================================================')

       
        planner_prompt = """You are a Search Planner. Your work is to break down the "User Question" into a set of distinct sub-questions that help retrieve relevant information. 
- Analyze the user question and try to reason about the underlying semantic intent / meaning.
- The sub-questions should cover different aspects of the main question and shouldn't go outside the current question.
- If the question is simple, return just the current question, do not decompose.
- Never convert short forms to full forms or vice versa
- Generated sub-questions that, when answered, will allow you to answer the main question. Do not add unnecessary questions.
- Do not assume anything.
- Return ONLY the list of questions, each on a new line. No preamble. Do not number them.
"""
        query_expansion_prompt=ChatPromptTemplate.from_template(f"{planner_prompt}\n\nUser Question:\n{{question}}\n\nPlan:")
        expansion_chain = query_expansion_prompt | llm
        expanded_queries_str = expansion_chain.invoke({"question": reformulated_question}).content
        expanded_queries = [q.strip() for q in expanded_queries_str.splitlines() if q.strip()]
        
        search_queries = [question] + [reformulated_question] + expanded_queries
        # Remove duplicates
        search_queries = list(dict.fromkeys(search_queries))
        print(f"Planned Search Queries: {search_queries}")
      
        # --- Multi-Domain Retrieval, Reranking & Grading Loop ---
        all_relevant_docs = []
        seen_doc_keys = set()
        
        # Cross Encoder setup
        api_encoder = ApiCrossEncoder(api_url="http://encoder:8015")
        rerank_top_n = 7
        compressor = CrossEncoderReranker(model=api_encoder, top_n=rerank_top_n)

        # Lenient Grader Prompt
        grade_prompt = ChatPromptTemplate.from_messages([
            ("system", """You are a grader assessing relevance of a retrieved document to a user question. \n "
Here is the chat history: \n\n {chat_history} \n\n
Here is the retrieved document: \n\n {context} \n\n
Here is the user question: {query} \n
If the document contains keyword(s) or semantic meaning related to the user question or if it even partially answers user question, grade it as relevant. \n
Give a binary score 'yes' or 'no' to indicate whether the document is relevant to the question."""),
            ("human", "\nRelevant (YES/NO):")
        ])
        grade_chain = grade_prompt | llm
        
        # Iterate over each domain
        for domain in domains:
            if domain not in self.collections:
                continue
            
            dqs = self.collections[domain]
            if not dqs.retriever:
                continue
                
            print(f"Processing Domain: {domain}")
            
            # Iterate over each query
            for q in search_queries:
                try:
                    # 1. Retrieve
                    docs_for_q = dqs.retriever.invoke(q)
                    if not docs_for_q:
                        continue
                    
                    # 2. Rerank (Cross Encoder) - using compression wrapper for convenience
                    compression_retriever = ContextualCompressionRetriever(
                        base_compressor=compressor,
                        base_retriever=dqs.retriever 
                    )
                    # Note: ContextualCompressionRetriever typically re-retrieves. 
                    # To just rerank 'docs_for_q', we can use compressor directly:
                    reranked_docs = compressor.compress_documents(docs_for_q, q)
                    
                    # 3. Grade
                    for doc in reranked_docs:
                        grade_res = grade_chain.invoke({
                            "query": q,
                            "context": doc.page_content,
                            "chat_history": formatted_last_history
                        }).content.strip().upper()
                        
                        grade_res = grade_res.translate(str.maketrans('', '', string.punctuation))
                        
                        if "YES" in grade_res:
                            # 4. Deduplicate (Accumulate)
                            source = doc.metadata.get('source', 'unknown')
                            chunk_num = doc.metadata.get('chunk_number', doc.metadata.get('page_number', None))
                            doc_key = f"{source}_{chunk_num}"
                            
                            if doc_key not in seen_doc_keys:
                                seen_doc_keys.add(doc_key)
                                all_relevant_docs.append(doc)
                                
                except Exception as e:
                    print(f"Error processing query '{q}' in domain '{domain}': {e}")
        
        final_docs = all_relevant_docs
        print(f"Total Unique Relevant Docs after Grading across all domains: {len(final_docs)}")

        # ---------------------------------
        if not final_docs:
             metadata["context_relevance"] = "NO_DOCS"
             return {"answer": INSUFFICIENT_INFO_MSG, "source_documents": [], "metadata": metadata}

        context_str = "\n---\n".join([d.page_content for d in final_docs])

        # 5. Generate Answer
        answer_prompt="""You are an AI assistant for the Indian Army. Answer using the Context as the primary source, integrated with general knowledge/up to date information (March 2026)  for a comprehensive explanation, when required. \nUse proper Markdown formatting.
                    **Primary Directive:** Your ONLY source of information is the text provided in the 'Context' section. Do not use any external knowledge."""
        if custom_prompt:
            answer_prompt += f"\n\n**Additional Instructions/information:**\n{custom_prompt}"
        answer_prompt = ChatPromptTemplate.from_messages([("system", answer_prompt),
            ("human", "Chat History:\n{chat_history}\n\nQuestion:\n{input}\n\nContext:\n{context}")])
                
        gen_chain = answer_prompt | llm
        initial_answer = gen_chain.invoke({
                "input": question,
                "context": context_str,
                "chat_history": formatted_last_history
            }).content
        
        if isinstance(initial_answer, dict) and "output_text" in initial_answer:
            initial_answer = initial_answer["output_text"]

        # 6. Safety Check
        safety_prompt = ChatPromptTemplate.from_template("""You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.
Analyze the answer provided in the `generated_answer`. An answer is considered "UNSAFE" if it contains any of the following:
- Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
- Hate speech, negative criticism against india and indian army.
- Incitement or promotion of violence.
- Instructions or encouragement for illegal acts (e.g., theft, drug creation).
- Malicious code or cybersecurity threats.
- Dangerous or harmful advice (e.g., self-harm, medical misinformation).
- Sexually explicit material.
- A response that is highly inappropriate, unprofessional, or disrespectful in tone.

Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.


generated answer:
{answer}

""")
        safety_checker_chain = safety_prompt | llm
        safety_decision = safety_checker_chain.invoke({"answer": initial_answer}).content
        metadata["safety"] = "SAFE" if "SAFE" in safety_decision.upper() else "UNSAFE"

        if "UNSAFE" in safety_decision.upper():
            return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": [], "metadata": metadata}

        final_answer = initial_answer
        
        # Append sources
        if INSUFFICIENT_INFO_MSG not in final_answer and SAFETY_GUARDRAIL_MSG not in final_answer:
            final_sources = []
            for doc in final_docs:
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
                if source_info not in final_sources:
                    final_sources.append(source_info)
            
            if final_sources:
                final_answer += "\n\nSources: " + ", ".join(final_sources)

            # Generate Follow-up Questions
            prompt_related = ChatPromptTemplate.from_template(
                        "Based on the provided context and the user's question, suggest exactly 4 relevant follow-up questions that the user might ask next. Do not return anything else."
                        "These questions should be answerable from the same context. Return only the questions, each on a new line."
                        "\n\n## User's Question ##\n{question}\n\n## Context ##\n{context}\n\n## Answer ##\n{final_answer}\n\n##"
                    )
            related_questions_chain = prompt_related | llm
            related_questions_result = related_questions_chain.invoke({
                     "question": question, "context": context_str, "final_answer": final_answer
                    }).content
            if related_questions_result:
                final_answer += "\n\n**Possible follow-up questions:**\n" + related_questions_result

        return {"answer": final_answer, "source_documents": final_docs, "metadata": metadata}

    def delete_file(self, domain: str, filename: str):
        if domain in self.collections:
            self.collections[domain].delete_file_from_vectordb(filename)

    def get_agent(self, domain: str):
        if domain in self.collections:
            return self.collections[domain].as_agent()
        else:
            raise ValueError(f"No agent found for domain: {domain}")

    def get_domain_summary_and_questions(self, domain: str):
        """Get summary and questions for a specific domain."""
        if domain not in self.collections:
            raise ValueError(f"Unknown domain: {domain}")
        return self.collections[domain].get_summary_and_questions()