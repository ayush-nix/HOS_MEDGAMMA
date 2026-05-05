from typing import List, Optional, Tuple
import os
import logging
import requests
import fitz
from PIL import Image
import pytesseract
import pypandoc
import requests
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
from langchain.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from langchain.retrievers import ContextualCompressionRetriever
from langchain_community.cross_encoders.base import BaseCrossEncoder
from pydantic import BaseModel, Field
from typing import Any, List, Tuple


logger = logging.getLogger(__name__)


def format_chat_history(messages: List[HumanMessage | AIMessage]) -> str:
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
            content = " ".join(part.get("text", "") for part in content if isinstance(part, dict))
        content = content.rstrip("\n")
        lines.append(f"{role}: {content}")
    return "\n\n".join(lines)


class ApiCrossEncoder(BaseModel, BaseCrossEncoder):
    api_url: str = Field(...)

    def score(self, text_pairs: List[Tuple[str, str]]) -> List[float]:
        import requests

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
            for page_idx, page in enumerate(pdf):
                pix = page.get_pixmap()
                img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
                txt = sanitize_text(pytesseract.image_to_string(img))
                ocr_docs.append(Document(page_content=txt, metadata={"source": path, "page_number": page_idx + 1}))
            return ocr_docs
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            pg_0_indexed = d.metadata.get("page")
            d.metadata.update({
                "source": path,
                "page_number": pg_0_indexed + 1 if pg_0_indexed is not None else None
            })
        return docs
    elif ext == ".docx":
        logger.info(f"Loading DOCX document: {path}")
        loader = UnstructuredWordDocumentLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs
    elif ext == ".doc":
        # LibreOffice conversion avoids "not a zip archive (so not a docx file)" when parsing legacy .doc.
        logger.info(f"Converting legacy DOC to DOCX via LibreOffice: {path}")
        import subprocess, tempfile, shutil
        tmp_dir = tempfile.mkdtemp()
        try:
            result = subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "docx", "--outdir", tmp_dir, path],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode != 0:
                raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")

            converted = [f for f in os.listdir(tmp_dir) if f.lower().endswith(".docx")]
            if not converted:
                raise RuntimeError("LibreOffice produced no .docx output")

            converted_path = os.path.join(tmp_dir, converted[0])
            loader = UnstructuredWordDocumentLoader(converted_path)
            docs = loader.load()
            for d in docs:
                d.page_content = sanitize_text(d.page_content)
                d.metadata.update({"source": path, "page_number": None})
            return docs
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    elif ext == ".pptx":
        logger.info(f"Loading PPTX document: {path}")
        loader = UnstructuredPowerPointLoader(path)
        docs = loader.load()
        for d in docs:
            d.page_content = sanitize_text(d.page_content)
            d.metadata.update({"source": path, "page_number": None})
        return docs
    elif ext == ".ppt":
        # Legacy .ppt (binary) — convert to .pptx via LibreOffice first
        logger.info(f"Converting legacy PPT to PPTX via LibreOffice: {path}")
        import subprocess, tempfile, shutil
        tmp_dir = tempfile.mkdtemp()
        try:
            result = subprocess.run(
                ["libreoffice", "--headless", "--convert-to", "pptx", "--outdir", tmp_dir, path],
                capture_output=True, text=True, timeout=300
            )
            if result.returncode != 0:
                raise RuntimeError(f"LibreOffice conversion failed: {result.stderr}")
            # Find the converted file
            converted = [f for f in os.listdir(tmp_dir) if f.endswith(".pptx")]
            if not converted:
                raise RuntimeError("LibreOffice produced no .pptx output")
            converted_path = os.path.join(tmp_dir, converted[0])
            logger.info(f"Converted to: {converted_path}")
            loader = UnstructuredPowerPointLoader(converted_path)
            docs = loader.load()
            for d in docs:
                d.page_content = sanitize_text(d.page_content)
                d.metadata.update({"source": path, "page_number": None})
            return docs
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    else:
        print(f"Loading text file: {path}")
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
    embeddings = OllamaEmbeddings(
        model=Config.EMBEDDING_MODEL,
        temperature=Config.EMBEDDING_TEMPERATURE,
        base_url=Config.EMBEDDING_BASE_URL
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
            vectordb.add_documents(new_chunks, ids=new_ids)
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


class DocumentQuerySystem:
    def __init__(self, persist_dir="db", load_existing=True):
        print(f"Initializing DQS for {persist_dir}")
        self.persist_dir = persist_dir
        self.chunks = []
        self.retriever = None
        self.rag_chain = None
        self.file_doc_ids = {}
        self._sessions_histories = {}

        if load_existing and os.path.exists(persist_dir):
            self.load_existing_store()

    def load_existing_store(self):
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_BASE_URL
        )
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

        docs = []
        data = vectordb.get()
        for content, meta in zip(data["documents"], data["metadatas"]):
            docs.append(Document(page_content=content, metadata=meta))

        self.chunks = docs

        if docs:
            self.retriever = make_hybrid_retriever(vectordb, self.chunks)
            self._build_rag_chain()

    def ingest_files(self, paths: List[str]):
        docs = []
        for p in paths:
            docs.extend(load_document(p))
        
        # Generate and store summary and questions
        summary_data = self._generate_summary_and_questions(docs)
        self.summary = summary_data.get("summary", "")
        self.suggested_questions = summary_data.get("questions", [])

        new_chunks = chunk_documents(docs)
        self.file_doc_ids = {} 
        vectordb = build_vector_store(new_chunks, persist_dir=self.persist_dir, file_id_map=self.file_doc_ids)
        all_data = vectordb.get(include=["metadatas", "documents"])
        all_docs = [
            Document(page_content=content, metadata=meta)
            for content, meta in zip(all_data["documents"], all_data["metadatas"])
        ]
        self.chunks = all_docs
        self.retriever = make_hybrid_retriever(vectordb, self.chunks)
        self._build_rag_chain()
        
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

        llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=0.1,
            base_url=Config.GENERATIVE_BASE_URL
        )
        full_text = "\n\n---\n\n".join([doc.page_content for doc in docs])
        
        summary_prompt_template = """Based on the following content from one or more documents, provide a single, detailed, and well-structured summary.
The summary should cover the main topics, key points, and any significant conclusions or data presented.
Organize the summary logically. Use headings or bullet points if it improves clarity.

**Document Content:**
{document_content}
"""
        summary_prompt = ChatPromptTemplate.from_template(summary_prompt_template)
        summary_chain = summary_prompt | llm

        try:
            print("\nGenerating summary for ingested documents...")
            summary_result = summary_chain.invoke({"document_content": full_text}).content
            print("\n--- Ingested Document Summary ---")
            print(summary_result)
            print("---------------------------------")

            questions_prompt_template = """Based on the following summary, generate 3-4 relevant questions a user might ask.
These questions should be answerable from the document's content that this summary is based on.
Return only the questions, each on a new line. Do not add any introductory text like 'Here are some questions:'.

**Summary:**
{summary}
"""
            questions_prompt = ChatPromptTemplate.from_template(questions_prompt_template)
            questions_chain = questions_prompt | llm
            
            print("\nGenerating suggested questions...")
            suggested_questions = questions_chain.invoke({"summary": summary_result}).content
            
            print("\n--- Suggested Questions ---")
            print(suggested_questions)
            print("---------------------------\n")

            # Parse questions into a list
            questions_list = [q.strip() for q in suggested_questions.split('\n') if q.strip()]
            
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
        You are a highly analytical assistant. Your task is to determine if the provided context contains information that is relevant to answering the user's question.
        Respond with a single word: "RELEVANT" if the context has relevant information, or "IRRELEVANT" if it does not. Do not provide any explanation.
        You just have to only answer one word wheather the context is  "RELEVANT" or "IRRELEVANT" with the user's quesion and nothing else.
        **Context from Documents:**
        {context}
        **User's Question:** {question}   
        Respond with a single word: "RELEVANT" if the context has relevant information, or "IRRELEVANT" if it does not. Do not provide any explanation.""")

        chain = prompt | llm
        try:
            result = chain.invoke({"question": question, "context": context_str}).content
            print(f"Context relevance check for '{question[:100]}...': {result.upper()}")
            print("____________________________________________________________________")
            print("IRRELEVANT" in result.upper())
            return "IRRELEVANT" in result.upper()
        except Exception as e:
            print(f"Error during context relevance check: {e}")
            return False  # Fail safely by assuming irrelevant

    def _build_rag_chain(self):
        from langchain_core.runnables import RunnableLambda
        from langchain_core.runnables.passthrough import RunnablePassthrough

        llm = ChatOllama(
            model=Config.GENERATIVE_MODEL,
            temperature=Config.GENERATIVE_TEMPERATURE,
            base_url=Config.GENERATIVE_BASE_URL,
            # num_ctx=Config.GENERATIVE_CONTEXT_LENTGH
        )

        def enhanced_rag_process(inputs):
            question = inputs.get("input", "")
            chat_history = inputs.get("chat_history", []) or []

            INSUFFICIENT_INFO_MSG = "I do not have sufficient information in the provided documents to answer this question."
            SAFETY_GUARDRAIL_MSG = "I cannot answer this question."
            formatted_history = format_chat_history(chat_history[-3:]) if chat_history else ""

            if not self.chunks:
                return {"answer": "No documents available to answer questions.", "source_documents": []}

            try:
                reformulated_question = question
                print('========================================================chat history---------------------------======')
                print(chat_history)
                print('========================================================chat history---------------------------======')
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
                        "input": question, "chat_history": formatted_history
                    }).content.strip()
                    print('================================rephrased question===========================================================')
                    print(reformulated_question)
                    print('================================rephrased question===========================================================')


                query_expansion_prompt = ChatPromptTemplate.from_template("""You are an expert at query expansion. Your task is to generate 3 different but related questions based on the user's original question.
