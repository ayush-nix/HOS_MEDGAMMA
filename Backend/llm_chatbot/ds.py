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

class ApiCrossEncoder(BaseModel, BaseCrossEncoder):
    api_url: str = Field(...)

    def score(self, text_pairs: List[Tuple[str, str]]) -> List[float]:
        payload = {"text_pairs": text_pairs}
        response = requests.post(f"{self.api_url.rstrip('/')}/score", json=payload)
        response.raise_for_status()
        return response.json()["scores"]

def sanitize_text(text: str) -> str:
    return text.encode("utf-8", errors="ignore").decode("utf-8")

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
                ocr_docs.append(Document(page_content=txt, metadata={"source": path, "page_number": page.number}))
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
    splitter = RecursiveCharacterTextSplitter(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    split_docs = splitter.split_documents(docs)

    for i, doc in enumerate(split_docs):
        doc.metadata["chunk_number"] = i
    return split_docs


def build_vector_store(chunks: List[Document], persist_dir="db", file_id_map=None) -> Chroma:
    embeddings = get_model(Config.EMBEDDING_MODEL)
    if embeddings is None:
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            base_url=Config.EMBEDDING_BASE_URL,
            temperature=Config.EMBEDDING_TEMPERATURE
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
                    print("⚠️ Dimension mismatch detected (likely due to model switch). Resetting database...")
                    vectordb.delete_collection()
                    # Re-initialize
                    if embeddings is None: # Refresh embeddings just in case
                        embeddings = OllamaEmbeddings(
                            model=Config.EMBEDDING_MODEL,
                            base_url=Config.EMBEDDING_BASE_URL,
                            temperature=Config.EMBEDDING_TEMPERATURE
                        )
                    vectordb = Chroma.from_documents(
                        documents=chunks, # Re-add ALL chunks bc we wiped it
                        embedding=embeddings,
                        persist_directory=persist_dir,
                        ids=ids
                    )
                    
                    # Re-map ids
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
            ids=ids
        )
        for doc_id, source in zip(ids, sources):
            file_id_map.setdefault(source, []).append(doc_id)
    return vectordb


def make_hybrid_retriever(vectordb: Chroma, docs: List[Document], k=None) -> EnsembleRetriever:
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


# -------------------------------------------------------------------------
# Document Query System
# -------------------------------------------------------------------------

