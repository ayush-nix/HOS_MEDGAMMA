import logging
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from auth import require_hospital_chat_access
from database import get_mongo_client
from models.models import ChatSession, ChatMessage

from core.conversation_handler import conversation_handler
from core.query_understanding import QueryUnderstandingEngine
from core.schema_introspector import SchemaIntrospector
from core.schema_pruner import SchemaPruner
from core.sql_generator import MedicalSQLGenerator
from core.sql_executor import SQLExecutor
from core.answer_synthesizer import AnswerSynthesizer
from core.sql_validator import validate_sql

logger = logging.getLogger("medical")
router = APIRouter(prefix="/chat", tags=["chat"])

# ── Pipeline singletons (shared across requests) ───────────────
db_executor = SQLExecutor()
schema_introspector = SchemaIntrospector()
query_engine = QueryUnderstandingEngine()
schema_pruner = SchemaPruner()
sql_generator = MedicalSQLGenerator()
answer_synthesizer = AnswerSynthesizer()


# ── Endpoints ──────────────────────────────────────────────────
@router.post("/new")
async def create_hospital_chat_session(current_user=Depends(require_hospital_chat_access)):
    """Create new chat session for hospital user"""
    mongo = get_mongo_client()
    if not mongo:
        raise HTTPException(status_code=503, detail="Chat storage not available")

    try:
        chat_id = str(uuid.uuid4())
        created_at = datetime.now(timezone.utc)

        chats_collection = mongo.hospital_chats.chat_sessions
        session_data = {
            "_id": chat_id,
            "user_id": str(current_user.id),
            "name": "New Hospital Chat",
            "created_at": created_at,
            "updated_at": created_at,
            "message_count": 0,
        }
        await chats_collection.insert_one(session_data)

        logger.info(f"Created hospital chat session {chat_id} for user {current_user.id}")
        return {"chat_id": chat_id, "message": "Chat session created"}

    except Exception as e:
        logger.error(f"Error creating chat session: {e}")
        raise HTTPException(status_code=500, detail="Failed to create chat session")