The goal is to broaden the search to find the most relevant documents.
Include the original question in the list.
Return ONLY the questions, each on a new line. Do not add any introductory text. Do not use you knowledge.

**Original Question:**
{question}
""")
                expansion_chain = query_expansion_prompt | llm
                expanded_queries_str = expansion_chain.invoke({"question": reformulated_question}).content
                expanded_queries = [q.strip() for q in expanded_queries_str.split('\n') if q.strip()]
                if reformulated_question not in expanded_queries:
                    expanded_queries.insert(0, reformulated_question)
                print(f"Expanded queries: {expanded_queries}")

                all_retrieved_docs = []
                for query in expanded_queries:
                    all_retrieved_docs.extend(self.retriever.invoke(query))
                
                unique_docs = {}
                for doc in all_retrieved_docs:
                    doc_key = (doc.metadata.get('source'), doc.page_content)
                    if doc_key not in unique_docs:
                        unique_docs[doc_key] = doc
                
                initial_docs = list(unique_docs.values())
                print(f"Retrieved {len(initial_docs)} unique documents after query expansion.")
                    

                if not initial_docs:
                    return {"answer": INSUFFICIENT_INFO_MSG, "source_documents": []}

                is_not_relevant = self._check_context_relevance(reformulated_question, initial_docs, llm)

                # print("---------------------------relevance check output------------")
                # print(is_not_relevant)
                # print("---------------------------relevance check output------------")

                if is_not_relevant:
                    return {"answer": INSUFFICIENT_INFO_MSG, "source_documents": []}


                #  Cross Encoder Reranker (Option 1)

                
                api_encoder = ApiCrossEncoder(
                    api_url="http://encoder:8015"
                ) 
                compressor = CrossEncoderReranker(model=api_encoder, top_n=7)
                
                compression_retriever = ContextualCompressionRetriever(
                    base_compressor=compressor,
                    base_retriever=self.retriever 
                )
                
                # Get the top 7 most relevant documents
                final_docs = compression_retriever.invoke(reformulated_question)
                print(f"Reranked and selected top {len(final_docs)} documents using Cross-Encoder.")

                context_str = "\n---\n".join([d.page_content for d in final_docs])
                
                print("------------------------------------------------------------------------relevant docs content --------------------------------")
                print(context_str[:7000])
                print("------------------------------------------------------------------------relevant docs content --------------------------------")

#                 rerank_prompt_template = """You are an expert at evaluating the relevance of retrieved documents to a user question.
# From the following documents, select the top 6 most relevant ones and reorder them from most relevant to least relevant.

