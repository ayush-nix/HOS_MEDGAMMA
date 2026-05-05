import json 
import asyncio
import os
import uuid
from datetime import datetime, timezone
from typing import List, Optional
import shutil
import base64
import io
import traceback
from io import BytesIO
from fastapi import APIRouter, Depends, HTTPException, Query, status, UploadFile, File, Request, Form
from fastapi.responses import FileResponse, StreamingResponse
from schemas import (
    QueryRequest, QueryResponse, StatusResponse, NewChatResponse,
    Message, MessageModel, ChatHistory, UserHistoryResponse,
    RenameChatRequest, RenameChatResponse, DeleteChatResponse,
)
from session import get_db
from ds import DocumentQuerySystem, check_input_safety
from langchain_core.messages import HumanMessage, AIMessage
import json
import asyncio
from PIL import Image
# from llm_chatbot.endpoint import QueryRequest
router = APIRouter()

def _ensure_utc_aware(dt):
    """Normalize datetimes to timezone-aware UTC for stable API serialization."""
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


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
    # "llama4:16x17b":"Day to day task",
    # "gpt-oss:120b":"Logical Thinking",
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
    created_at = datetime.now(timezone.utc)
    # Do not persist on creation; session is saved lazily on first message.
    return NewChatResponse(chat_id=chat_id, user_id=user_id, created_at=created_at)


# ----------------------------
# Query API
# ----------------------------
# @router.post("/query", response_model=QueryResponse)
# async def query_rag(request: QueryRequest, db=Depends(get_db)):
#     print(request.model)
#     session_id_str = str(request.chat_id)
#     user_id = (request.user_id or "").strip()
#     if not user_id:
#         raise HTTPException(status_code=400, detail="user_id is required")

#     # Lazily create session only when first message is sent.
#     session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
#     if not session_doc:
#         await db["chat_sessions"].insert_one({
#             "_id": session_id_str,
#             "user_id": user_id,
#             "created_at": datetime.utcnow(),
#         })
#     elif session_doc.get("user_id") != user_id:
#         raise HTTPException(status_code=403, detail="Chat session access denied")

#     # Save user message
#     await db["chat_messages"].insert_one({
#         "session_id": session_id_str,
#         "role": "user",
#         "content": request.prompt,
#         "timestamp": datetime.utcnow(),
#     })

#     # Build history from Mongo
#     history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
#     history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]

#     # Use shared DQS and seed its per-session history, then invoke via as_agent
#     dqs = get_dqs(session_id_str )
#     lc_history = []
#     trimmed_history = history
#     if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == request.prompt:
#         trimmed_history = history[:-1]
#     for h in trimmed_history:
#         role = h.get("role", "user")
#         content = h.get("content", "")
#         if role == "assistant":
#             lc_history.append(AIMessage(content=content))
#         else:
#             lc_history.append(HumanMessage(content=content))

#     # Seed DQS session history so RunnableWithMessageHistory can access it
#     dqs.seed_history(session_id_str, lc_history)
#     agent = dqs.as_agent()
#     ai = await agent.ainvoke({
#         "input": request.prompt,
#          "model": request.model, 
#     }, config={"configurable": {"session_id": session_id_str}})
#     answer_text = ai if isinstance(ai, str) else ai.get("answer", "")
#     response = {"answer": answer_text, "query_type": "document_based"}

#     # Save assistant message
#     await db["chat_messages"].insert_one({
#         "session_id": session_id_str,
#         "role": "assistant",
#         "content": response["answer"],
#         "timestamp": datetime.utcnow(),
#     })

#     # Reload full history
#     history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
#     full_history = [Message(role=d.get("role", "assistant"), content=d.get("content", "")) async for d in history_docs]

#     return QueryResponse(
#         answer=response.get("answer", ""),
#         query_type=response.get("query_type", "unknown"),
#         history=full_history,
#     )