@router.post("/message")
async def send_hospital_chat_message(
    query_data: dict,
    current_user=Depends(require_hospital_chat_access),
):
    """Send message to hospital chat with complete NL2SQL processing"""
    mongo = get_mongo_client()
    if not mongo:
        raise HTTPException(status_code=503, detail="Chat storage not available")

    user_id = str(current_user.id)
    query = query_data.get("message", "")
    session_id = query_data.get("session_id")

    try:
        # Store user message
        messages_collection = mongo.hospital_chats.chat_messages
        message_data = {
            "session_id": session_id,
            "user_id": user_id,
            "role": "user",
            "content": query,
            "timestamp": datetime.utcnow(),
        }
        await messages_collection.insert_one(message_data)

        # Auto-rename chat if it has a default name
        try:
            chats_collection = mongo.hospital_chats.chat_sessions
            session = await chats_collection.find_one({"_id": session_id})
            if session:
                current_name = session.get("name", "")
                if current_name in ["New Hospital Chat", "New Chat", ""]:
                    words = query.split()
                    new_name = " ".join(words[:5])
                    if not new_name:
                        new_name = query[:35]
                    elif len(new_name) > 35:
                        new_name = new_name[:32] + "..."

                    await chats_collection.update_one(
                        {"_id": session_id},
                        {"$set": {"name": new_name, "updated_at": datetime.utcnow()}},
                    )
                    logger.info(
                        f"Auto-renamed chat {session_id} from '{current_name}' to '{new_name}'"
                    )
            else:
                logger.warning(f"Could not find session {session_id} for auto-rename")
        except Exception as e:
            logger.error(f"Failed to auto-rename chat: {e}")

        # Process with complete NL2SQL pipeline
        try:
            # 1. Conversational layer
            conv = conversation_handler.classify_and_respond(query, session_id)
            if not conv["is_data_query"]:
                assistant_response = conv["response"]
                sql_query = None
                query_result = None
            else:
                enriched_query = conv["enriched_query"]

                # 2. Query Understanding
                plan = await query_engine.understand(enriched_query)

                # 3. Schema Pruner
                pruned_schema = schema_pruner.prune(enriched_query, plan)

                # 4. SQL Generation
                gen_result = await sql_generator.generate(
                    original_query=enriched_query,
                    resolved_question=plan.get("resolved_question", enriched_query),
                    schema_ddl=pruned_schema["schema_ddl"],
                    table_name="admissions_v2",
                    enum_values=pruned_schema.get("enum_values", ""),
                    reasoning=plan.get("reasoning", ""),
                    target_columns=plan.get("target_columns"),
                    filter_conditions=plan.get("filter_conditions"),
                    aggregation=plan.get("aggregation"),
                    group_by=plan.get("group_by"),
                    order_by=plan.get("order_by"),
                    limit=plan.get("limit"),
                    business_hints=plan.get("business_hints"),
                    valid_column_names=pruned_schema.get("valid_column_names", []),
                    intent_types=plan.get("intent_types"),
                    column_metadata=schema_pruner.columns,
                    column_profiles=schema_pruner.column_profiles,
                )

                sql_query = gen_result["sql"]

                # 5. SQL Validation
                all_cols = {c["name"].lower() for c in schema_pruner.columns}
                col_types = {
                    c["name"].lower(): c.get("type", "") for c in schema_pruner.columns
                }
                validation = validate_sql(
                    sql=sql_query,
                    valid_columns=all_cols,
                    valid_tables={"admissions_v2"},
                    column_types=col_types,
                    column_profiles=schema_pruner.column_profiles,
                    pruned_columns=set(pruned_schema.get("valid_column_names", [])),
                )

                if not validation.passed:
                    logger.error(f"SQL validation failed: {validation.error}")
                    final_sql = sql_query
                else:
                    final_sql = validation.fixed_sql

                # 6. SQL Execution
                query_result = db_executor.execute(final_sql)

                # 7. Answer Synthesis
                assistant_response = await answer_synthesizer.synthesize(
                    enriched_query, final_sql, query_result
                )

                # Record Turn
                conversation_handler.record_turn(
                    session_id, query, final_sql, assistant_response
                )

        except Exception as e:
            logger.error(f"Error processing hospital query: {e}")
            assistant_response = (
                f"I apologize, but I encountered an error while processing your query: {str(e)}"
            )
            sql_query = None
            query_result = None

        # Store assistant response
        assistant_message_data = {
            "session_id": session_id,
            "user_id": user_id,
            "role": "assistant",
            "content": assistant_response,
            "timestamp": datetime.utcnow(),
            "sql_query": sql_query,
            "query_result": query_result,
        }
        await messages_collection.insert_one(assistant_message_data)

        return {
            "answer": assistant_response,
            "session_id": session_id,
            "sql": sql_query,
            "data": query_result,
        }

    except Exception as e:
        logger.error(f"Chat message error: {e}")
        raise HTTPException(status_code=500, detail="Failed to process message")