class DocumentQuerySystem:
    def __init__(self, persist_dir="db", data_folder='data', load_existing=True):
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
             print(f"⚠️ Embedding model '{Config.EMBEDDING_MODEL}' not found in preload. Creating new instance.")
             embeddings = OllamaEmbeddings(
                model=Config.EMBEDDING_MODEL,
                base_url=Config.EMBEDDING_BASE_URL,
                temperature=Config.EMBEDDING_TEMPERATURE
             )
        
        print("***********************************************************************************")
        print(embeddings)
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

        docs = []
        data = vectordb.get()
        for content, meta in zip(data["documents"], data["metadatas"]):
            docs.append(Document(page_content=content, metadata=meta))

        self.chunks = docs

        if docs:
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()

    # ---------------------------------------------------------------------
    # NEW METHOD: Sync Data Folder
    # ---------------------------------------------------------------------
    def sync_data_folder(self):
        """
        Checks the configured data_folder. 
        If files exist there that are NOT in the vector DB, ingest them.
        """
        # 1. Get list of supported files in the data folder
        supported_exts = ('.pdf', '.docx', '.txt')
        files_on_disk = [
            f for f in os.listdir(self.data_folder) 
            if f.lower().endswith(supported_exts)
        ]

        if not files_on_disk:
            print(f"No files found in {self.data_folder}.")
            return

        # 2. Get list of files already in the Vector DB
        # We look at the 'source' metadata of existing chunks
        existing_filenames = set()
        if self.chunks:
            for doc in self.chunks:
                # We extract basename because source path might differ across environments
                source_path = doc.metadata.get("source", "")
                if source_path:
                    existing_filenames.add(os.path.basename(source_path))

        # 3. Identify New Files (Delta)
        new_files_paths = []
        for f in files_on_disk:
            if f not in existing_filenames:
                full_path = os.path.join(self.data_folder, f)
                new_files_paths.append(full_path)

        # 4. Ingest only the new files
        if new_files_paths:
            print(f"Found {len(new_files_paths)} new file(s) to ingest: {new_files_paths}")
            self.ingest_files(new_files_paths)
        else:
            print("All files in data folder are already indexed.")


    # ---------------------------------------------------------------------
    # CRUD Operations
    # ---------------------------------------------------------------------
    
    def ingest_files(self, paths: List[str]):
        """
        Adds documents to the Vector DB (Create/Update).
        """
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
        
        # Append to existing DB
        vectordb = build_vector_store(new_chunks, persist_dir=self.persist_dir, file_id_map=self.file_doc_ids)
        
        # Refresh memory state
        all_data = vectordb.get(include=["metadatas", "documents"])
        all_docs = [
            Document(page_content=content, metadata=meta)
            for content, meta in zip(all_data["documents"], all_data["metadatas"])
        ]
        self.chunks = all_docs
        
        # Rebuild retriever with updated data
        self.retriever = make_hybrid_retriever(vectordb, self.chunks)
        self._build_rag_chain()
        
        print(f"Ingestion complete. Added {len(new_chunks)} chunks.")
        
        return {
            "files_processed": len(paths),
            "chunks_created": len(new_chunks)
        }

    def delete_file_from_vectordb(self, filename: str):
        embeddings = get_model("bge-m3:latest")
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
        else:
            print(f"No chunks found for '{base_name}' in {self.persist_dir}.")

    def clear_all_documents(self):
        embeddings = get_model("bge-m3:latest")
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)
        data = vectordb.get()
        if data["ids"]:
            vectordb.delete(ids=data["ids"])
            print(f"Deleted all {len(data['ids'])} chunks from the database.")
        self.chunks = []
        self.retriever = None
        self.rag_chain = None

    # ---------------------------------------------------------------------
    # Main Logic
    # ---------------------------------------------------------------------

    def _build_rag_chain(self, model_name: str = None):

        def enhanced_rag_process(inputs):
            question = inputs.get("input", "") or ""
            chat_history = inputs.get("chat_history", []) or []
            
            # --- 1. Model Initialization ---
            # Use model from inputs (per-request) or the one passed to build (default) or Config
            request_model = inputs.get("model") or model_name or Config.GENERATIVE_MODEL
            print(f"Request model: {request_model}")
            # Simple instantiation (ChatOllama is lightweight)
            llm = ChatOllama(
                model=request_model,
                temperature=Config.GENERATIVE_TEMPERATURE,
                base_url=Config.GENERATIVE_BASE_URL,
                num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
               # reasoning=True
            )
            # Mark final generation runs so streaming can filter only the final answer
            final_llm = llm.with_config({"run_name": "final_generate"})

            print(f"Using model: {request_model}")
            formatted_history = format_chat_history(chat_history[-3:]) if chat_history else ""
            formatted_last_history = format_chat_history(chat_history[-1:]) if chat_history else ""

            # --- 2. Router / Classification ---
            # Decision: Perform RAG or Use Chat History?


#             Intent Classification Prompt

# Analyze the user's question and determine if it requires fetching new information from documents (RAG) or can be handled purely by conversation/chat history (CHAT).

# Classification Criteria:

# CHAT:
# Greeting (e.g., "Hello", "Hi")
# Request to summarize previous conversation
# Ask to change format/style of a previous answer without new data
# Basic and general knowledge question that would never change or chit-chat not specific to domain documents
# RAG:
# Asks for specific information, facts, data, or details that might be in the database
# References specific documents or topics
# Information on something that would have changed/updated over time
# Answer does not exist in chat history or requires new information
# Output:

