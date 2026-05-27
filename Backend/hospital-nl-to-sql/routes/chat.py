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
from core.input_guardrails import input_guardrails
from core.column_sanitizer import sanitize_columns

# Try to import SQLRefiner if available
try:
    from core.sql_refiner import SQLRefiner
    sql_refiner = SQLRefiner()
except ImportError:
    sql_refiner = None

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
        logger.error(f"Error creating chat session: {e}", exc_info=True)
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

    # Initialise these here so they are always defined when we reach the
    # "store assistant response" block, even if an early branch exits.
    sql_query = None
    query_result = None
    assistant_response = (
        "I could not safely complete this query. Please rephrase it more simply "
        "or try a narrower hospital, year, disease, or demographic filter."
    )

    try:
        # ── Store user message ────────────────────────────────────
        messages_collection = mongo.hospital_chats.chat_messages
        message_data = {
            "session_id": session_id,
            "user_id": user_id,
            "role": "user",
            "content": query,
            "timestamp": datetime.now(timezone.utc),
        }
        await messages_collection.insert_one(message_data)

        # ── Auto-rename chat if it still has the default name ─────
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
                        {"$set": {"name": new_name, "updated_at": datetime.now(timezone.utc)}},
                    )
                    logger.info(
                        f"Auto-renamed chat {session_id} from '{current_name}' to '{new_name}'"
                    )
            else:
                logger.warning(f"Could not find session {session_id} for auto-rename")
        except Exception as e:
            logger.error(f"Failed to auto-rename chat: {e}", exc_info=True)

        # ── NL2SQL pipeline ───────────────────────────────────────
        try:
            # 0. Input Guardrails
            guardrail_result = apply_input_guardrails(query)
            if not guardrail_result["safe"]:
                assistant_response = guardrail_result["response"]
                sql_query = None
                query_result = None
            else:
                query = guardrail_result["query"]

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
                    selected_names = pruned_schema.get(
                        "selected_names",
                        pruned_schema.get("valid_column_names", []),
                    )
                    selected_columns = pruned_schema.get("selected_columns", [])
                    selected_profiles = {
                        name: schema_pruner.column_profiles.get(name, {})
                        for name in selected_names
                    }

                    # 4. SQL Generation
                    gen_result = await sql_generator.generate(
                        original_query=enriched_query,
                        resolved_question=plan.get("resolved_question", enriched_query),
                        schema_ddl=pruned_schema["schema_ddl"],
                        table_name="admissions_v2",
                        enum_values=schema_pruner.get_enum_values(selected_names),
                        reasoning=plan.get("reasoning", ""),
                        target_columns=plan.get("target_columns"),
                        filter_conditions=plan.get("filter_conditions"),
                        aggregation=plan.get("aggregation"),
                        group_by=plan.get("group_by"),
                        order_by=plan.get("order_by"),
                        limit=plan.get("limit"),
                        business_hints=plan.get("business_hints"),
                        valid_column_names=selected_names,
                        intent_types=plan.get("intent_types"),
                        column_metadata=selected_columns,
                        column_profiles=selected_profiles,
                    )

                    sql_query = gen_result["sql"]
                    logger.info("Agent 3 SQL before sanitizer:\n%s", sql_query)

                    sql_query, sanitizer_corrections = sanitize_columns(
                        sql_query,
                        {c["name"] for c in schema_pruner.columns},
                        "admissions_v2",
                    )
                    if sanitizer_corrections:
                        logger.info(
                            "Column sanitizer applied %s fix(es)", len(sanitizer_corrections)
                        )
                    logger.info("SQL after sanitizer:\n%s", sql_query)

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
                        pruned_columns=set(selected_names),
                    )

                    if not validation.passed:
                        logger.error("SQL validation failed: %s", validation.error)
                        logger.error("SQL that failed validation:\n%s", sql_query)

                        failed_sql_for_refiner = (
                            gen_result.get("raw_output", sql_query)
                            if sql_query == "SQL_GENERATION_FAILED"
                            else sql_query
                        )
                        final_sql = await refine_failed_sql(
                            failed_sql=failed_sql_for_refiner,
                            validation=validation,
                            question=enriched_query,
                            schema_ddl=pruned_schema["schema_ddl"],
                            selected_names=selected_names,
                            all_cols=all_cols,
                            col_types=col_types,
                        )
                        if not final_sql:
                            assistant_response = (
                                "I could not generate a valid SQL query for this question. "
                                "Please rephrase it with a little more detail."
                            )
                            sql_query = None
                            query_result = {
                                "success": False,
                                "rows": [],
                                "columns": [],
                                "row_count": 0,
                                "error": validation.error,
                            }
                            continue_pipeline = False
                        else:
                            continue_pipeline = True
                    else:
                        final_sql = validation.fixed_sql
                        continue_pipeline = True

                    # 6. Live-schema gate before execution
                    if continue_pipeline:
                        sql_query = final_sql
                        live_validation_error = validate_against_live_schema(final_sql)
                        if live_validation_error:
                            logger.error(live_validation_error)
                            assistant_response = (
                                "I could not safely run this analytics query because the live "
                                "hospital data layout is not ready for this calculation. "
                                "Please ask again after the latest hospital data reload is complete."
                            )
                            query_result = {
                                "success": False,
                                "rows": [],
                                "columns": [],
                                "row_count": 0,
                                "error": live_validation_error,
                            }
                            continue_pipeline = False

                    # 7. SQL Execution
                    if continue_pipeline:
                        logger.info("Executing validated SQL:\n%s", final_sql)
                        query_result = db_executor.execute(final_sql)
                        if not query_result.get("success"):
                            logger.error(
                                "SQL execution failed: %s\nSQL:\n%s",
                                query_result.get("error"),
                                final_sql,
                            )

                        query_result, sensitive_removed = mask_sensitive_result(query_result)
                        if sensitive_removed:
                            logger.warning(
                                "Sensitive identifier fields were removed from query results before synthesis"
                            )

                        # 8. Answer Synthesis
                        if sensitive_removed and not query_result.get("columns"):
                            assistant_response = (
                                "I can't display patient names, personnel names, or personal identifiers. "
                                "Please ask for aggregated counts, rates, trends, or grouped summaries instead."
                            )
                        else:
                            assistant_response = await answer_synthesizer.synthesize(
                                enriched_query, final_sql, query_result
                            )

                        # Record turn for conversation context
                        conversation_handler.record_turn(
                            session_id, query, final_sql, assistant_response
                        )

        except Exception as e:
            logger.error(f"Error processing hospital query: {e}", exc_info=True)
            assistant_response = (
                "I could not safely complete this query. Please rephrase it more simply "
                "or try a narrower hospital, year, disease, or demographic filter."
            )
            sql_query = None
            query_result = None

        # ── Store assistant response ──────────────────────────────
        assistant_message_data = {
            "session_id": session_id,
            "user_id": user_id,
            "role": "assistant",
            "content": assistant_response,
            "timestamp": datetime.now(timezone.utc),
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
        logger.error(f"Chat message error: {e}", exc_info=True)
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
        logger.error(f"Error getting chat history: {e}", exc_info=True)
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
        logger.error(f"Error deleting chat session: {e}", exc_info=True)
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
            {"$set": {"name": new_name, "updated_at": datetime.now(timezone.utc)}},
        )

        logger.info(
            f"Renamed hospital chat session {chat_id} to '{new_name}' for user {current_user.id}"
        )
        return {"message": "Chat session renamed successfully", "name": new_name}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error renaming chat session: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to rename chat session")


