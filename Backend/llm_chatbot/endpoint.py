import os
import uuid
from datetime import datetime

from typing import List
import shutil
from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Request
from fastapi.responses import FileResponse, StreamingResponse
from schemas import *
from session import get_db
from ds import DocumentQuerySystem
from langchain_core.messages import HumanMessage, AIMessage
import json 
import asyncio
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
    """List all documents in the vector database"""
    try:
        dqs = get_dqs("list_session")
        documents = dqs.get_available_documents()
        
        # Convert to list format
        doc_list = [
            {
                "filename": filename,
                "source": info["source"],
                "chunks": info["chunks"]
            }
            for filename, info in documents.items()
        ]
        
        return {
            "success": True,
            "total": len(doc_list),
            "documents": doc_list
        }
    except Exception as e:
        return {
            "success": False,
            "total": 0,
            "documents": [],
            "error": str(e)
        }



# @router.post("/upload")
# async def upload_files(
#     files: List[UploadFile] = File(...)):
 #    """Upload files and ingest into document query system."""
  #   upload_path = f"data/"
  #   os.makedirs(upload_path, exist_ok=True)
  #   uploaded_filenames = []
  #   for file in files:
  #       file_path = os.path.join(upload_path, file.filename)
  #       with open(file_path, "wb") as f:
  #           f.write(await file.read())
  #       uploaded_filenames.append(file.filename)

   #  dq = get_dq()
     # user_files = get_user_files(user_id, session_id)
   #  uploaded_path = [os.path.join(upload_path, name) for name in uploaded_filenames]
    # ingest_results = dq.ingest_files(uploaded_path) 
    
    # return {
     #    "status": "uploaded",
      #   "filenames": uploaded_filenames,

       #  "ingest_results": ingest_results
    # }

# def get_dq() -> DocumentQuerySystem:
 #    """Get or create DocumentQuerySystem for user session."""
   
    
  #   persist_path = f"db/"
   #  dq = DocumentQuerySystem(persist_dir=persist_path)
     
    # return dq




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
    # Do not persist on creation; session is saved lazily on first message.
    return NewChatResponse(chat_id=chat_id, user_id=user_id, created_at=created_at)


# ----------------------------
# Query API
# ----------------------------
@router.post("/query", response_model=QueryResponse)
async def query_rag(request: QueryRequest, db=Depends(get_db)):
    print(request.model)
    session_id_str = str(request.chat_id)
    user_id = (request.user_id or "").strip()
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")

    # Lazily create session only when first message is sent.
    session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
    if not session_doc:
        await db["chat_sessions"].insert_one({
            "_id": session_id_str,
            "user_id": user_id,
            "created_at": datetime.utcnow(),
        })
    elif session_doc.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Chat session access denied")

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
# Streaming Query API (SSE)
# ----------------------------

@router.post("/query/stream")
async def query_rag_stream(request: Request, body: QueryRequest, db=Depends(get_db)):
    session_id_str = str(body.chat_id)
    user_id = (body.user_id or "").strip()
    if not user_id:
        raise HTTPException(status_code=400, detail="user_id is required")

    # Lazily create session only when first message is sent.
    session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
    if not session_doc:
        await db["chat_sessions"].insert_one({
            "_id": session_id_str,
            "user_id": user_id,
            "created_at": datetime.utcnow(),
        })
    elif session_doc.get("user_id") != user_id:
        raise HTTPException(status_code=403, detail="Chat session access denied")
    # Save user message
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "user",
        "content": body.prompt,
        "timestamp": datetime.utcnow(),
    })
    # Build history from Mongo
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]
    dqs = get_dqs(session_id_str)
    lc_history = []
    trimmed_history = history
    if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == body.prompt:
        trimmed_history = history[:-1]
    for h in trimmed_history:
        role = h.get("role", "user")
        content = h.get("content", "")
        if role == "assistant":
            lc_history.append(AIMessage(content=content))
        else:
            lc_history.append(HumanMessage(content=content))
    dqs.seed_history(session_id_str, lc_history)
    def sse(event: str, payload: dict):
        return f"event: {event}\ndata: {json.dumps(payload)}\n\n"
    async def event_gen():
        full_answer = ""
        stream = None
        try:
            yield sse("status", {"message": ":magnifying_glass: Understanding question..."})
            # We run router/retrieval inside astream_answer; emit a general status for retrieval start
            yield sse("status", {"message": ":page_facing_up: Searching documents..."})
            yield sse("status", {"message": ":brain: Generating answer..."})
            stream = dqs.astream_answer(
                question=body.prompt,
                chat_history=lc_history,
                model=body.model,
            )
            async for token in stream:
                if await request.is_disconnected():
                    # Client aborted; close stream and stop
                    if stream:
                        await stream.aclose()
                    return
                if not token:
                    continue
                full_answer += token
                yield sse("token", {"token": token})
            yield sse("done", {"answer": full_answer})
            # Persist assistant message
            if full_answer:
                await db["chat_messages"].insert_one({
                    "session_id": session_id_str,
                    "role": "assistant",
                    "content": full_answer,
                    "timestamp": datetime.utcnow(),
                })
        except asyncio.CancelledError:
            if stream:
                await stream.aclose()
            # No message persisted on cancel
            return
        except Exception as e:
            yield sse("error", {"error": str(e)})
        finally:
            if stream:
                try:
                    await stream.aclose()
                except Exception:
                    pass
    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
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
        name = s.get("name")
        msgs_cursor = db["chat_messages"].find({"session_id": sid}).sort("timestamp", 1)
        messages = [MessageModel(role=m.get("role", "user"), content=m.get("content", "")) async for m in msgs_cursor]
        if len(messages) == 0:
            # Cleanup legacy empty sessions so they never appear in history.
            await db["chat_sessions"].delete_one({"_id": sid, "user_id": user_id})
            continue
        chat = ChatHistory(
            chat_id=uuid.UUID(str(sid)),
            created_at=created_at,
            name=name,
            messages=messages,
        )
        chats.append(chat)

    return UserHistoryResponse(user_id=user_id, chats=chats)