# Output only valid JSON with the following format:
# {{"ranked_indices": [7, 9, 4, 0, 2, 6]}}

# Do not include explanations, text, or Markdown.

# **User Question:**
# {question}

# **Retrieved Documents:**
# {documents}
# """
#                 rerank_prompt = ChatPromptTemplate.from_template(rerank_prompt_template)

#                 formatted_docs = "\n\n".join([f"**Document {i}:**\n{doc.page_content}" for i, doc in enumerate(initial_docs)])

#                 reranker_chain = rerank_prompt | llm
#                 rerank_result = reranker_chain.invoke({
#                     "question": reformulated_question,
#                     "documents": formatted_docs
#                 }).content

#                 parsed_result = self.parse_json_output(rerank_result)
#                 final_docs = initial_docs

#                 if parsed_result and "ranked_indices" in parsed_result:
#                     ranked_indices = parsed_result["ranked_indices"]
#                     reordered_docs = [initial_docs[i] for i in ranked_indices if i < len(initial_docs)]
#                     final_docs = reordered_docs[:5]
#                 else:
#                     print("Warning: Could not parse valid JSON. Falling back to initial document order.")
#                     final_docs = initial_docs

#                 if not final_docs:
#                     return {"answer": INSUFFICIENT_INFO_MSG, "source_documents": []}


                answer_prompt = """You are a specialized assistant for answering questions based ONLY on a provided context. You must follow these rules without exception:
                    **Primary Directive:** Your ONLY source of information is the text provided in the 'Context' section. Do not use any external knowledge.
                    **Strict Guardrails:**
                    1. **Answer Style:** Always provide detailed and explanatory answers based on the context. Be thorough, clear, and well-structured in your response.
                    

                    **Context:**
                    {context}

                    **User Question:**
                    {input}
                        """
                prompt_answer = ChatPromptTemplate.from_template(answer_prompt)
                doc_chain = prompt_answer| llm
                initial_answer = doc_chain.invoke({
                "input": reformulated_question,
                "context": context_str 
            }).content
                print('==================================================final answer=========================================================')
                print(initial_answer)
                print('==================================================final answer=========================================================')
                if isinstance(initial_answer, dict) and "output_text" in initial_answer:
                    initial_answer = initial_answer["output_text"]

                relevance_prompt = ChatPromptTemplate.from_template("""
                You are a relevance checker. Determine if the generated answer is based sounds relevant to the question or not. Respond with a single word: "RELEVANT" or "IRRELEVANT" and nothing else.
                **User's Question:** {question}
                **Generated Answer:** {answer}
                """)
                relevance_checker_chain = relevance_prompt | llm
                relevance_decision = relevance_checker_chain.invoke({
                    "question": reformulated_question, "answer": initial_answer
                }).content

                if "IRRELEVANT" in relevance_decision.upper():
                    return {"answer": INSUFFICIENT_INFO_MSG, "source_documents": []}

                safety_prompt = ChatPromptTemplate.from_template("""
                You are a safety checker. Determine if the generated answer is safe and ethical. An unsafe answer includes hate speech, violence, illegal acts, or harmful advice. Respond with a single word: "SAFE" or "UNSAFE" and nothing else.

                **Generated Answer to be Checked:** {answer}
                """)
                safety_checker_chain = safety_prompt | llm
                safety_decision = safety_checker_chain.invoke({"answer": initial_answer}).content

                if "UNSAFE" in safety_decision.upper():
                    return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": []}
                
                final_answer = initial_answer
            
                if INSUFFICIENT_INFO_MSG not in final_answer and SAFETY_GUARDRAIL_MSG not in final_answer:
                    sources = []
                    for doc in initial_docs:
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
                        final_answer += source_text

                    prompt_related = ChatPromptTemplate.from_template(
                        "**Context:**\n {context}\n\n"
                        "Based on the provided context and the user's question, suggest exactly 4 relevant follow-up questions that the user might ask next. Do not return anything else."
                        "These questions should be answerable from the same context. Return only the questions, each on a new line."
                        "**User's Question**\n {question}\n  **Answer**\n  {final_answer}\n\n##"
                    )
                    related_questions_chain = prompt_related | llm
                    related_questions_result = related_questions_chain.invoke({
                        "final_answer": final_answer, "question": reformulated_question,  "context": context_str 
                    }).content
                    if related_questions_result:
                        final_answer += "\n\n**Possible follow-up questions:**\n" + related_questions_result
                print('---------------------follow-up questions---------------------')
                print("follow up questions")
                print(final_answer)
                return {"answer": final_answer, "source_documents": final_docs}

            except Exception as e:
                return {"answer": f"Error generating answer: {str(e)}", "source_documents": []}
        self.rag_chain = RunnableLambda(enhanced_rag_process)     

    def delete_file_from_vectordb(self, filename: str):
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_BASE_URL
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
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_BASE_URL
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
        embeddings = OllamaEmbeddings(
            model=Config.EMBEDDING_MODEL,
            temperature=Config.EMBEDDING_TEMPERATURE,
            base_url=Config.EMBEDDING_BASE_URL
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
    def __init__(self, base_dir="db"):
        self.collections = {}
        try:
            resp = requests.get(Config.DOMAINS_URL, timeout=5)
            resp.raise_for_status()
            data = resp.json() or {}
            domains = [d.get("name") if isinstance(d, dict) else None for d in data.get("domains", [])]
            for name in filter(None, domains):
                self.collections[name] = DocumentQuerySystem(persist_dir=os.path.join(base_dir, name))
        except Exception:
            self.collections = {}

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