@router.get("/access")
async def check_chat_access(current_user=Depends(require_hospital_chat_access)):
    """Endpoint for frontend to check if user has chat access and admin status"""
    from config import HOSPITAL_ADMIN_EMAIL
    from database import get_hospital_pool

    user_id = str(current_user.id)
    is_admin = user_id == HOSPITAL_ADMIN_EMAIL

    if is_admin:
        logger.info(f"[ACCESS CHECK] user_id={user_id} → has_access=True, is_admin=True")
        return {"has_access": True, "is_admin": True, "admin_email": HOSPITAL_ADMIN_EMAIL}

    try:
        async with get_hospital_pool().acquire() as conn:
            row = await conn.fetchrow(
                "SELECT has_access FROM hospital_chat_permissions WHERE user_id = $1",
                user_id,
            )
            has_access = bool(row and row["has_access"])
            logger.info(
                f"[ACCESS CHECK] user_id={user_id} → has_access={has_access}, is_admin=False (row={row})"
            )
            return {
                "has_access": has_access,
                "is_admin": False,
                "admin_email": HOSPITAL_ADMIN_EMAIL,
            }
    except Exception as e:
        logger.error(f"[ACCESS CHECK] Error for user_id={user_id}: {e}", exc_info=True)
        return {"has_access": False, "is_admin": False, "admin_email": HOSPITAL_ADMIN_EMAIL}