# Select 'CHAT' or 'RAG' based on the classification criteria.
            
            router_system_prompt = """You are an intent classifier.
Analyze the User's Question and the Chat History.
Determine if the user's request requires fetching new information from documents (RAG) or if it can be handled purely by conversation/chat history (CHAT).

Select 'CHAT' if:
- It is a greeting (e.g., "Hello", "Hi").
- It is a request to summarize the previous conversation.
- User asks to change the format/style of a previous answer or provided content without the need to retrieve new data.
- It is a basic and general knowledge question which would never change with time  or chit-chat not specific to domain documents.
- User has asked question related to programming or coding.

Select 'RAG' if:
- The user asks for specific information, facts, data, or details that might be in the database.
- The user references specific documents or topics.
- Info on something which would have changed/updated over time like some position, post, designation,  etc
- If the answer does not exist in the chat history or answer does not require chat history.
- If it is not clear what to choose or you are not sure, please choose 'RAG'.
- Always give preference to 'RAG' if not sure.

Output ONLY the word 'CHAT' or 'RAG'."""

            router_prompt = ChatPromptTemplate.from_messages([
                ("system", router_system_prompt),
                ("human", "Chat History:\n{chat_history}\n\nUser Question:\n{input}\n\nDecision:")
            ])
            router_chain = router_prompt | llm
            
            try:
                route_decision = router_chain.invoke({
                    "input": question,
                    "chat_history": formatted_last_history
                }).content.strip().upper()
            except Exception as e:
                print(f"Router error: {e}, defaulting to RAG")
                route_decision = "RAG"
            
            # remove punctuation to be safe
            import string
            route_decision = route_decision.translate(str.maketrans('', '', string.punctuation))
            
            print(f"Router Decision: {route_decision}")

            SAFETY_GUARDRAIL_MSG = "I cannot answer this question due to safety and ethical concerns."

            # =================================================================
            # BRANCH A: CHAT ONLY
            # =================================================================
            if "CHAT" in route_decision and "RAG" not in route_decision:
                print("--- Path: Chat History Only ---")
                chat_only_prompt = ChatPromptTemplate.from_messages([
                    ("system", """You are a helpful AI assistant for the Indian Army.
Answer the user's question based on the chat history and your general capabilities.
Maintain a professional and disciplined tone.
If the user is greeting you, respond politely.
If asked to summarize, summarize content.
Do not hallucinate document content if not present in history."""),
                    ("human", "Chat History:\n{chat_history}\n\nUser Question:\n{input}")
                ])
                chat_chain = chat_only_prompt | final_llm
                initial_answer = chat_chain.invoke({
                    "input": question,
                    "chat_history": formatted_history
                }).content
                
                # Use same safety check logic
                final_docs = [] # No docs used

            # =================================================================
            # BRANCH B: RAG PIPELINE
            # =================================================================
            else:
                print("--- Path: RAG Pipeline ---")
                
                # --- Step 2a: Contextualize Question ---
                reformulated_question = question
                if chat_history:
                    if request_model == 'llama3.1:8b':
                        contextualize_q_system_prompt = """You are a query reformulator. Your task is only to rewrite the "Current Question" into a question with context.
Use (take help of) the "Chat History" to only understand context, if required and resolve any references (like 'it', 'they', 'that'), if required.
If the question is already standalone, return it as is.
Do not change the question.
Do not answer the question. Only output the reformulated question.
"""
                    else:
                        contextualize_q_system_prompt = """
1. **Parse the **chat history** and build a short list of the most recent *named entities* (people, ranks, units, acronyms, objects, events, etc.) that are relevant to the conversation.  
   - Example format:  
     `Entities: DGIS, Colonel Sharma, Operation Vijay, etc.`

2. **Read the **Current Question** and locate any pronouns or vague references such as *it, they, his, her, that, those, the above, the previous, etc.* 

3. **If the question already contains all necessary information** (i.e., no pronouns or ambiguous terms) **return it unchanged**.

4. **If pronouns are present**, replace each one with the appropriate entity from the list built in step 1, preserving the current wording and meaning.  
   - Keep the grammatical structure intact.  
   - Do **not** add new information that was not present in the chat history.

5. Do not convert short forms to full forms.

6. Do not write any explaination for rewriting the query.
"""

                    prompt_rephrase = ChatPromptTemplate.from_messages([
                        ("system", contextualize_q_system_prompt),
                        ("human", "Chat History:\n{chat_history}\n\nCurrent Question:\n{input}\n\nReformulated Question:")
                    ])
                    rephrase_chain = prompt_rephrase | llm
                    rephrase_result = rephrase_chain.invoke({
                        "input": question,
                        "chat_history": formatted_last_history
                    }).content.strip()
                    if rephrase_result:
                        reformulated_question = rephrase_result
                    print(f"Reformulated: {reformulated_question}")

                # --- Step 2b: Planner (Decomposition) ---
                print("--- Planner: Decomposing Query ---")
                if request_model == 'llama3.1:8b':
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
- Generated sub-questions that, when answered, will allow you to answer the main question. Do  not add unnecessary questions.
- Do not assume anything.
- Return ONLY the list of questions, each on a new line. No preamble. Do not number them."""

                planner_prompt = ChatPromptTemplate.from_template(f"{planner_prompt_str}\n\nUser Question:\n{{question}}\n\nPlan:")
                planner_chain = planner_prompt | llm
                planner_res = planner_chain.invoke({"question": reformulated_question}).content
                
                planned_queries = [q.strip() for q in planner_res.splitlines() if q.strip()]
                # Ensure original question is included
                search_queries = [question] + [reformulated_question] + planned_queries
                # Remove duplicates
                search_queries = list(dict.fromkeys(search_queries))
                print(f"Planned Search Queries: {search_queries}")

                # --- Step 2c: Retrieval, Reranking & Grading Loop ---
                all_relevant_docs = []
                seen_doc_keys = set()
                
                # Cross Encoder setup
                # api_encoder = ApiCrossEncoder(api_url="http://152.160.6.33:8015")
                api_encoder = ApiCrossEncoder(api_url="http://152.160.6.33:8015")  
                rerank_top_n = 5 if request_model == 'llama3.1:8b' else 6
                # compressor = CrossEncoderReranker(model=api_encoder, top_n=rerank_top_n)
                compressor = CrossEncoderReranker(model=api_encoder, top_n=rerank_top_n)

                # New Local Reranker (BGE-M3)

                if not self.retriever:
                    print("WARNING: No retriever available.")
                else:
                    for q in search_queries:
                        print(f"Processing Query: {q}")
                        try:
                            # 1. Retrieve
                            docs_for_q = self.retriever.invoke(q)
                            if not docs_for_q:
                                continue
                            
                            # 2. Rerank (Cross Encoder)
                            # We need to manually invoke compressor logic or use the contextual compression retriever logic per query
                            # To keep it simple, we use the compression retriever wrapper on a temp retriever or manually call compressor
                            # Manual call is cleaner here since we already have docs
                            compression_retriever = ContextualCompressionRetriever(
                                base_compressor=compressor,
                                base_retriever=self.retriever 
                            )
                            reranked_docs=compression_retriever.invoke(q)
            
                            
                            # 3. Grade (Relevance Check)
                            # Grade each chunk against the specific query 'q'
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
                            
                            print(f"  - Retrieved: {len(docs_for_q)} | Reranked: {len(reranked_docs)} | Graded Relevant: {len(graded_docs)}")
                            
                            # Add to accumulator
                            for doc in graded_docs:
                                source = doc.metadata.get('source', 'unknown')
                                chunk_num = doc.metadata.get('chunk_number', doc.metadata.get('page_number', 0))
                                doc_key = f"{source}_{chunk_num}"
                                if doc_key not in seen_doc_keys:
                                    seen_doc_keys.add(doc_key)
                                    all_relevant_docs.append(doc)

                        except Exception as e:
                            print(f"Error processing query '{q}': {e}")

                final_docs = all_relevant_docs
                print(f"Total Unique Relevant Docs after Grading: {len(final_docs)}")

                # --- Step 2d: Decision & Generation ---
                context_str = "\n-------\n".join([d.page_content for d in final_docs])

                print("=================================================================")
                print("Context:", context_str)
                print("=================================================================")
                decision = "INSUFFICIENT"
                
                if final_docs:       


#                     decision_prompt = ChatPromptTemplate.from_messages([("system","""Analyze the context and user question. Decide strategy:
# - `FACTUAL`: Context fully answers the question.
# - `EXPLANATORY`: Context is relevant but needs general info for a full explanation.
# - `INSUFFICIENT`: Context is irrelevant.
# Response (One Word):"""),("human","\n\nContext:\n{{context}}\n\nQuestion:\n{{question}}\n\nDecision:")])
#                     decision_chain = decision_prompt | llm
#                     decision = decision_chain.invoke({"question": reformulated_question, "context": context_str[:5000]}).content.upper() # Limit context for decision to save tokens
                    
