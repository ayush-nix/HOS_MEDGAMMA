"""Celery background tasks for file cleanup and chat maintenance."""
from .celery_worker import celery_app
import os
import shutil
import logging
from core.kafka_producer_sync import sync_kafka_producer
from core.kafka_producer import NOTIFICATION_TOPIC
from db.connection import get_database, connect_to_mongo
from db.session import SyncSessionLocal
from db.models import SOPFeedback
from db.notification_models import Notification
from api.v1.auth.models import Feedback
from sqlalchemy import select, and_, delete, func
from datetime import datetime, timedelta, timezone
import pytz

logger = logging.getLogger(__name__)


ist_tz = pytz.timezone('Asia/Kolkata')
DOC_QUERY_FILES = "/doc_query_files"
DOC_QUERY_VECTOR_DB = "/doc_query_db"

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


@celery_app.task(name="tasks.clear_doc_query_session_data")
def clear_doc_query_session_data_task(user_id: str, chat_id: str):
    """Delete doc-query files and vector DB for a chat session in background."""
    try:
        files_path = os.path.join(DOC_QUERY_FILES, user_id, chat_id)
        vector_db_path = os.path.join(DOC_QUERY_VECTOR_DB, user_id, chat_id)

        if os.path.exists(files_path):
            shutil.rmtree(files_path)
            logger.info(f"Deleted doc_query files: {files_path}")
        else:
            logger.info(f"doc_query files path not found (skipped): {files_path}")

        if os.path.exists(vector_db_path):
            shutil.rmtree(vector_db_path)
            logger.info(f"Deleted doc_query vector DB: {vector_db_path}")
        else:
            logger.info(f"doc_query vector DB path not found (skipped): {vector_db_path}")

        logger.info(f"Cleanup completed for doc-query session user_id={user_id}, chat_id={chat_id}")
    except Exception as e:
        logger.error(f"Failed doc-query cleanup for user_id={user_id}, chat_id={chat_id}: {str(e)}")

@celery_app.task(name="tasks.delete_old_chats")
def delete_old_chats():
    """Delete SOP chats older than 7 days."""
    import asyncio

    async def _delete():
        try:
            await connect_to_mongo()
            db = await get_database()

            cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=7)

            sop_result = await db.sop_chats.delete_many({"created_at": {"$lt": cutoff}})

            logger.info(f"Deleted {sop_result.deleted_count} SOP chats older than {cutoff}")
        except Exception as e:
            logger.error(f"Failed to delete old chats: {str(e)}")

    try:
        asyncio.run(_delete())
    except Exception as e:
        logger.error(f"asyncio.run failed: {str(e)}")


@celery_app.task(name="tasks.delete_old_slm_chats")
def delete_old_slm_chats():
    """Delete SLM chats (slm_chats collection) older than 30 days.

    Uses `updated_at` rather than `created_at` so that chats which have been
    actively used within the 30-day window are preserved regardless of when
    they were first created.  Documents in `slm_chats` store timezone-aware
    UTC datetimes (see Backend/slm/service/chat_repo.py).
    """
    import asyncio

    async def _delete():
        try:
            await connect_to_mongo()
            db = await get_database()

            cutoff = datetime.now(timezone.utc) - timedelta(days=30)

            result = await db.slm_chats.delete_many({"updated_at": {"$lt": cutoff}})

            logger.info(
                f"Deleted {result.deleted_count} SLM chats inactive since {cutoff.isoformat()}"
            )
        except Exception as e:
            logger.error(f"Failed to delete old SLM chats: {str(e)}")

    try:
        asyncio.run(_delete())
    except Exception as e:
        logger.error(f"asyncio.run failed for delete_old_slm_chats: {str(e)}")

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


EKAM_ANALYTICS_URL = os.getenv("EKAM_ANALYTICS_URL", "http://ekam-analytics:5000")


