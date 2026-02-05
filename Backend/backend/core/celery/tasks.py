"""Celery background tasks for file cleanup and chat maintenance."""
from .celery_worker import celery_app
import os
import shutil
import logging
from db.connection import get_database, connect_to_mongo
from db.session import SyncSessionLocal
from db.models import SOPFeedback
from api.v1.auth.models import Feedback
from sqlalchemy import select, and_
from datetime import datetime, timedelta
import pytz
import os
import shutil

logger = logging.getLogger(__name__)


ist_tz = pytz.timezone('Asia/Kolkata')

# Path to doc_query service directories (mounted in docker-compose.yml)
DOC_QUERY_FILES = "/doc_query_files"  # Mounted from ./Backend/doc_query/documents
DOC_QUERY_VECTOR_DB = "/doc_query_db"  # Mounted from ./Backend/doc_query/db

@celery_app.task(name="tasks.delete_file")
def delete_file_task(file_path: str):
    """Delete a file from the filesystem."""
    try:
        if os.path.exists(file_path):
            os.remove(file_path)
            logger.info(f"Deleted file: {file_path}")
        else:
            logger.warning(f"File not found (skipped): {file_path}")
    except Exception as e:
        logger.error(f"Error deleting file {file_path}: {str(e)}")

@celery_app.task(name="tasks.delete_old_chats")
def delete_old_chats():
    """Delete chats older than 7 days along with doc_query files and vector DBs."""
    import asyncio

    async def _delete():
        try:
            await connect_to_mongo()
            db = await get_database()

            cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=7)
            
            # Find old doc_chats to get user_id and chat_id for file cleanup
            old_doc_chats = await db.doc_chats.find({"created_at": {"$lt": cutoff}}).to_list(None)
            
            # Delete doc_query files and vector DBs for old chats
            for chat in old_doc_chats:
                user_id = chat.get("user_id")
                chat_id = chat.get("chat_id")
                
                if user_id and chat_id:
                    # Delete uploaded files
                    files_path = os.path.join(DOC_QUERY_FILES, user_id, chat_id)
                    if os.path.exists(files_path):
                        try:
                            shutil.rmtree(files_path)
                            logger.info(f"Deleted doc_query files: {files_path}")
                        except Exception as e:
                            logger.error(f"Error deleting files {files_path}: {str(e)}")
                    
                    # Delete vector DB
                    vector_db_path = os.path.join(DOC_QUERY_VECTOR_DB, user_id, chat_id)
                    if os.path.exists(vector_db_path):
                        try:
                            shutil.rmtree(vector_db_path)
                            logger.info(f"Deleted vector DB: {vector_db_path}")
                        except Exception as e:
                            logger.error(f"Error deleting vector DB {vector_db_path}: {str(e)}")
            
            # Delete MongoDB records
            sop_result = await db.sop_chats.delete_many({"created_at": {"$lt": cutoff}})
            doc_result = await db.doc_chats.delete_many({"created_at": {"$lt": cutoff}})
            
            logger.info(f"Deleted {sop_result.deleted_count} SOP chats and {doc_result.deleted_count} doc chats older than {cutoff}")
        except Exception as e:
            logger.error(f"Failed to delete old chats: {str(e)}")

    try:
        asyncio.run(_delete())
    except Exception as e:
        logger.error(f"asyncio.run failed: {str(e)}")

@celery_app.task(name="tasks.delete_neutral_feedback")
def delete_neutral_feedback():
    """Delete neutral feedback (feedback=0) older than 2 hours from sop_feedback.
    Related sop_query_expansion entries are automatically deleted via CASCADE."""
    try:
        cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=7)
        
        with SyncSessionLocal() as session:
            stmt = select(SOPFeedback).where(
                and_(
                    SOPFeedback.created_at < cutoff,
                    SOPFeedback.feedback == 0
                )
            )
            result = session.execute(stmt)
            feedbacks_to_delete = result.scalars().all()
            
            deleted_count = len(feedbacks_to_delete)
            
            for feedback in feedbacks_to_delete:
                session.delete(feedback)
            
            session.commit()
            
            logger.info(f"Deleted {deleted_count} neutral feedback entries older than {cutoff}")
    except Exception as e:
        logger.error(f"Failed to delete neutral feedback: {str(e)}")

@celery_app.task(name="tasks.delete_resolved_feedback_attachments")
def delete_resolved_feedback_attachments():
    """Delete attachment files for feedback that was resolved more than 7 days ago.
    Uses the timestamp of the last conversation message (or created_at) to determine resolution time."""
    try:
        FEEDBACK_ATTACHMENTS_DIR = "feedback_attachments"
        cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=7)
        
        with SyncSessionLocal() as session:
            # Find all resolved feedback
            stmt = select(Feedback).where(Feedback.status == "Resolved")
            result = session.execute(stmt)
            resolved_feedbacks = result.scalars().all()
            
            deleted_count = 0
            for feedback in resolved_feedbacks:
                # Find the timestamp when it was resolved
                # Use the last conversation message timestamp as proxy for resolution time
                resolved_timestamp = None
                
                if feedback.conversation and len(feedback.conversation) > 0:
                    # Get the last message timestamp (most recent activity)
                    last_msg = feedback.conversation[-1]
                    timestamp_str = last_msg.get("timestamp", "")
                    if timestamp_str:
                        try:
                            # Parse format: "2026-01-21 21:57:41"
                            resolved_timestamp = datetime.strptime(timestamp_str, "%Y-%m-%d %H:%M:%S")
                            resolved_timestamp = ist_tz.localize(resolved_timestamp).replace(tzinfo=None)
                        except Exception:
                            pass
                
                # If no conversation timestamp found, use created_at as fallback
                if not resolved_timestamp and feedback.created_at:
                    resolved_timestamp = feedback.created_at.replace(tzinfo=None)
                
                # Delete attachments if resolved more than 7 days ago
                if resolved_timestamp and resolved_timestamp < cutoff:
                    feedback_dir = os.path.join(FEEDBACK_ATTACHMENTS_DIR, str(feedback.id))
                    if os.path.exists(feedback_dir):
                        try:
                            shutil.rmtree(feedback_dir)
                            deleted_count += 1
                            logger.info(f"Deleted attachments for resolved feedback {feedback.id} (last activity: {resolved_timestamp})")
                        except Exception as e:
                            logger.error(f"Error deleting attachments for feedback {feedback.id}: {str(e)}")
            
            if deleted_count > 0:
                logger.info(f"Deleted attachments for {deleted_count} resolved feedback entries older than {cutoff}")
            else:
                logger.info(f"No resolved feedback attachments to delete (cutoff: {cutoff})")
    except Exception as e:
        logger.error(f"Failed to delete resolved feedback attachments: {str(e)}")