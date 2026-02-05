import os
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status

from schemas import *
from session import get_db
from ds import DocumentQuerySystem
from langchain_core.messages import HumanMessage, AIMessage
# from llm_chatbot.endpoint import QueryRequest
router = APIRouter()


# ----------------------------
# Status tracking
# ----------------------------
status_state = {"status": "Initializing...", "progress": 0.0}


def update_status(message: str, progress: float = None):
    """Callback to update RAG pipeline status"""
    status_state["status"] = message
    if progress is not None:
        status_state["progress"] = progress


# ----------------------------
# Models available
# ----------------------------
MODELS = {
    "llama4:16x17b":"Day to day task",
    "gpt-oss:120b":"Logical Thinking",
    "llama3.1:8b":"Fastest",
}


# ----------------------------
# API EndPoint
# ----------------------------
@router.get("/status", response_model=StatusResponse)
def get_status():
    """Check system initialization status"""
    return StatusResponse(**status_state)


@router.get("/models")
def get_models():
    """Return available models"""
    return {"models": list(MODELS.keys())}


@router.get("/documents")
def get_documents():
    """List documents and priority files"""
    data_dir = "data"
    files = os.listdir(data_dir) if os.path.exists(data_dir) else []
    priority_docs = ["army.pdf", "AMENDED JSSD VOL II 2014.pdf", "JSSD 2025 Compressed.pdf"]

    return {
        "total": len(files),
        "all_docs": files,
        "priority_docs": {doc: os.path.exists(os.path.join(data_dir, doc)) for doc in priority_docs},
    }


SHARED_DQS = None  # Will be initialized after models preload

def init_shared_dqs():
    global SHARED_DQS
    if SHARED_DQS is None:
        print("🚀 Initializing DocumentQuerySystem after model preload...")
        from ds import DocumentQuerySystem
        SHARED_DQS = DocumentQuerySystem(persist_dir="db")
    return SHARED_DQS

def get_dqs(session_id: str):
    if SHARED_DQS is None:
        raise RuntimeError("DQS not initialized yet — models may not be preloaded!")
    return SHARED_DQS

# ----------------------------
# New Chat API
# ----------------------------
@router.post("/new_chat", response_model=NewChatResponse, status_code=status.HTTP_201_CREATED)
async def new_chat(user_id: str, db=Depends(get_db)):
    print("user_id:", user_id)
    chat_id = uuid.uuid4()
    created_at = datetime.utcnow()
    await db["chat_sessions"].insert_one({
        "_id": str(chat_id),
        "user_id": user_id,
        "created_at": created_at,
    })
    return NewChatResponse(chat_id=chat_id, user_id=user_id, created_at=created_at)


# ----------------------------
# Query API
# ----------------------------
@router.post("/query", response_model=QueryResponse)
async def query_rag(request: QueryRequest, db=Depends(get_db)):
    print(request.model)
    session_id_str = str(request.chat_id)
  
    # Verify session exists
    session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
    if not session_doc:
        raise HTTPException(status_code=404, detail="Chat session not found")

    # Save user message
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "user",
        "content": request.prompt,
        "timestamp": datetime.utcnow(),
    })

    # Build history from Mongo
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]

    # Use shared DQS and seed its per-session history, then invoke via as_agent
    dqs = get_dqs(session_id_str )
    lc_history = []
    trimmed_history = history
    if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == request.prompt:
        trimmed_history = history[:-1]
    for h in trimmed_history:
        role = h.get("role", "user")
        content = h.get("content", "")
        if role == "assistant":
            lc_history.append(AIMessage(content=content))
        else:
            lc_history.append(HumanMessage(content=content))

    # Seed DQS session history so RunnableWithMessageHistory can access it
    dqs.seed_history(session_id_str, lc_history)
    agent = dqs.as_agent()
    ai = await agent.ainvoke({
        "input": request.prompt,
         "model": request.model, 
    }, config={"configurable": {"session_id": session_id_str}})
    answer_text = ai if isinstance(ai, str) else ai.get("answer", "")
    response = {"answer": answer_text, "query_type": "document_based"}

    # Save assistant message
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "assistant",
        "content": response["answer"],
        "timestamp": datetime.utcnow(),
    })

    # Reload full history
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    full_history = [Message(role=d.get("role", "assistant"), content=d.get("content", "")) async for d in history_docs]

    return QueryResponse(
        answer=response.get("answer", ""),
        query_type=response.get("query_type", "unknown"),
        history=full_history,
    )


# ----------------------------
# History API
# ----------------------------
@router.get("/history", response_model=UserHistoryResponse)
async def get_user_history(user_id: str = Query(...), db=Depends(get_db)):
    sessions_cursor = db["chat_sessions"].find({"user_id": user_id}).sort("created_at", 1)
    chats = []
    async for s in sessions_cursor:
        sid = s.get("_id")
        created_at = s.get("created_at")
        msgs_cursor = db["chat_messages"].find({"session_id": sid}).sort("timestamp", 1)
        messages = [MessageModel(role=m.get("role", "user"), content=m.get("content", "")) async for m in msgs_cursor]
        chat = ChatHistory(
            chat_id=uuid.UUID(str(sid)),
            created_at=created_at,
            messages=messages,
        )
        chats.append(chat)

    return UserHistoryResponse(user_id=user_id, chats=chats)


# ----------------------------
# Delete Chat API
# ----------------------------
@router.delete("/chat_sessions/{chat_id}", response_model=DeleteChatResponse)
async def delete_chat_session(chat_id: str, db=Depends(get_db)):
    # Delete the chat session document
    session_result = await db["chat_sessions"].delete_one({"_id": chat_id})
    # Delete all messages tied to this session
    messages_result = await db["chat_messages"].delete_many({"session_id": chat_id})

    if session_result.deleted_count == 0:
        # If no session found, return 404
        raise HTTPException(status_code=404, detail="Chat session not found")

    return DeleteChatResponse(
        success=True,
        deleted_session_count=session_result.deleted_count,
        deleted_message_count=messages_result.deleted_count,
    )