@celery_app.task(name="tasks.generate_aiaas_report", bind=True, max_retries=2)
def generate_aiaas_report(self, report_id: int, uploaded_file_path: str, original_filename: str | None = None):
    """
    Background task: upload the data file to Ekam Analytics for full analysis,
    then download the generated PDF report.
    """
    import requests

    try:
        logger.info(f"Starting AIaaS report generation for report_id={report_id}")

        reports_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "aiaas_reports")
        os.makedirs(reports_dir, exist_ok=True)
        report_output_path = os.path.join(reports_dir, f"report_{report_id}.pdf")

        filename = original_filename or os.path.basename(uploaded_file_path)

        # Fetch user_id from report record to pass to analytics for logging
        report_user_id = "anonymous"
        try:
            with SyncSessionLocal() as session:
                from db.aiaas_models import AIaaSReport
                uid_stmt = select(AIaaSReport.user_id).where(AIaaSReport.id == report_id)
                report_user_id = session.execute(uid_stmt).scalar() or "anonymous"
        except Exception:
            pass

        # Step 1: Upload file to Ekam Analytics for analysis
        with open(uploaded_file_path, "rb") as f:
            analyze_resp = requests.post(
                f"{EKAM_ANALYTICS_URL}/api/v1/analyze",
                files={"file": (filename, f)},
                headers={"X-User-Id": str(report_user_id)},
                timeout=300,
            )
        analyze_resp.raise_for_status()
        analyze_data = analyze_resp.json()

        dataset_id = analyze_data.get("dataset_id")
        if not dataset_id:
            raise RuntimeError("Ekam Analytics did not return a dataset_id")

        logger.info(f"Ekam Analytics analysis complete: dataset_id={dataset_id}, report_id={report_id}")

        # Step 2: Download the PDF report
        report_resp = requests.get(
            f"{EKAM_ANALYTICS_URL}/api/v1/report/{dataset_id}",
            timeout=120,
        )
        report_resp.raise_for_status()

        with open(report_output_path, "wb") as f:
            f.write(report_resp.content)

        # Update report status in PostgreSQL
        with SyncSessionLocal() as session:
            from db.aiaas_models import AIaaSReport
            from sqlalchemy import update
            stmt = update(AIaaSReport).where(AIaaSReport.id == report_id).values(
                status="completed",
                report_path=report_output_path,
                dataset_id=dataset_id,
                completed_at=datetime.now(ist_tz),
            )
            session.execute(stmt)
            session.commit()

            # Get user_id for notification
            from db.aiaas_models import AIaaSReport as AIR
            user_id_stmt = select(AIR.user_id).where(AIR.id == report_id)
            recipient_user_id = session.execute(user_id_stmt).scalar()

            # Notify user that report is ready
            if recipient_user_id:
                try:
                    sync_kafka_producer.send(NOTIFICATION_TOPIC, {
                        "event_type": "aiaas_report_ready",
                        "recipient_user_id": recipient_user_id,
                        "title": "Analysis Report Ready",
                        "message": f"Your report for \"{filename}\" is ready to download.",
                        "meta": {"report_id": report_id},
                    })
                except Exception as e:
                    logger.warning(f"Failed to send report-ready notification: {e}")

        logger.info(f"AIaaS report generation completed for report_id={report_id}")

    except Exception as e:
        logger.error(f"AIaaS report generation failed for report_id={report_id}: {str(e)}")

        # Update status to failed
        try:
            with SyncSessionLocal() as session:
                from db.aiaas_models import AIaaSReport
                from sqlalchemy import update
                stmt = update(AIaaSReport).where(AIaaSReport.id == report_id).values(
                    status="failed",
                    error_message=str(e),
                )
                session.execute(stmt)
                session.commit()
        except Exception as db_err:
            logger.error(f"Could not update report status to failed: {db_err}")

        raise self.retry(exc=e, countdown=30)