#                 print(f"Strategy Decision: {decision}")

#                 if "FACTUAL" in decision:
#                     sys_msg = "You are an AI assistant for the Indian Army. Answer strictly based on the provided Context."
#                 elif "EXPLANATORY" in decision:
                     sys_msg = "You are an AI assistant for the Indian Army. Answer using the Context as the primary source, integrated with general knowledge/information for a comprehensive explanation, when required."
#                 else:
#                     sys_msg = "You are an AI assistant. The documents were insufficient. Answer based on your general knowledge professionally."
#                     # Even if insufficient, we might pass what we found or just answer.
                
                gen_prompt = ChatPromptTemplate.from_messages([("system", "You are an AI assistant for the Indian Army. Answer using the Context as the primary source, integrated with general knowledge/information for a comprehensive explanation, when required. \nUse proper Markdown formatting."),
                    ("human", "Chat History:\n{chat_history}\n\nContext:\n{context}\n\nQuestion:\n{input}")])
                
                gen_chain = gen_prompt | final_llm
                initial_answer = gen_chain.invoke({
                    "input": question,
                    "context": context_str,
                    "chat_history": formatted_last_history
                }).content

            # =================================================================
            # SAFETY CHECK (Common to both paths)
            # =================================================================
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
            safety_decision = (safety_prompt | llm).invoke({"answer": initial_answer}).content
            if "UNSAFE" in safety_decision.upper():
                return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": []}

            final_answer = initial_answer
            print('---------------------Final Answer---------------------')
            print(final_answer)
            return {"answer": final_answer, "source_documents": final_docs}

        self.rag_chain = RunnableLambda(enhanced_rag_process)

    def ask(self, question: str, chat_history: Optional[List[HumanMessage]] = None , model : str = None):
        # Check if we need to rebuild/switch model
        current_model = getattr(self, "_current_model", None)
        target_model = model or Config.GENERATIVE_MODEL
        
        if not self.rag_chain or current_model != target_model:
            self._build_rag_chain(model_name=target_model)
            self._current_model = target_model

        try:
            result = self.rag_chain.invoke({
                "input": question,
                "chat_history": format_chat_history(chat_history[-3:]) or []
            })
            if isinstance(result, str):
                return result
            return result.get("answer", "No answer generated.")
        except Exception as e:
            return f"Error generating answer: {str(e)}"

    async def astream_answer(
        self,
        question: str,
        chat_history: Optional[List[HumanMessage]] = None,
        model: str = None,
    ):
        """
        Async generator that streams the answer token-by-token using the agent pipeline.
        """
        # Ensure a session exists for RunnableWithMessageHistory
        session_id = "stream_session"
        if chat_history:
            self.seed_history(session_id, chat_history)

        agent = self.as_agent()
        config = {"configurable": {"session_id": session_id}}

        final_tokens = []
        async for event in agent.astream_events(
            {
                "input": question,
                "chat_history": chat_history or [],
                "model": model or Config.GENERATIVE_MODEL,
            },
            config=config,
            version="v1",
        ):
            if event["event"] == "on_chat_model_stream":
                # Only capture tokens from the final generation step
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
                    # Some chat models return a list of parts; take text if present
                    part = content[0]
                    token_text = getattr(part, "text", "") or part if isinstance(part, str) else ""
                if token_text:
                    final_tokens.append(token_text)

        if final_tokens:
            yield "".join(final_tokens)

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
        return {
            "summary": getattr(self, 'summary', ''),
            "suggested_questions": getattr(self, 'suggested_questions', [])
        }

    def verify_database_contents(self):
        embeddings = get_model(Config.EMBEDDING_MODEL)
        if embeddings is None:
            embeddings = OllamaEmbeddings(
                model=Config.EMBEDDING_MODEL,
                base_url=Config.EMBEDDING_BASE_URL,
                temperature=Config.EMBEDDING_TEMPERATURE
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
        from langchain_core.chat_history import InMemoryChatMessageHistory
        hist = self._sessions_histories.setdefault(session_id, InMemoryChatMessageHistory())
        filtered_messages =[]
        for msg in messages:
            if isinstance(msg,(HumanMessage, AIMessage)):
                filtered_messages.append(msg)
        hist.messages = filtered_messages

    def clear_all_documents(self):
        embeddings = get_model(Config.EMBEDDING_MODEL)
        if embeddings is None:
             embeddings = OllamaEmbeddings(
                model=Config.EMBEDDING_MODEL,
                base_url=Config.EMBEDDING_BASE_URL,
                temperature=Config.EMBEDDING_TEMPERATURE
             )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)
        try:
            vectordb.delete_collection()
            print(f"Collection at {self.persist_dir} deleted.")
            self.chunks = []
            self.rag_chain = None
        except Exception as e:
            print(f"Error clearing database: {e}")