@router.get("/history")
async def get_hospital_chat_history(current_user=Depends(require_hospital_chat_access)):
    """Get user's hospital chat history"""
    mongo = get_mongo_client()
    if not mongo:
        raise HTTPException(status_code=503, detail="Chat storage not available")

    try:
        chats_collection = mongo.hospital_chats.chat_sessions
        messages_collection = mongo.hospital_chats.chat_messages

        sessions_cursor = await chats_collection.find(
            {"user_id": str(current_user.id)}
        ).sort("created_at", 1).to_list(None)
        result = []

        for s in sessions_cursor:
            sid = s.get("_id")
            created_at = s.get("created_at")
            updated_at = s.get("updated_at", created_at)
            name = s.get("name", "New Hospital Chat")

            msgs_cursor = await messages_collection.find(
                {"session_id": sid}
            ).sort("timestamp", 1).to_list(None)
            messages = []
            for m in msgs_cursor:
                message_model = ChatMessage(
                    session_id=m.get("session_id"),
                    user_id=m.get("user_id"),
                    role=m.get("role", "user"),
                    content=m.get("content", ""),
                    timestamp=m.get("timestamp"),
                    sql_query=m.get("sql_query"),
                    query_result=m.get("query_result"),
                )
                messages.append(message_model)

            if len(messages) == 0:
                # Cleanup empty sessions
                await chats_collection.delete_one({"_id": sid})
                continue

            chat_session = ChatSession(
                chat_id=sid,
                user_id=str(current_user.id),
                name=name,
                created_at=created_at,
                updated_at=updated_at,
                message_count=len(messages),
            )
            messages_dict = [
                {
                    "role": msg.role,
                    "content": msg.content,
                    "sql_query": msg.sql_query,
                    "query_result": msg.query_result,
                }
                for msg in messages
            ]
            print(messages_dict, "===================================msg dic")
            result.append(
                {
                    "chat_id": chat_session.chat_id,
                    "user_id": chat_session.user_id,
                    "name": chat_session.name,
                    "created_at": chat_session.created_at,
                    "updated_at": chat_session.updated_at,
                    "message_count": chat_session.message_count,
                    "messages": messages_dict,
                }
            )

        return {"user_id": str(current_user.id), "chats": result}

    except Exception as e:
        logger.error(f"Error getting chat history: {e}")
        raise HTTPException(status_code=500, detail="Failed to get chat history")


@router.delete("/delete")
async def delete_hospital_chat_session(
    chat_id: str,
    current_user=Depends(require_hospital_chat_access),
):
    """Delete a hospital chat session and all its messages"""
    mongo = get_mongo_client()
    if not mongo:
        raise HTTPException(status_code=503, detail="Chat storage not available")

    try:
        chats_collection = mongo.hospital_chats.chat_sessions
        messages_collection = mongo.hospital_chats.chat_messages

        session = await chats_collection.find_one(
            {"_id": chat_id, "user_id": str(current_user.id)}
        )
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")

        await messages_collection.delete_many({"session_id": chat_id})
        await chats_collection.delete_one({"_id": chat_id})

        logger.info(f"Deleted hospital chat session {chat_id} for user {current_user.id}")
        return {"message": "Chat session deleted successfully"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error deleting chat session: {e}")
        raise HTTPException(status_code=500, detail="Failed to delete chat session")


@router.patch("/rename")
async def rename_hospital_chat_session(
    rename_data: dict,
    current_user=Depends(require_hospital_chat_access),
):
    """Rename a hospital chat session"""
    mongo = get_mongo_client()
    if not mongo:
        raise HTTPException(status_code=503, detail="Chat storage not available")

    try:
        chats_collection = mongo.hospital_chats.chat_sessions

        chat_id = rename_data.get("chat_id")
        new_name = rename_data.get("name")

        if not chat_id or not new_name:
            raise HTTPException(status_code=400, detail="chat_id and name are required")

        session = await chats_collection.find_one(
            {"_id": chat_id, "user_id": str(current_user.id)}
        )
        if not session:
            raise HTTPException(status_code=404, detail="Chat session not found")

        await chats_collection.update_one(
            {"_id": chat_id},
            {"$set": {"name": new_name, "updated_at": datetime.utcnow()}},
        )

        logger.info(
            f"Renamed hospital chat session {chat_id} to '{new_name}' for user {current_user.id}"
        )
        return {"message": "Chat session renamed successfully", "name": new_name}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error renaming chat session: {e}")
        raise HTTPException(status_code=500, detail="Failed to rename chat session")


@router.get("/access")
async def check_chat_access(current_user=Depends(require_hospital_chat_access)):
    """Endpoint for frontend to check if user has chat access and admin status"""
    from config import HOSPITAL_ADMIN_EMAIL
    user_id = str(current_user.id)
    is_admin = user_id == HOSPITAL_ADMIN_EMAIL
    logger.info(f"[ACCESS CHECK] user_id={user_id} → has_access=True, is_admin={is_admin}")
    return {"has_access": True, "is_admin": is_admin, "admin_email": HOSPITAL_ADMIN_EMAIL}