@celery_app.task(name="tasks.delete_old_aiaas_files")
def delete_old_aiaas_files():
    """Delete AIaaS uploaded files and generated reports older than 10 days.
    Updates report status to 'expired' and removes corresponding files from disk."""
    try:
        cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=10)
        uploads_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "aiaas_uploads")
        reports_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "aiaas_reports")

        deleted_files = 0
        expired_reports = 0

        with SyncSessionLocal() as session:
            from db.aiaas_models import AIaaSReport
            from sqlalchemy import update as sql_update

            # Find old reports
            stmt = select(AIaaSReport).where(
                and_(
                    AIaaSReport.created_at < cutoff,
                    AIaaSReport.status.in_(["completed", "processing", "failed"]),
                )
            )
            result = session.execute(stmt)
            old_reports = result.scalars().all()

            for report in old_reports:
                # Delete the generated report file
                if report.report_path and os.path.exists(report.report_path):
                    try:
                        os.remove(report.report_path)
                        deleted_files += 1
                        logger.info(f"Deleted AIaaS report file: {report.report_path}")
                    except Exception as e:
                        logger.error(f"Error deleting report file {report.report_path}: {e}")

                # Update status to expired
                report.status = "expired"
                expired_reports += 1

            session.commit()

        # Clean up old uploaded files (walk the uploads directory)
        if os.path.exists(uploads_dir):
            for user_dir in os.listdir(uploads_dir):
                user_path = os.path.join(uploads_dir, user_dir)
                if not os.path.isdir(user_path):
                    continue
                for fname in os.listdir(user_path):
                    fpath = os.path.join(user_path, fname)
                    if not os.path.isfile(fpath):
                        continue
                    try:
                        mtime = datetime.fromtimestamp(os.path.getmtime(fpath))
                        if mtime < cutoff:
                            os.remove(fpath)
                            deleted_files += 1
                            logger.info(f"Deleted old AIaaS upload: {fpath}")
                    except Exception as e:
                        logger.error(f"Error deleting upload {fpath}: {e}")

        logger.info(f"AIaaS cleanup: {deleted_files} files deleted, {expired_reports} reports expired (cutoff: {cutoff})")
    except Exception as e:
        logger.error(f"Failed AIaaS file cleanup: {str(e)}")


@celery_app.task(name="tasks.cleanup_inactive_sessions")
def cleanup_inactive_sessions():
    """Close user sessions where last_activity_at is older than 2 hours."""
    import asyncio
    from api.v1.auth.models import User, UserSessionHistory
    from sqlalchemy import update, and_
    
    # 30 minutes inactivity threshold
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=30)
    
    try:
        with SyncSessionLocal() as session:
            # 1. Identify users who have timed out
            timed_out_users_q = select(User.id, User.last_activity_at).where(and_(
                User.current_session_id != None,
                User.last_activity_at < cutoff
            ))
            timed_out_users = session.execute(timed_out_users_q).fetchall()
            
            users_affected = 0
            sessions_closed = 0
            
            for uid, last_act in timed_out_users:
                # Use last_activity_at as logout_time, or the cutoff as a safe fallback
                logout_timestamp = last_act if last_act else cutoff
                
                # Update history table
                stmt_hist = (
                    update(UserSessionHistory)
                    .where(and_(
                        UserSessionHistory.user_id == uid,
                        UserSessionHistory.logout_time == None
                    ))
                    .values(logout_time=logout_timestamp)
                )
                result_hist = session.execute(stmt_hist)
                sessions_closed += result_hist.rowcount
                
                # Update user table
                stmt_user = (
                    update(User)
                    .where(User.id == uid)
                    .values(
                        current_session_id=None,
                        is_active=False,
                        last_logout_at=logout_timestamp
                    )
                )
                session.execute(stmt_user)
                users_affected += 1
            
            session.commit()
            
            if users_affected > 0:
                logger.info(f"Cleanup: Invalidated {users_affected} users and closed {sessions_closed} sessions based on their last activity.")
            else:
                logger.info("Cleanup: No inactive sessions to close.")
                
    except Exception as e:
        logger.error(f"Failed to cleanup inactive sessions: {str(e)}")


@celery_app.task(name="tasks.delete_old_notifications")
def delete_old_notifications():
    """Delete notifications older than 30 days to prevent database bloat."""
    try:
        cutoff = datetime.now(ist_tz).replace(tzinfo=None) - timedelta(days=30)
        
        with SyncSessionLocal() as session:
            # Count notifications to be deleted
            count_stmt = select(func.count(Notification.id)).where(
                Notification.created_at < cutoff
            )
            count_to_delete = session.execute(count_stmt).scalar() or 0
            
            if count_to_delete > 0:
                # Delete old notifications
                delete_stmt = delete(Notification).where(
                    Notification.created_at < cutoff
                )
                session.execute(delete_stmt)
                session.commit()
                
                logger.info(f"Deleted {count_to_delete} notifications older than {cutoff}")
            else:
                logger.info(f"No notifications to delete (cutoff: {cutoff})")
                
    except Exception as e:
        logger.error(f"Failed to delete old notifications: {str(e)}")