# ----------------------------
# Helper: Convert UploadFile images to base64
# ----------------------------
async def convert_upload_images_to_base64(images: List[UploadFile]) -> List[str]:
    """Convert uploaded image files to base64 strings with proper MIME types"""
    base64_images = []
    
    if not images:
        return base64_images
    
    for image_file in images:
        try:
            # Read file content
            contents = await image_file.read()
            
            # Validate it's an image
            try:
                img = Image.open(BytesIO(contents))
            except Exception:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid image file: {image_file.filename}"
                )
            
            # Check file size (5MB limit)
            if len(contents) > 5 * 1024 * 1024:
                raise HTTPException(
                    status_code=413,
                    detail=f"Image {image_file.filename} exceeds 5MB limit"
                )
            
            # Get MIME type from file or detect from content
            mime_type = image_file.content_type or "image/jpeg"
            if mime_type.startswith("image/"):
                mime_type = mime_type
            else:
                mime_type = "image/jpeg"
            
            # Convert to base64 with data URI prefix
            b64_str = base64.b64encode(contents).decode('utf-8')
            data_uri = f"data:{mime_type};base64,{b64_str}"
            base64_images.append(data_uri)
            
            # Reset file pointer for potential future reads
            await image_file.seek(0)
            
        except HTTPException:
            raise
        except Exception as e:
            print(f"Error converting image {image_file.filename}: {e}")
            raise HTTPException(
                status_code=500,
                detail=f"Failed to process image: {str(e)}"
            )
    
    return base64_images


# ----------------------------
# Query API - Handles multipart form data with images
# ----------------------------
@router.post("/query", response_model=QueryResponse)
async def query_rag(
    request: Request,
    db=Depends(get_db)
):
    """
    Process user query with optional image attachments.
    Accepts multipart/fo rm-data from frontend.
    """
    try:
        # Parse multipart form data manually to avoid validation errors with binary data
        form_data = await request.form()
        print(form_data)
        
        chat_id = form_data.get('chat_id')
        model = form_data.get('model')
        prompt = form_data.get('prompt')
        user_id = form_data.get('user_id')
        
        # Validate required fields
        if not chat_id or not model or not prompt:
            raise HTTPException(
                status_code=400, 
                detail="Missing required fields: chat_id, model, prompt"
            )
        
        # Get images from form data (can be multiple)
        images = form_data.getlist('images')
        
        print(f"Query received - Model: {model}, User: {user_id}, Images: {len(images) if images else 0}")
        
        session_id_str = str(chat_id)
        user_id_clean = (user_id or "").strip()
        if not user_id_clean:
            raise HTTPException(status_code=400, detail="user_id is required")

        # Convert uploaded images to base64
        images_base64 = []
        if images:
            try:
                images_base64 = await convert_upload_images_to_base64(images)
                print(f"Converted {len(images_base64)} images to base64")
            except HTTPException as e:
                raise e
            except Exception as e:
                print(f"Error processing images: {e}")
                raise HTTPException(status_code=500, detail=f"Failed to process images: {str(e)}")

    except HTTPException:
        raise
    except Exception as e:
        print(f"Error parsing form data: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=400, detail=f"Invalid request format: {str(e)}")

    # =================================================================
    # TIER 1: Input Safety Check via Llama Guard (before any DB writes)
    # =================================================================
    is_safe, rejection_msg = check_input_safety(prompt)
    if not is_safe:
        return QueryResponse(
            answer=rejection_msg,
            query_type="blocked",
            history=[],
        )

    # Lazily create session only when first message is sent.
    session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
    if not session_doc:
        await db["chat_sessions"].insert_one({
            "_id": session_id_str,
            "user_id": user_id_clean,
            "created_at": datetime.now(timezone.utc),
        })
    elif session_doc.get("user_id") != user_id_clean:
        raise HTTPException(status_code=403, detail="Chat session access denied")

    # Save user message (text only — images are NEVER persisted for privacy)
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "user",
        "content": prompt,
        "timestamp": datetime.now(timezone.utc),
    })

    # Build history from Mongo
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]

    # Use shared DQS and seed its per-session history
    dqs = get_dqs(session_id_str)
    lc_history = []
    trimmed_history = history
    if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == prompt:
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

    # Pass images into the agent invoke
    try:
        ai = await agent.ainvoke(
            {
                "input": prompt,
                "model": model,
                "images": images_base64 if images_base64 else None,
            },
            config={"configurable": {"session_id": session_id_str}},
        )
        print("=|="*9)
        print(ai)
        answer_text = ai if isinstance(ai, str) else ai.get("answer", "")
        query_type = "vision_based" if images_base64 else "document_based"
    except Exception as e:
        print(f"Error invoking agent: {e}")
        traceback.print_exc()
        answer_text = f"Error processing query: {str(e)}"
        query_type = "error"
    
    response = {"answer": answer_text, "query_type": query_type}

    # Save assistant message (text only — no images)
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "assistant",
        "content": response["answer"],
        "timestamp": datetime.now(timezone.utc),
    })

    # Reload full history
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    full_history = [
        Message(role=d.get("role", "assistant"), content=d.get("content", ""))
        async for d in history_docs
    ]

    return QueryResponse(
        answer=response.get("answer", ""),
        query_type=response.get("query_type", "unknown"),
        history=full_history,
    )

