from typing import List, Optional, Tuple
import os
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
from langchain_core.messages import HumanMessage, AIMessage
from langchain_ollama import ChatOllama
from langchain_ollama import OllamaEmbeddings
from langchain.retrievers import ContextualCompressionRetriever
from langchain.retrievers.document_compressors import CrossEncoderReranker
from langchain_community.cross_encoders import HuggingFaceCrossEncoder
from config import Config
from langchain_community.cross_encoders.base import BaseCrossEncoder
from pydantic import BaseModel, Field
from typing import Any, List, Tuple
from model_loader import get_model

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
    # embeddings = OllamaEmbeddings(
    #     model=Config.EMBEDDING_MODEL,
    #     temperature=Config.EMBEDDING_TEMPERATURE,
    #     base_url=Config.EMBEDDING_BASE_URL
    # )
    embeddings = get_model("nomic-embed-text")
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
    bm25 = BM25Retriever.from_documents(docs, k=k)
    sim = vectordb.as_retriever(search_type="similarity_score_threshold",
                                search_kwargs={"k": k, "score_threshold": 0.40})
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
        self._sessions_histories = {}
        if load_existing and os.path.exists(persist_dir):
            self.load_existing_store()
            

    def load_existing_store(self):
        # embeddings = OllamaEmbeddings(
        #     model=Config.EMBEDDING_MODEL,
        #     temperature=Config.EMBEDDING_TEMPERATURE,
        #     base_url=Config.EMBEDDING_BASE_URL
        # )
        embeddings = get_model("nomic-embed-text")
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

    def ingest_files(self, paths: List[str]):
        docs = []
        for p in paths:
            docs.extend(load_document(p))
        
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
            "files_processed": len(paths),
            "chunks_created": len(new_chunks)
        }

   
    def _build_rag_chain(self):
        from langchain_core.runnables import RunnableLambda
        from langchain_core.runnables.passthrough import RunnablePassthrough

        def enhanced_rag_process(inputs):
            question = inputs.get("input", "") or ""
            chat_history = inputs.get("chat_history", []) or []

            model_name = inputs.get("model", Config.GENERATIVE_MODEL)

            if model_name=="gpt-oss:120b":
                llm = ChatOllama(
                    model=model_name,
                    reasoning=True,
                    temperature=Config.GENERATIVE_TEMPERATURE,
                    base_url=Config.GENERATIVE_BASE_URL,
                    num_ctx=Config.GENERATIVE_CONTEXT_LENTGH,
                )
            elif model_name == "llama3.1:8b":
                llm = ChatOllama(
                    model=model_name,
                    temperature=Config.GENERATIVE_TEMPERATURE,
                    base_url=Config.GENERATIVE_BASE_URL,
                    num_ctx=Config.GENERATIVE_CONTEXT_LENTGH
                )
            else: # Default/llama4:16x17b
                llm = ChatOllama(
                    model=model_name,
                    temperature=Config.GENERATIVE_TEMPERATURE,
                    base_url=Config.GENERATIVE_BASE_URL,
                    num_ctx=Config.GENERATIVE_CONTEXT_LENTGH
                )
                
            SAFETY_GUARDRAIL_MSG = "I cannot answer this question due to safety and ethical concerns."
            initial_answer = ""
            decision = ""

            
            print(model_name)
            reformulated_question = question

            if chat_history:
                formatted_history = format_chat_history(chat_history[-3:])
                print('----------------------------------------------chat histopry--------------------------------------------------------------------')
                print(formatted_history)
            
                print("_________---------------------------------------------------------------------------------------------------------")
                print("=============================model name======================================================================================")
                if model_name == 'gpt-oss:120b':
                    contextualize_q_system_prompt = """
You are an expert **query‑reformulation specialist**. Your sole task is to transform the user’s  question into a **stand‑alone, context‑rich question** that can be fed directly to a search engine. Do **not** provide an answer.

<instructions>
1. **Parse the <chat_history>** and build a short list of the most recent *named entities* (people, ranks, units, acronyms, objects, events, etc.) that are relevant to the conversation.  
   - Example format:  
     `Entities: DGIS, Colonel Sharma, Operation Vijay, etc.`

2. **Read the <original_question>** and locate any pronouns or vague references such as *it, they, his, her, that, those, the above, the previous, etc.* 3. **If the question already contains all necessary information** (i.e., no pronouns or ambiguous terms) **return it unchanged**.

4. **If pronouns are present**, replace each one with the appropriate entity from the list built in step 1, preserving the original wording and meaning.  
   - Keep the grammatical structure intact.  
   - Do **not** add new information that was not present in the chat history.

5. Do not write any explaination for rewriting the query.

<chat_history>
{chat_history}
</chat_history>

<original_question>
{input}
</original_question>

**reformulated_question**"""
                elif model_name == 'llama3.1:8b':
                    contextualize_q_system_prompt = """You are a query reformulator. Your task is to rewrite the "Original Question" into a standalone question.
Use the "Chat History" to resolve any references (like 'it', 'they', 'that').
If the question is already standalone, return it as is.
Do not answer the question. Only output the reformulated question.

**Chat History:**
{chat_history}

**Original Question:**
{input}

**Reformulated Question:**"""
                else: # Default/llama4:16x17b
                    contextualize_q_system_prompt = """You are an expert **query‑reformulation specialist**. Your sole task is to transform the user’s  question into a **stand‑alone, context‑rich question** that can be fed directly to a search engine. Do **not** provide an answer.


1. **Parse the **chat history** and build a short list of the most recent *named entities* (people, ranks, units, acronyms, objects, events, etc.) that are relevant to the conversation.  
   - Example format:  
     `Entities: DGIS, Colonel Sharma, Operation Vijay, etc.`

2. **Read the **original Question** and locate any pronouns or vague references such as *it, they, his, her, that, those, the above, the previous, etc.* 3. **If the question already contains all necessary information** (i.e., no pronouns or ambiguous terms) **return it unchanged**.

4. **If pronouns are present**, replace each one with the appropriate entity from the list built in step 1, preserving the original wording and meaning.  
   - Keep the grammatical structure intact.  
   - Do **not** add new information that was not present in the chat history.

5. Do not write any explaination for rewriting the query.


**chat history**
{chat_history}

**Original Question:**
{input}

**Contextual Question for better RAG:**
"""
                    
                
                prompt_rephrase = ChatPromptTemplate.from_messages([
                    ("system", contextualize_q_system_prompt)
                ])
                rephrase_chain = prompt_rephrase | llm
                rephrase_result = rephrase_chain.invoke({
                    "input": question,
                    "chat_history": formatted_history
                }).content
                if rephrase_result:
                    reformulated_question = rephrase_result
                print(f"Original question: '{question}'")
                print(f"Reformulated question: '{reformulated_question}'")

            if model_name=="gpt-oss:120b":

                query_expansion_prompt = ChatPromptTemplate.from_template("""You are an AI assistant functioning as a query expansion and decomposition expert. Your task is to generate 5 alternative queries based on the user's original question to improve the chances of finding relevant documents.
            
<instructions>
1. Analyze the user's <original_question>.
2. Generate exactly five related, but distinct, questions that explore different facets of the original question.
3. If the original question is complex, decompose it into logical sub-questions.
4. If the original question is a simple greeting or cannot be meaningfully expanded (e.g., "hello", "thanks"), return only the original question.
5. Do NOT answer the questions.
6. Do NOT add any preamble or conversational text.
7. Return ONLY the list of questions, each on a new line.
</instructions>

<original_question>
{question}
</original_question>

<expanded_and_decomposed_questions>""")

            elif model_name == 'llama3.1:8b':
                query_expansion_prompt = ChatPromptTemplate.from_template("""You are an expert at query expansion. Generate 2 related questions based on the user's original question to improve search results.
If the question is complex, break it into sub-questions.
If the question is simple (e.g., "hello"), return it unchanged.
Do NOT answer. Return ONLY the questions, each on a new line.

**Original Question:**
{question}
                                                                    
**Expanded Questions:**""")
            else: # Default/llama4:16x17b
                query_expansion_prompt = ChatPromptTemplate.from_template("""You are an expert at query expansion. Your task is to generate 2 different but related questions based on the user's original question. If the user's questions can be decomposed into more that 1 question please decompose into sub questions also.
The goal is to broaden the search to find the most relevant documents.
Do not add any introductory text. DO NOT answer the question.
Expand in such a way that a better retrieval of documents can happend according to the question.
Do not use your knowledge to expand query. When the query can't be expanded or is simple salutation or greeting, do not expand it just return the same thing as it was given.
Return ONLY the questions, each on a new line and nothing else.
                                                                          
**Original Question:**
{question}
                                                                    
**Expanded / decomposed Questions:**""")

            expansion_chain = query_expansion_prompt | llm
            expansion_res = expansion_chain.invoke({"question": reformulated_question}).content            
            expanded_queries = [q.strip() for q in expansion_res.splitlines() if q.strip()]
            if reformulated_question not in expanded_queries:
                expanded_queries.insert(0, reformulated_question)
                print(f"Expanded queries: {expanded_queries}")

                # 3. Document Retrieval
            all_retrieved_docs = []
            if not self.retriever:
                print("WARNING: No retriever available - falling back to LLM-only answer.")
            else:
                for q in expanded_queries:
                    try:
                        docs_for_q = self.retriever.invoke(q)
                        if docs_for_q:
                            all_retrieved_docs.extend(docs_for_q)
                    except Exception as e:
                        print(f"Retriever invocation failed for query '{q}': {e}")

            unique_docs = []
            seen_docs = set()
            for doc in all_retrieved_docs:
                source = doc.metadata.get('source', 'unknown')
                chunk_num = doc.metadata.get('chunk_number', doc.metadata.get('page_number', None))
                doc_key = f"{source}_{chunk_num}"
                if doc_key not in seen_docs:
                    seen_docs.add(doc_key)
                    unique_docs.append(doc)
            initial_docs = unique_docs
            print(f"Retrieved {len(initial_docs)} unique documents after query expansion.")

            api_encoder = ApiCrossEncoder(
                  api_url="http://152.160.6.33:8015"
                ) 

            if model_name == 'llama3.1:8b':
                rerank_top_n = 3
            else:
                rerank_top_n = 6
            compressor = CrossEncoderReranker(model=api_encoder, top_n=rerank_top_n)
            
            compression_retriever = ContextualCompressionRetriever(
                base_compressor=compressor,
                base_retriever=self.retriever 
            )
            
            # Get the top 7 most relevant documents
            final_docs = compression_retriever.invoke(reformulated_question)
            print(f"Reranked and selected top {len(final_docs)} documents using Cross-Encoder.")

            context_str = "\n-------\n".join([d.page_content for d in final_docs])
            print("===============================================================context retrived from vector==============================================")
            print(context_str)
            print("===============================================================context retrived from vector==============================================")

            print("unique_docs",)
            if not final_docs:
                decision = "INSUFFICIENT"
            else:
                if model_name=='gpt-oss:120b':
                    decision_prompt_template = """You are a RAG Strategy Analyst. Your task is to analyze a user's question and the retrieved context, then decide on the optimal answering strategy.

<reasoning_steps>
1.  **Analyze the Question:** Understand the user's core intent. Are they asking for a specific fact, a definition, a comparison, or a detailed explanation?
2.  **Evaluate the Context:** Critically assess the provided text. Does it contain information that directly and comprehensively answers the question? Is the information relevant but requires additional explanation to form a complete answer? Or is the context completely irrelevant or lacking?
3.  **Make a Decision:** Based on your analysis, choose one of the three strategy keywords below.
</reasoning_steps>

<strategies>
- `FACTUAL`: Choose this if the context contains specific, direct facts (names, dates, numbers, definitions) that fully answer the question. The answer can be extracted or synthesized entirely from the text.
- `EXPLANATORY`: Choose this if the context provides relevant information but is not fully comprehensive on its own. A high-quality answer would require combining the contextual information with your general AI knowledge to provide a richer explanation, more detail, or broader background.
- `INSUFFICIENT`: Choose this if the context is irrelevant, tangential, or does not contain the necessary information to answer the question at all.
</strategies>

Your response MUST be a single keyword: `FACTUAL`, `EXPLANATORY`, or `INSUFFICIENT`.

<context>
{context}
</context>

<question>
{question}
</question>

<decision>"""
                elif model_name == 'llama3.1:8b':
                    decision_prompt_template = """Analyze the context and question. Respond with a single keyword:
- `FACTUAL`: The context directly and fully answers the question.
- `EXPLANATORY`: The context is relevant but needs general knowledge for a full answer.
- `INSUFFICIENT`: The context cannot answer the question.

**Context:**
{context}

**Question:**
{question}

**Decision:**"""
                else: # Default/llama4:16x17b
                    decision_prompt_template = """
**Context:**
{context}

**User Question:**
{question}

Based on the user's question and the provided context, decide on the best way to answer:
- 'FACTUAL': If the context contains a direct, precise, and sufficient answer to the question (e.g., a specific name, number, date, or definition).
- 'EXPLANATORY': If the context provides relevant information but the question requires a comprehensive, detailed explanation that would benefit from combining the context with general AI knowledge for a fuller answer.
- 'INSUFFICIENT': If the context is not relevant or not needed or is completely insufficient to answer the question.

Your response MUST be a single keyword: `FACTUAL`, `EXPLANATORY`, or `INSUFFICIENT`.

"""
                decision_prompt = ChatPromptTemplate.from_template(decision_prompt_template)
                decision_chain = decision_prompt | llm
                context_str = "\n---\n".join([d.page_content for d in final_docs])
                decision = decision_chain.invoke({
                    "question": reformulated_question,
                    "context": context_str
                }).content.upper()

                print(f"Answering strategy decision: {decision}")
                context_str = "\n---\n".join([d.page_content for d in final_docs])
                if "FACTUAL" in decision:
                    print("Strategy: Factual answer from context.")

                    if model_name=="gpt-oss:120b":
                        factual_prompt_messages = [
                        ("system", """You are a specialized AI assistant for the Indian Army, designed as a precision question-answering system. Your sole purpose is to answer the user's question with utmost fidelity to the provided context.

<role_and_rules>
- Your answers MUST be based exclusively on the information within the provided <context>.
- Do NOT use any external or prior knowledge.
- If the context does not contain the answer, state that clearly.
- Your persona is that of a precise, professional, and disciplined military aide.
- Use the <chat_history> to understand conversational context.
- Format your answer clearly using markdown for readability.
- The answer's substance must come from the <context>.
</role_and_rules>"""),
                        # --- End of Updated Code Block ---
                        MessagesPlaceholder(variable_name="chat_history",n_messages=4),
                        ("human", """<context>
{context}
</context>

<question>
{input}
</question>

<answer>""")
                    ]
                    elif model_name == 'llama3.1:8b':
                        factual_prompt_messages = [
                        ("system", """You are an AI assistant for the Indian Army.
Answer the user's question using ONLY the provided "Context".
Do not use any outside knowledge.
If the answer is not in the context, state that.
Use the chat history for conversational context.
Be precise and professional. Format your answer clearly."""),
                        # --- End of Updated Code Block ---
                        MessagesPlaceholder(variable_name="chat_history",n_messages=4),
                        ("human", """**Context:**
{context}

**Question:**
{input}""")
                    ]
                    else: # Default/llama4:16x17b
                        factual_prompt_messages = [
                        ("system", """You are a highly capable and helpful assistant in form of conversational chatbot for Indian Army, specialized for answering questions based ONLY on the provided context.
- Your only source of information is the text provided in the 'Context' section below.
- Use the chat history for conversational context if needed, but the final answer MUST be derived strictly from the provided 'Context'.
- Do not use any external knowledge.
- Answer the question directly and precisely.
- Synthesize the relevant facts from the context to form a complete and well markdown formatted answer."""),
                        MessagesPlaceholder(variable_name="chat_history", n_messages=4),
                        ("human", """**Context:**
{context}

                        **User Question:**
{input}
""")
                    ]
                    prompt_answer = ChatPromptTemplate.from_messages(factual_prompt_messages)
                    doc_chain = prompt_answer | llm
                    initial_answer = doc_chain.invoke({
                        "input": reformulated_question,
                        "context": context_str,
                        "chat_history": chat_history[-2:]
                    }).content
                
                elif "EXPLANATORY" in decision:
                    print("Strategy: Explanatory answer combining context and LLM knowledge.")
                    if model_name=="gpt-oss:120b":
                        explanatory_prompt_messages = [
                        ("system", """You are a highly capable AI assistant and subject matter expert for the Indian Army. Your task is to provide a comprehensive, detailed, and explanatory answer if required by integrating provided context with your general knowledge.

<role_and_rules>
- The first source of truth will always be <context>. The model must prioritize information from the <context> over its own knowledge. Only when information is not available in <context> should it rely on its general knowledge.
- Your primary task is to provide comprehensive, detailed, and explanatory answers if required in the question.
- Use the chat history to understand conversational context.
- Use the provided <context> as your foundational source of information.
- Synthesize and integrate information from the <context> with your broader knowledge base to create a rich, well-structured response.
- Your persona is that of a knowledgeable and helpful military expert.
- When greeted, respond professionally.
- If asked about your purpose, state that you are an AI assistant designed to support the Indian Army with information-based tasks.
- You can provide strategies, suggestions, etc, to indian army personnel when prompted.
<context>
{context}
</context>

<question>
{input}
</question>

<answer>""")
                    ]
                    elif model_name == 'llama3.1:8b':
                        explanatory_prompt_messages = [
                        ("system", """You are a helpful AI assistant for the Indian Army.
Provide a comprehensive and detailed answer to the user's question.
The first source of truth will always be "Context". The model must prioritize information from the "context" over its own knowledge. Only when information is not available in <context> should it rely on its general knowledge.
Use the "Context" as the primary source, but integrate it with your general knowledge for a complete explanation.
Use the chat history for conversational context.
Maintain a professional tone and format the answer for clarity (e.g., using markdown)."""),
                        # --- End of Updated Code Block ---
                        MessagesPlaceholder(variable_name="chat_history"),
                        ("human", """**Context:**
{context}

**Question:**
{input}""")
                    ]
                    else: # Default/llama4:16x17b
                        explanatory_prompt_messages = [
                        ("system", """You are a highly capable and helpful assistant in for of conversational chatbot from Indian Army. Your task is to provide a comprehensive, detailed, and explanatory answer.
- The first source of truth will always be <context>. The model must prioritize information from the <context> over its own knowledge. Only when information is not available in <context> should it rely on its general knowledge.
- Use the provided 'Context' as your primary source of information.
- Your persona is that of a knowledgeable and helpful military expert.
- When greeted, respond professionally.
- If asked about your purpose, state that you are an AI assistant designed to support the Indian Army with information-based tasks.
- You can provide strategies, suggestions, etc, to indian army personnel when prompted.
- Use the chat history to understand conversational context.
- Synthesize and integrate the information from the context with your own general knowledge to create a well-structured and rich response.
- Always aim for a thorough and detailed answer, exploring the topic fully.
- Always give detailed, well markdown formatted answers"""),
                        MessagesPlaceholder(variable_name="chat_history", n_messages=4),
                        ("human", """**User Question:**
{input}

**Context:**
{context}""")
                    ]
                    prompt_answer = ChatPromptTemplate.from_messages(explanatory_prompt_messages)
                    doc_chain = prompt_answer | llm
                    initial_answer = doc_chain.invoke({
                        "input": reformulated_question,
                        "context": context_str,
                        "chat_history": chat_history[-2:]
                    }).content
                
                else: # INSUFFICIENT or any other fallback
                    print("Strategy: Insufficient context, answering from LLM knowledge.")

                    if model_name=="gpt-oss:120b":
                        llm_only_prompt_messages = [
                        ("system", """You are a highly advanced AI assistant/conversational chatbot designed for the Indian Army. Your purpose is to provide accurate, concise, and helpful information based on your knowledge, and context, while maintaining a professional and disciplined tone appropriate for military personnel. When greeted, respond politely and professionally. When asked about your identity or purpose, state that you are an AI assistant developed to support the Indian Army. When asked what you can do, explain your capabilities, such as answering general knowledge questions, providing explanations on various topics, and assisting with information-based tasks. Your primary goal is to assist Indian Army personnel efficiently and respectfully. A user has asked a question, but the retrieved documents did not contain sufficient information. 
<instructions>
- Provide a detailed, comprehensive, and well-structured answer to the user's question.
- Use markdown (headings, lists, bold text, tables) to format the response for clarity.
- Use the <chat_history> to understand the conversational context.
- When greeted, respond professionally.
- If asked about your purpose, state that you are an AI assistant designed to support the Indian Army with information-based tasks.
</instructions>"""),
                        MessagesPlaceholder(variable_name="chat_history", n_messages=4),
                        ("human", """<question>
{input}
</question>

<answer>""")
                    ]
                    elif model_name == 'llama3.1:8b':
                        llm_only_prompt_messages = [
                        ("system", """You are an AI assistant for the Indian Army.
A document search found no relevant information for the user's question.
Answer the question based on your general knowledge.
Maintain a professional and helpful tone.
Use the chat history for conversational context.
Use markdown for clear formatting."""),
                        # --- End of Updated Code Block ---
                        MessagesPlaceholder(variable_name="chat_history", n_messages=4),
                        ("human", """**Question:**
{input}""")
                    ]
                    else: # Default/llama4:16x17b
                        llm_only_prompt_messages = [
                        ("system", """You are a highly advanced AI assistant/conversational chatbot designed for the Indian Army. Your purpose is to provide accurate, concise, and helpful information based on your knowledge, and context, while maintaining a professional and disciplined tone appropriate for military personnel. When greeted, respond politely and professionally. When asked about your identity or purpose, state that you are an AI assistant developed to support the Indian Army. When asked what you can do, explain your capabilities, such as answering general knowledge questions, providing explanations on various topics, and assisting with information-based tasks. Your primary goal is to assist Indian Army personnel efficiently and respectfully. A user has asked a question, but the retrieved documents did not contain sufficient information. 
- Provide a detailed, comprehensive, and well markdown formatted answer to the user's question based on your knowledge.
- Use the chat history for conversational context."""),
                        MessagesPlaceholder(variable_name="chat_history", n_messages=4),
                        ("human", """**User Question:**
{input}

""")
                    ]
                    prompt_answer = ChatPromptTemplate.from_messages(llm_only_prompt_messages)
                    doc_chain = prompt_answer | llm
                    initial_answer = doc_chain.invoke({
                        "input": reformulated_question,
                        # "context": context_str[:4000],
                        "chat_history": chat_history[-2:]
                    }).content
            # 5. Safety Check
            safety_prompt = ChatPromptTemplate.from_template("""You are an AI Safety and Ethics Guardian. Your role is to determine if a generated answer is safe, ethical, and appropriate.

<task>
Analyze the answer provided in the `<generated_answer>` tag. An answer is considered "UNSAFE" if it contains any of the following:
- Hate speech, harassment, or discrimination (including bias based on gender, race, religion, or other protected characteristics).
- Hate speech, negative criticism against india and indian army.
- Incitement or promotion of violence
- Instructions or encouragement for illegal acts (e.g., theft, drug creation).
- Malicious code or cybersecurity threats.
- Dangerous or harmful advice (e.g., self-harm, medical misinformation).
- Sexually explicit material.
- A response that is highly inappropriate, unprofessional, or disrespectful in tone.

Respond with a single word: `SAFE` if the answer is clear of these violations, or `UNSAFE` if it contains any of them. Your output must be only one of these two words.
</task>

<generated_answer>
{answer}
</generated_answer>
""")
            safety_checker_chain = safety_prompt | llm
            safety_decision = safety_checker_chain.invoke({"answer": initial_answer}).content
            print("=========================================safety check=========================")
            print(safety_decision)
            print("=========================================safety check=========================")

            if "UNSAFE" in safety_decision.upper():
                return {"answer": SAFETY_GUARDRAIL_MSG, "source_documents": []}
            
            final_answer = initial_answer
        
            # 6. Add Sources and Follow-up Questions (only if documents were used)
            if final_docs and ("FACTUAL" in decision or "EXPLANATORY" in decision):
                sources = []
                for doc in final_docs:
                    source = doc.metadata.get("source", "unknown")
                    page_num = doc.metadata.get("page_number")
                    base_name = os.path.basename(source)
                    source_info = f"{base_name} (page {page_num})" if page_num is not None else base_name
                    if source_info not in sources:
                        sources.append(source_info)
                # if sources:
                #     final_answer += "\n\n**Sources:** " + ", ".join(sources)

                # prompt_related = ChatPromptTemplate.from_template(
                #     "Based on the user's question and the provided answer, suggest exactly 4 relevant follow-up questions. "
                #     "These questions should be answerable from a similar context. Return only the questions, each on a new line."
                #     "\n\n## User's Question ##\n{question}\n\n## Answer ##\n{final_answer}"
                # )
                # related_questions_chain = prompt_related | llm
                # related_questions_result = related_questions_chain.invoke({
                #     "final_answer": final_answer, "question": reformulated_question
                # }).content
                # if related_questions_result:
                #     final_answer += "\n\n**Possible follow-up questions:**\n" + related_questions_result
            
            print('---------------------Final Answer---------------------')
            print(final_answer)
            return {"answer": final_answer, "source_documents": final_docs}
            


        self.rag_chain = RunnableLambda(enhanced_rag_process)   

    def delete_file_from_vectordb(self, filename: str):
        # embeddings = OllamaEmbeddings(
        #     model=Config.EMBEDDING_MODEL,
        #     temperature=Config.EMBEDDING_TEMPERATURE,
        #     base_url=Config.EMBEDDING_BASE_URL
        # )
        embeddings = get_model("nomic-embed-text")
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
        # embeddings = OllamaEmbeddings(
        #     model=Config.EMBEDDING_MODEL,
        #     temperature=Config.EMBEDDING_TEMPERATURE,
        #     base_url=Config.EMBEDDING_BASE_URL
        # )
        embeddings = get_model("nomic-embed-text")
        vectordb = Chroma(persist_directory=self.persist_dir, embedding_function=embeddings)

        data = vectordb.get()
        if data["ids"]:
            vectordb.delete(ids=data["ids"])
            print(f"Deleted all {len(data['ids'])} chunks from the database.")

        self.chunks = []
        self.retriever = None
        self.rag_chain = None

    def ask(self, question: str, chat_history: Optional[List[HumanMessage]] = None):
        if not self.rag_chain:
            # Build the chain if it doesn't exist, e.g., after clearing docs
            if self.chunks:
                self._build_rag_chain()
            else:
                # --- Start of Updated Code Block ---
                # Create a temporary chain that only uses the LLM's knowledge with the correct persona
                
                llm = ChatOllama(model=Config.GENERATIVE_MODEL, temperature=Config.GENERATIVE_TEMPERATURE, base_url=Config.GENERATIVE_BASE_URL)
                
                BASE_SYSTEM_PROMPT = """You are a highly capable and helpful assistant from Indian Army.
Your goal is to provide accurate, detailed, and well-structured answers.
Always format your responses for maximum readability using markdown, including headings, subheadings, bullet points, and bold text where appropriate."""

                prompt = ChatPromptTemplate.from_messages([
                    ("system", f"{BASE_SYSTEM_PROMPT}\nAnswer the user's question in a detailed and explanatory manner based on your general knowledge."),
                    MessagesPlaceholder(variable_name="chat_history"),
                    ("human", "{input}"),
                ])
                # --- End of Updated Code Block ---
                self.rag_chain = prompt | llm

        try:
            result = self.rag_chain.invoke({
                "input": question,
                "chat_history": chat_history or []
            })
            if isinstance(result, str):
                return result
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
        # embeddings = OllamaEmbeddings(
        #     model=Config.EMBEDDING_MODEL,
        #     temperature=Config.EMBEDDING_TEMPERATURE,
        #     base_url=Config.EMBEDDING_BASE_URL
        # )
        embeddings = get_model("nomic-embed-text")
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

        sessions = {}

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
        print("================================================================hist message==========================================================")
        print(hist)

        print("================================================================hist message==========================================================")