# ── Helper functions ───────────────────────────────────────────

def apply_input_guardrails(query: str) -> dict:
    """Agent 0 wrapper: validate and sanitize input before it enters the pipeline."""
    try:
        guard = input_guardrails.validate(query)
        if guard.get("safe", False):
            return {
                "safe": True,
                "query": guard.get("sanitized_query", query),
                "response": None,
            }

        logger.warning(
            "[Agent 0: Input Guardrails] blocked: %s", guard.get("blocked_reason", "Unknown")
        )
        return {
            "safe": False,
            "query": guard.get("sanitized_query", query),
            "response": guard.get("blocked_reason", "Query blocked by security guardrails"),
        }
    except Exception as e:
        logger.error(f"Input guardrails error: {e}", exc_info=True)
        # Fail open so a guardrails bug never silently breaks the whole pipeline
        return {"safe": True, "query": query, "response": None}


async def refine_failed_sql(
    failed_sql: str,
    validation,
    question: str,
    schema_ddl: str,
    selected_names: list,
    all_cols: set,
    col_types: dict,
) -> str | None:
    """Run Agent 4 repair and return valid SQL, or None if unavailable / repair fails."""
    if sql_refiner is None:
        logger.warning("sql_refiner is not available; skipping SQL refinement")
        return None

    try:
        def validate_refined(sql: str):
            return validate_sql(
                sql=sql,
                valid_columns=all_cols,
                valid_tables={"admissions_v2"},
                column_types=col_types,
                column_profiles=schema_pruner.column_profiles,
                pruned_columns=set(selected_names),
            )

        refine_result = await sql_refiner.refine(
            failed_sql=failed_sql,
            error=validation.error,
            pass_number=getattr(validation, "pass_number", 1),
            question=question,
            schema_ddl=schema_ddl,
            table_name="admissions_v2",
            column_names=selected_names,
            validate_fn=validate_refined,
        )

        if refine_result.get("fixed"):
            logger.info(
                "Agent 4 refiner fixed SQL in %s attempt(s)",
                refine_result.get("attempts", 1),
            )
            return refine_result["sql"]

        logger.error("Agent 4 refiner failed: %s", refine_result.get("errors"))
        return None

    except Exception as e:
        logger.error(f"SQL refinement error: {e}", exc_info=True)
        return None


def mask_sensitive_result(query_result: dict) -> tuple[dict, bool]:
    """Strip patient/personnel identifiers before answer synthesis or chat storage."""
    if not query_result or not query_result.get("success"):
        return query_result or {}, False

    sensitive_columns = {"name", "persnl_name", "persnl_no", "and_no", "patient_key"}
    columns = query_result.get("columns") or []
    sensitive_in_result = {c for c in columns if str(c).lower() in sensitive_columns}

    if not sensitive_in_result:
        return query_result, False

    safe_columns = [c for c in columns if c not in sensitive_in_result]
    safe_rows = [
        {k: v for k, v in row.items() if k not in sensitive_in_result}
        for row in (query_result.get("rows") or [])
    ]

    masked = dict(query_result)
    masked["columns"] = safe_columns
    masked["rows"] = safe_rows
    masked["row_count"] = len(safe_rows)
    masked["sensitive_fields_removed"] = sorted(sensitive_in_result)
    return masked, True


def validate_against_live_schema(sql: str) -> str | None:
    """Block execution when Postgres is stale relative to the schema contract."""
    try:
        live_columns = getattr(schema_pruner, "live_column_names", None)
        if not live_columns:
            return None

        validation = validate_sql(
            sql=sql,
            valid_columns={col.lower() for col in live_columns},
            valid_tables={"admissions_v2"},
            column_types=None,
            column_profiles=None,
            pruned_columns=None,
        )
        if validation.passed:
            return None

        mismatch = getattr(schema_pruner, "schema_mismatch", {}) or {}
        return (
            "SQL blocked before execution because live Postgres admissions_v2 does not "
            f"match the final schema contract. Validation error: {validation.error}. "
            f"Missing in Postgres: {mismatch.get('missing_in_postgres', [])}; "
            f"extra in Postgres: {mismatch.get('extra_in_postgres', [])}. "
            f"SQL:\n{sql}"
        )
    except Exception as e:
        logger.error(f"Live schema validation error: {e}", exc_info=True)
        return None