# # ----------------------------
# # Streaming Query API (SSE)
# # ----------------------------

# @router.post("/query/stream")
# async def query_rag_stream(request: Request, body: QueryRequest, db=Depends(get_db)):
#     session_id_str = str(body.chat_id)
#     user_id = (body.user_id or "").strip()
#     if not user_id:
#         raise HTTPException(status_code=400, detail="user_id is required")

#     # Lazily create session only when first message is sent.
#     session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
#     if not session_doc:
#         await db["chat_sessions"].insert_one({
#             "_id": session_id_str,
#             "user_id": user_id,
#             "created_at": datetime.utcnow(),
#         })
#     elif session_doc.get("user_id") != user_id:
#         raise HTTPException(status_code=403, detail="Chat session access denied")
#     # Save user message
#     await db["chat_messages"].insert_one({
#         "session_id": session_id_str,
#         "role": "user",
#         "content": body.prompt,
#         "timestamp": datetime.utcnow(),
#     })
#     # Build history from Mongo
#     history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
#     history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]
#     dqs = get_dqs(session_id_str)
#     lc_history = []
#     trimmed_history = history
#     if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == body.prompt:
#         trimmed_history = history[:-1]
#     for h in trimmed_history:
#         role = h.get("role", "user")
#         content = h.get("content", "")
#         if role == "assistant":
#             lc_history.append(AIMessage(content=content))
#         else:
#             lc_history.append(HumanMessage(content=content))
#     dqs.seed_history(session_id_str, lc_history)
#     def sse(event: str, payload: dict):
#         return f"event: {event}\ndata: {json.dumps(payload)}\n\n"
#     async def event_gen():
#         full_answer = ""
#         stream = None
#         try:
#             yield sse("status", {"message": ":magnifying_glass: Understanding question..."})
#             # We run router/retrieval inside astream_answer; emit a general status for retrieval start
#             yield sse("status", {"message": ":page_facing_up: Searching documents..."})
#             yield sse("status", {"message": ":brain: Generating answer..."})
#             stream = dqs.astream_answer(
#                 question=body.prompt,
#                 chat_history=lc_history,
#                 model=body.model,
#             )
#             async for token in stream:
#                 if await request.is_disconnected():
#                     # Client aborted; close stream and stop
#                     if stream:
#                         await stream.aclose()
#                     return
#                 if not token:
#                     continue
#                 full_answer += token
#                 yield sse("token", {"token": token})
#             yield sse("done", {"answer": full_answer})
#             # Persist assistant message
#             if full_answer:
#                 await db["chat_messages"].insert_one({
#                     "session_id": session_id_str,
#                     "role": "assistant",
#                     "content": full_answer,
#                     "timestamp": datetime.utcnow(),
#                 })
#         except asyncio.CancelledError:
#             if stream:
#                 await stream.aclose()
#             # No message persisted on cancel
#             return
#         except Exception as e:
#             yield sse("error", {"error": str(e)})
#         finally:
#             if stream:
#                 try:
#                     await stream.aclose()
#                 except Exception:
#                     pass
#     return StreamingResponse(
#         event_gen(),
#         media_type="text/event-stream",
#         headers={
#             "Cache-Control": "no-cache",
#             "Connection": "keep-alive",
#             "X-Accel-Buffering": "no",
#         },
#     )