# ----------------------------
# Rename Chat API
# ----------------------------
@router.patch("/chat_sessions/{chat_id}/rename", response_model=RenameChatResponse)
async def rename_chat_session(chat_id: str, body: RenameChatRequest, db=Depends(get_db)):
    result = await db["chat_sessions"].update_one(
        {"_id": chat_id},
        {"$set": {"name": body.name}},
    )
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return RenameChatResponse(success=True, chat_id=chat_id, name=body.name)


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

@router.get("/documents")
def get_documents():
    """List all documents in the vector database"""
    try:
        dqs = get_dqs("list_session")
        documents = dqs.get_available_documents()
        
        # Convert to list format
        doc_list = [
            {
                "filename": filename,
                "source": info["source"],
                "chunks": info["chunks"]
            }
            for filename, info in documents.items()
        ]
        
        return {
            "success": True,
            "total": len(doc_list),
            "documents": doc_list
        }
    except Exception as e:
        return {
            "success": False,
            "total": 0,
            "documents": [],
            "error": str(e)
        }

# ----------------------------
# Upload Documents API
# ----------------------------
@router.post("/upload")
async def upload_documents(files: List[UploadFile] = File(...)):
    """Upload PDF documents to the RAG system"""
    data_dir = "data"
    os.makedirs(data_dir, exist_ok=True)
    saved_paths = []
    
    try:
        print(f"Received {len(files)} files for upload")
        # Save files to data folder
        for file in files:
           print(f"Processing file: {file.filename}")
           file_path = os.path.join(data_dir, file.filename)
           with open(file_path, "wb") as f:
               f.write(await file.read())
           saved_paths.append(file_path)
           print(f"Saved to: {file_path}")
        
        #  Ingest files into vector DB
        print("Getting DQS instance...")
        dqs = get_dqs("upload")
        print("Ingesting files...")
        result = dqs.ingest_files(saved_paths)
        print(f"Ingestion complete: {result}")
        
        return {
            "success": True,
            "message": f"Uploaded {len(files)} files"
        }
    except Exception as e:
       print(f"ERROR in upload: {type(e).__name__}: {str(e)}")
       import traceback
       traceback.print_exc()
        # Clean up on error
       for path in saved_paths:
           if os.path.exists(path):
               os.remove(path)
       raise HTTPException(status_code=500, detail=str(e))


# ----------------------------
# Delete Document API
# ----------------------------
@router.delete("/documents/{filename}")
async def delete_document(filename: str):
    """Delete a document from the RAG system and data folder"""
    try:
        # Delete from vector DB
        dqs = get_dqs("delete")
        dqs.delete_file_from_vectordb(filename)
        
        # Delete from data folder
        data_dir = "data"
        file_path = os.path.join(data_dir, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
        
        return {"success": True, "message": f"Deleted {filename}"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ----------------------------
# Download Document API
# ----------------------------
@router.get("/documents/{filename}/download")
async def download_document(filename: str):
    """Download a document from the data folder"""
    try:
        data_dir = "data"
        file_path = os.path.join(data_dir, filename)
        
        if not os.path.exists(file_path):
            raise HTTPException(status_code=404, detail=f"File {filename} not found")
        return FileResponse(
            path=file_path,
            filename=filename,
            media_type='application/pdf'
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