# ----------------------------
# Streaming Query API (SSE)
# ----------------------------
@router.post("/query/stream")
async def query_rag_stream(
    request: Request,
    db=Depends(get_db)
):
    """
    Stream query response token-by-token with optional image attachments.
    """
    try:
        # Parse multipart form data manually to avoid validation errors with binary data
        form_data = await request.form()
        
        chat_id = form_data.get('chat_id')
        model = form_data.get('model')
        prompt = form_data.get('prompt')
        user_id = form_data.get('user_id')
        
        # Validate required fields
        if not chat_id or not model or not prompt:
            async def error_gen():
                yield sse("error", {"error": "Missing required fields: chat_id, model, prompt"})
            return StreamingResponse(error_gen(), media_type="text/event-stream")
        
        # Get images from form data (can be multiple)
        images = form_data.getlist('images')
        
        session_id_str = str(chat_id)
        user_id_clean = (user_id or "").strip()
        if not user_id_clean:
            async def error_gen():
                yield sse("error", {"error": "user_id is required"})
            return StreamingResponse(error_gen(), media_type="text/event-stream")

        # Convert uploaded images to base64
        images_base64 = []
        if images:
            try:
                images_base64 = await convert_upload_images_to_base64(images)
                print(f"Stream: Converted {len(images_base64)} images to base64")
            except HTTPException as e:
                async def error_gen():
                    yield sse("error", {"error": e.detail})
                return StreamingResponse(error_gen(), media_type="text/event-stream")
            except Exception as e:
                print(f"Error processing images: {e}")
                async def error_gen():
                    yield sse("error", {"error": f"Failed to process images: {str(e)}"})
                return StreamingResponse(error_gen(), media_type="text/event-stream")
                
    except Exception as e:
        print(f"Error parsing form data: {e}")
        traceback.print_exc()
        async def error_gen():
            yield sse("error", {"error": f"Invalid request format: {str(e)}"})
        return StreamingResponse(error_gen(), media_type="text/event-stream")

    # =================================================================
    # TIER 1: Input Safety Check via Llama Guard (before any DB writes)
    # =================================================================
    is_safe, rejection_msg = check_input_safety(prompt)
    if not is_safe:
        async def blocked_gen():
            yield sse("blocked", {"answer": rejection_msg})

        return StreamingResponse(
            blocked_gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    # Lazily create session
    session_doc = await db["chat_sessions"].find_one({"_id": session_id_str})
    if not session_doc:
        await db["chat_sessions"].insert_one({
            "_id": session_id_str,
            "user_id": user_id_clean,
            "created_at": datetime.now(timezone.utc),
        })
    elif session_doc.get("user_id") != user_id_clean:
        raise HTTPException(status_code=403, detail="Chat session access denied")

    # Save user message (text only — images never persisted)
    await db["chat_messages"].insert_one({
        "session_id": session_id_str,
        "role": "user",
        "content": prompt,
        "timestamp": datetime.now(timezone.utc),
    })

    # Build history from Mongo
    history_docs = db["chat_messages"].find({"session_id": session_id_str}).sort("timestamp", 1)
    history = [{"role": d.get("role", "user"), "content": d.get("content", "")} async for d in history_docs]

    dqs = get_dqs(session_id_str)
    lc_history = []
    trimmed_history = history
    if history and history[-1].get("role", "user") == "user" and history[-1].get("content", "") == prompt:
        trimmed_history = history[:-1]
    for h in trimmed_history:
        role = h.get("role", "user")
        content = h.get("content", "")
        if role == "assistant":
            lc_history.append(AIMessage(content=content))
        else:
            lc_history.append(HumanMessage(content=content))

    dqs.seed_history(session_id_str, lc_history)

    async def event_gen():
        full_answer = ""
        stream = None
        try:
            yield sse("status", {"message": "🔍 Understanding question..."})

            # Dynamic status based on image presence
            if not images_base64:
                yield sse("status", {"message": "📄 Searching documents..."})
            else:
                yield sse("status", {"message": "🖼️ Processing images..."})

            yield sse("status", {"message": "🧠 Generating answer..."})

            # Pass images into the stream
            stream = dqs.astream_answer(
                question=prompt,
                chat_history=lc_history,
                model=model,
                images=images_base64 if images_base64 else None,
            )

            async for token in stream:
                if await request.is_disconnected():
                    if stream:
                        await stream.aclose()
                    return
                if not token:
                    continue
                full_answer += token
                yield sse("token", {"token": token})

            yield sse("done", {"answer": full_answer})

            # Persist assistant message (text only)
            if full_answer:
                await db["chat_messages"].insert_one({
                    "session_id": session_id_str,
                    "role": "assistant",
                    "content": full_answer,
                    "timestamp": datetime.now(timezone.utc),
                })
        except asyncio.CancelledError:
            if stream:
                await stream.aclose()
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
        created_at = _ensure_utc_aware(s.get("created_at"))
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