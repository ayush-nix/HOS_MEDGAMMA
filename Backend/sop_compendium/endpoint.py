import os
import shutil
import mimetypes
import urllib.parse
import zipfile
import io
import logging
import json
import time
from http import HTTPStatus
from fastapi import UploadFile, Form, File, APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from typing import Optional, List
import subprocess
from fastapi.responses import FileResponse, StreamingResponse
from ds import MultiCollectionQueryManager
from langchain_core.messages import HumanMessage
from models import QueryRequest

logger = logging.getLogger(__name__)


class AccessLogRoute(APIRoute):
    """Emit access-log style lines for each request hitting this router."""

    def get_route_handler(self):
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            user_id = "-"
            # Best-effort user resolution for service-to-service calls.
            if request.headers.get("x-user-id"):
                user_id = request.headers.get("x-user-id", "-")
            elif "user_id" in request.query_params:
                user_id = request.query_params.get("user_id", "-")
            else:
                content_type = request.headers.get("content-type", "")
                if "application/json" in content_type:
                    try:
                        payload = json.loads((await request.body()) or b"{}")
                        if isinstance(payload, dict) and payload.get("user_id"):
                            user_id = str(payload.get("user_id"))
                    except Exception:
                        user_id = "-"

            start = time.perf_counter()
            status_code = 500
            try:
                response: Response = await original_route_handler(request)
                status_code = response.status_code
                return response
            except HTTPException as exc:
                status_code = exc.status_code
                raise
            finally:
                elapsed_ms = (time.perf_counter() - start) * 1000
                http_version = request.scope.get("http_version", "1.1")
                reason = HTTPStatus(status_code).phrase if status_code in HTTPStatus._value2member_map_ else ""
                logger.info(
                    'user_id=%s - "%s %s HTTP/%s" %s %s | %.2fms',
                    user_id,
                    request.method,
                    request.url.path,
                    http_version,
                    status_code,
                    reason,
                    elapsed_ms,
                )

        return custom_route_handler


router = APIRouter(route_class=AccessLogRoute)

SESSION_DS = {}
try:
    SESSION_DS["admin"] = MultiCollectionQueryManager("db")
except Exception:
    SESSION_DS["admin"] = MultiCollectionQueryManager("db")

def get_dq(user_id: str, session_id: str) -> MultiCollectionQueryManager:
    """Get or create MultiCollectionQueryManager for user session."""
    logger.debug("get_dq called for session", extra={"user_id": user_id, "session_id": session_id})
    key = (user_id,session_id)
    if key not in SESSION_DS:
        dq = MultiCollectionQueryManager("db")
        # Copy admin collections to user session
        admin_dq = SESSION_DS["admin"]
        for domain, collection in admin_dq.collections.items():
            dq.collections[domain] = collection
        SESSION_DS[key]=dq
        logger.info("Created query manager for session", extra={"user_id": user_id, "session_id": session_id, "collections_seeded": len(dq.collections)})
    else:
        logger.debug("Reusing query manager for session", extra={"user_id": user_id, "session_id": session_id})
    return SESSION_DS[key]


def get_files(domain: str):
    """Get files from specified domain directory."""
    logger.debug("Collecting files for domain", extra={"domain": domain})
    collection_files = {}

    folder_path = os.path.abspath(f"documents/{domain}")
    os.makedirs(folder_path, exist_ok=True)  

    files = [
        os.path.join(folder_path, f)
        for f in os.listdir(folder_path)
        if os.path.isfile(os.path.join(folder_path, f)) and not f.startswith(".")
    ]
    collection_files[domain] = files
    logger.info("Collected domain files", extra={"domain": domain, "file_count": len(files)})
    return collection_files

@router.post("/rename-domain")
async def rename_domain(
    old_domain: str = Form(...),
    new_domain: str = Form(...),
):
    """Rename a domain across SOP storage (documents/unpublished/db) and reload in-memory collections."""
    logger.info("Rename domain requested", extra={"old_domain": old_domain, "new_domain": new_domain})
    old_domain = (old_domain or "").strip()
    new_domain = (new_domain or "").strip()
    if not old_domain or not new_domain:
        raise HTTPException(status_code=400, detail="old_domain and new_domain are required")
    if old_domain == new_domain:
        logger.info("Rename domain noop; old and new names are identical", extra={"domain": old_domain})
        return {"status": "noop", "old_domain": old_domain, "new_domain": new_domain}
    # Move on-disk directories if present
    moved = []
    for base in ("documents", "unpublished", "db"):
        src = os.path.abspath(os.path.join(base, old_domain))
        dst = os.path.abspath(os.path.join(base, new_domain))
        if os.path.exists(src):
            if os.path.exists(dst):
                raise HTTPException(
                    status_code=400,
                    detail=f"Cannot rename: destination already exists for {base}/{new_domain}",
                )
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            moved.append(base)
            logger.info("Moved domain storage directory", extra={"storage": base, "old_domain": old_domain, "new_domain": new_domain})
    # Refresh in-memory collections for all sessions
    try:
        from ds import DocumentQuerySystem
    except Exception:
        DocumentQuerySystem = None  # type: ignore
    for key, dq in SESSION_DS.items():
        collections = getattr(dq, "collections", None)
        if not isinstance(collections, dict):
            continue
        if old_domain in collections:
            # Drop old key
            collections.pop(old_domain, None)
            # Reload under new key if db exists, otherwise leave absent until created
            if DocumentQuerySystem is not None and os.path.exists(f"db/{new_domain}"):
                try:
                    collections[new_domain] = DocumentQuerySystem(persist_dir=f"db/{new_domain}")
                except Exception:
                    # Best-effort fallback: keep mapping empty; it can be lazy-loaded elsewhere
                    pass
    logger.info("Rename domain completed", extra={"old_domain": old_domain, "new_domain": new_domain, "moved_count": len(moved)})
    return {"status": "renamed", "old_domain": old_domain, "new_domain": new_domain, "moved": moved}
    
@router.post("/upload")
async def upload_files(
    files: List[UploadFile] = File(...),
    domain: str = Form(...),
):
    """Upload files to specified domain and ingest into SOP system."""
    logger.info("Upload files requested", extra={"domain": domain, "files_count": len(files)})
    upload_path = f"documents/{domain}/"
    os.makedirs(upload_path, exist_ok=True)
    uploaded_filenames = []
    for file in files:
        file_path = os.path.join(upload_path, file.filename)
        with open(file_path, "wb") as f:
            f.write(await file.read())
        uploaded_filenames.append(file.filename)
    dq = SESSION_DS["admin"]
    if domain not in dq.collections:
        from ds import DocumentQuerySystem
        dq.collections[domain] = DocumentQuerySystem(persist_dir=f"db/{domain}")
    ingest_results = dq.ingest_all(get_files(domain))
    
    # Get summary and questions for the domain
    domain_summary_data = dq.get_domain_summary_and_questions(domain)
    logger.info("Upload and ingest completed", extra={"domain": domain, "uploaded_count": len(uploaded_filenames)})
    return {
        "status": "uploaded",
        "filenames": uploaded_filenames,
        "summary": domain_summary_data.get("summary", ""),
        "suggested_questions": domain_summary_data.get("suggested_questions", []),
        "ingest_results": ingest_results.get(domain, {})
    }

@router.post("/query/")
async def query_docs(data: QueryRequest):
    logger.info("Query request received", extra={"user_id": data.user_id, "session_id": data.session_id})
    dq = get_dq(data.user_id, data.session_id)
    target_domains = []
    if hasattr(data, "domains") and data.domains:
        target_domains = data.domains
    elif data.domain:
        if "," in data.domain:
            target_domains = [
                d.strip() for d in data.domain.split(",") if d.strip()
            ]
        else:
            target_domains = [data.domain]

    if not target_domains:
        raise HTTPException(
            status_code=400,
            detail="No domain(s) specified.",
        )
    logger.debug("Resolved query target domains", extra={"user_id": data.user_id, "session_id": data.session_id, "domains_count": len(target_domains)})

    from ds import DocumentQuerySystem
    for domain in target_domains:
        if domain not in dq.collections:
            if os.path.exists(f"db/{domain}"):
                dq.collections[domain] = DocumentQuerySystem(
                    persist_dir=f"db/{domain}"
                )

    if len(target_domains) > 1 or (
        hasattr(data, "domains") and data.domains
    ):
        custom_prompt = (
            data.custom_prompt if hasattr(data, "custom_prompt") else None
        )

        response = dq.ask_multiple(
            domains=target_domains,
            question=data.query,
            chat_history=[],
            custom_prompt=custom_prompt,
        )
        logger.info("Multi-domain query completed", extra={"user_id": data.user_id, "session_id": data.session_id, "domains_count": len(target_domains)})
        return {
            "query": data.query,
            "answer": response.get("answer", ""),
            "context": response.get("source_documents", []),
            "metadata": response.get("metadata", {}),
        }

    domain = target_domains[0]

    if domain not in dq.collections:
        raise HTTPException(
            status_code=404,
            detail=f"Domain '{domain}' not found",
        )

    agent = dq.get_agent(domain)
    custom_prompt = (
        data.custom_prompt if hasattr(data, "custom_prompt") else None
    )
    logger.debug("SOP query received custom prompt", extra={"domain": domain, "has_custom_prompt": bool(custom_prompt)})

    if data.query.strip() == "give me the synopsis":
        summary_data = dq.get_domain_summary_and_questions(domain)

        # Use injected summary (from MongoDB) if available, else use local RAG summary
        summary_text = data.summary or summary_data.get("summary", "") or ""
        questions_list = (
            summary_data.get("suggested_questions", []) or []
        )

        questions_block = (
            "\n".join(f"- {q}" for q in questions_list)
            if questions_list
            else ""
        )

        combined_answer = (
            f"**Summary of the selected MIL BOT is**:\n{summary_text}"
            + (
                f"\n\nPossible follow-up questions:\n{questions_block}"
                if questions_block
                else ""
            )
        )
        logger.info("Synopsis query completed", extra={"domain": domain, "user_id": data.user_id, "session_id": data.session_id})
        return {
            "query": data.query,
            "answer": combined_answer,
            "context": [],
            "metadata": {},
        }

    response = agent.invoke(
        {"input": data.query, "custom_prompt": custom_prompt},
        config={
            "configurable": {
                "session_id": data.session_id,
                "custom_prompt": custom_prompt,
            }
        },
    )

    final_docs = response.get("source_documents", [])
    answer = response.get("answer", "")
    metadata = response.get("metadata", {})
    logger.info("Single-domain query completed", extra={"domain": domain, "user_id": data.user_id, "session_id": data.session_id, "source_docs_count": len(final_docs)})
    return {
        "query": data.query,
        "answer": answer,
        "context": final_docs,
        "metadata": metadata,
    }


@router.post("/delete")
async def delete_file(domain: str = Form(...), filename: str = Form(...)):
    """Delete file from specified domain."""
    logger.info("Delete file requested", extra={"domain": domain, "file_name": filename})
    file_path = f"documents/{domain}/{filename}"
    if os.path.exists(file_path):
        os.remove(file_path)
        

        dq_admin = SESSION_DS["admin"]
        dq_admin.delete_file(domain, filename)
        

        for key, dq in SESSION_DS.items():
            if key != "admin":
                try:
                    dq.delete_file(domain, filename)
                except Exception as e:
                    logger.warning("Could not delete file from session", extra={"session": str(key), "domain": domain, "file_name": filename, "error": str(e)})
        
        logger.info("Delete file completed", extra={"domain": domain, "file_name": filename, "status": "deleted"})
        return {"status": "deleted", "filename": filename}
    else:
        logger.info("Delete file skipped; file not found", extra={"domain": domain, "file_name": filename})
        return {"status": "not_found", "filename": filename}
    
@router.post("/upload-unpublished")
async def upload_unpublished_files(
    files: List[UploadFile] = File(...),
    domain: str = Form(...),
    unpublished: str = Form(...)
):
    """Upload files to unpublished storage and track as pending additions."""
    logger.info("Upload unpublished files requested", extra={"domain": domain, "files_count": len(files)})
    try:
        from ds import read_domain_metadata, write_domain_metadata
        from datetime import datetime, timedelta, timezone
        
        # Helper for UTC time - frontend will convert to local timezone
        def get_ist_time():
            return datetime.now().isoformat()
        
        # Create unpublished directory for domain
        unpublished_dir = os.path.join("unpublished", domain)
        os.makedirs(unpublished_dir, exist_ok=True)
        
        saved_files = []
        for f in files:
            filename = os.path.basename(f.filename)
            file_path = os.path.join(unpublished_dir, filename)
            content = await f.read()
            with open(file_path, "wb") as out:
                out.write(content)
            saved_files.append(filename)
        
        # Track pending additions in metadata with timestamps
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        current_time = get_ist_time()
        
        # Get list of existing pending filenames
        existing_pending = [item["filename"] if isinstance(item, dict) else item 
                           for item in metadata["pending_added_files"]]
        
        for filename in saved_files:
            if filename not in existing_pending:
                metadata["pending_added_files"].append({
                    "filename": filename,
                    "added_at": current_time
                })
            # If file was marked for deletion, remove from pending_deleted
            metadata["pending_deleted_files"] = [
                item for item in metadata["pending_deleted_files"]
                if (item["filename"] if isinstance(item, dict) else item) != filename
            ]
        write_domain_metadata(db_dir, metadata)
        logger.info("Upload unpublished files completed", extra={"domain": domain, "saved_files_count": len(saved_files)})
        return {"message": "Files uploaded to unpublished storage", "filenames": saved_files}
    except Exception as e:
        logger.exception("Upload unpublished files failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.post("/delete-unpublished")
async def delete_unpublished_file(
    domain: str = Form(...),
    filename: str = Form(...),
    unpublished: str = Form(...)
):
    """Delete a file from unpublished storage and track as pending deletion."""
    logger.info("Delete unpublished file requested", extra={"domain": domain, "file_name": filename})
    try:
        from ds import read_domain_metadata, write_domain_metadata
        from datetime import datetime, timedelta, timezone

        # Helper for UTC time - frontend will convert to local timezone
        def get_ist_time():
            return datetime.now().isoformat()
        
        file_path = os.path.join("unpublished", domain, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # Track pending deletions in metadata with timestamps
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        current_time = get_ist_time()
        
        # If file was a previously published file, mark for vector deletion
        if filename in metadata["last_published_files"]:
            # Get list of existing pending deleted filenames
            existing_deleted = [item["filename"] if isinstance(item, dict) else item 
                               for item in metadata["pending_deleted_files"]]
            if filename not in existing_deleted:
                metadata["pending_deleted_files"].append({
                    "filename": filename,
                    "deleted_at": current_time
                })
        
        # If file was pending add (never published), just remove from pending
        metadata["pending_added_files"] = [
            item for item in metadata["pending_added_files"]
            if (item["filename"] if isinstance(item, dict) else item) != filename
        ]
        
        write_domain_metadata(db_dir, metadata)
        logger.info("Delete unpublished file completed", extra={"domain": domain, "file_name": filename})
        return {"message": "File deleted from unpublished storage", "filename": filename}
    except Exception as e:
        logger.exception("Delete unpublished file failed", extra={"domain": domain, "file_name": filename, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@router.post("/publish")
def publish_domain_files(
    domain: str = Form(...)
):
    """Incremental publish - only process pending file changes with rollback support."""
    logger.info("Publish requested", extra={"domain": domain})
    from ds import read_domain_metadata, write_domain_metadata, DocumentQuerySystem
    
    db_dir = f"db/{domain}"
    unpublished_dir = os.path.join("unpublished", domain)
    published_dir = os.path.join("documents", domain)
    
    try:
        metadata = read_domain_metadata(db_dir)
        
        # Extract filenames from pending files (handle both old string format and new dict format)
        def get_filename(item):
            return item["filename"] if isinstance(item, dict) else item
        
        pending_added_raw = list(metadata.get("pending_added_files", []))
        pending_deleted_raw = list(metadata.get("pending_deleted_files", []))
        pending_added = [get_filename(item) for item in pending_added_raw]
        pending_deleted = [get_filename(item) for item in pending_deleted_raw]
        
        # No pending changes - check if there are files in unpublished (first-time publish or re-publish after unpublish)
        already_published_files = []  # Files already in vector DB, just need to move back
        if not pending_added and not pending_deleted:
            # Check for files in unpublished directory
            if os.path.isdir(unpublished_dir):
                existing_unpublished = [f for f in os.listdir(unpublished_dir) 
                                        if os.path.isfile(os.path.join(unpublished_dir, f))]
                if existing_unpublished:
                    # Check which files are already in vector DB (from last_published_files)
                    last_published_set = set(metadata.get("last_published_files", []))
                    for f in existing_unpublished:
                        decoded_f = urllib.parse.unquote(f)
                        if decoded_f in last_published_set or f in last_published_set:
                            # Already in vector DB - just move back, don't re-ingest
                            already_published_files.append(f)
                        else:
                            # New file - needs ingestion
                            pending_added.append(f)
                    
                    # If all files are already published, just move them back
                    if not pending_added and already_published_files:
                        os.makedirs(published_dir, exist_ok=True)
                        moved_back = []
                        for filename in already_published_files:
                            src = os.path.join(unpublished_dir, filename)
                            decoded_filename = urllib.parse.unquote(filename)
                            dst = os.path.join(published_dir, decoded_filename)
                            if os.path.exists(src):
                                shutil.move(src, dst)
                                moved_back.append(decoded_filename)
                        # Cleanup empty unpublished dir
                        try:
                            if os.path.isdir(unpublished_dir) and not os.listdir(unpublished_dir):
                                os.rmdir(unpublished_dir)
                        except OSError:
                            pass
                        return {"status": "published", "message": f"Re-published {len(moved_back)} files (vector DB preserved)", "filenames": moved_back, "deleted": []}
                else:
                    logger.info("Publish no-op; unpublished directory has no files", extra={"domain": domain})
                    return {"status": "published", "message": "No pending changes to publish", "filenames": [], "deleted": []}
            else:
                logger.info("Publish no-op; no pending changes and no unpublished directory", extra={"domain": domain})
                return {"status": "published", "message": "No pending changes to publish", "filenames": [], "deleted": []}
        
        # === ROLLBACK CHECKPOINT: Save current state ===
        rollback_metadata = {k: list(v) if isinstance(v, list) else v for k, v in metadata.items()}
        processed_deletes = []
        processed_adds = []
        moved_files = []  # Track files moved for rollback
        
        try:
            os.makedirs(published_dir, exist_ok=True)
            dq = SESSION_DS["admin"]
            
            # Step 1: Delete vectors for pending_deleted_files
            for filename in pending_deleted:
                try:
                    if domain in dq.collections:
                        dq.collections[domain].delete_file_from_vectordb(filename)
                        logger.info("Deleted vectors during incremental publish", extra={"domain": domain, "file_name": filename})
                    processed_deletes.append(filename)
                except Exception as e:
                    logger.warning("Could not delete vectors during incremental publish", extra={"domain": domain, "file_name": filename, "error": str(e)})
                    # Continue - file may not exist in DB (idempotent)
                    processed_deletes.append(filename)
            
            # Step 2: Move files from unpublished to documents
            files_to_ingest = []
            for filename in pending_added:
                src = os.path.join(unpublished_dir, filename)
                decoded_filename = urllib.parse.unquote(filename)
                dst = os.path.join(published_dir, decoded_filename)
                
                if os.path.exists(src):
                    shutil.move(src, dst)
                    moved_files.append((dst, src, filename))  # (current_loc, original_loc, original_name)
                    files_to_ingest.append(dst)
                    processed_adds.append(decoded_filename)
                    logger.info("Moved file from unpublished to published during incremental publish", extra={"domain": domain, "source": src, "destination": dst, "file_name": filename})
                else:
                    logger.warning("File missing in unpublished directory during publish", extra={"domain": domain, "file_name": filename, "path": src})
            
            # Step 3: Ingest only new files (incremental)
            ingest_results = {}
            if files_to_ingest:
                if domain not in dq.collections:
                    dq.collections[domain] = DocumentQuerySystem(persist_dir=db_dir)
                
                # Ingest only the new files
                file_map = {domain: files_to_ingest}
                ingest_results = dq.ingest_all(file_map)
                logger.info("Completed incremental ingest", extra={"domain": domain, "files_ingested": len(files_to_ingest)})
            
            # Step 4: Update metadata - SUCCESS
            from datetime import datetime, timedelta, timezone
            
            # Helper for UTC time - frontend will convert to local timezone
            def get_ist_time():
                return datetime.now().isoformat()

            last_published = set(metadata.get("last_published_files", []))
            # Remove deleted files from last_published
            for f in pending_deleted:
                last_published.discard(f)
            # Add new files to last_published  
            for f in processed_adds:
                last_published.add(f)
            
            metadata["last_published_files"] = list(last_published)
            metadata["last_published_at"] = get_ist_time()
            metadata["pending_added_files"] = []
            metadata["pending_deleted_files"] = []
            write_domain_metadata(db_dir, metadata)
            
            # Cleanup empty unpublished dir
            try:
                if os.path.isdir(unpublished_dir) and not os.listdir(unpublished_dir):
                    os.rmdir(unpublished_dir)
            except OSError:
                pass
            
            # Get summary and questions for the domain
            domain_summary_data = dq.get_domain_summary_and_questions(domain) if domain in dq.collections else {}
            logger.info("Publish completed", extra={"domain": domain, "added_count": len(processed_adds), "deleted_count": len(processed_deletes)})
            return {
                "status": "published",
                "message": f"Incremental publish: +{len(processed_adds)} -{len(processed_deletes)} files",
                "filenames": processed_adds,
                "deleted": processed_deletes,
                "summary": domain_summary_data.get("summary", ""),
                "suggested_questions": domain_summary_data.get("suggested_questions", []),
                "ingest_results": ingest_results.get(domain, {})
            }
            
        except Exception as e:
            # === ROLLBACK: Restore state on failure ===
            logger.exception("Incremental publish failed, initiating rollback", extra={"domain": domain, "error": str(e)})
            
            # Move files back to unpublished
            os.makedirs(unpublished_dir, exist_ok=True)
            for current_loc, original_loc, original_name in moved_files:
                try:
                    if os.path.exists(current_loc):
                        shutil.move(current_loc, original_loc)
                        logger.info("Rollback moved file back to unpublished", extra={"domain": domain, "current_location": current_loc, "original_location": original_loc, "original_name": original_name})
                except Exception as rollback_err:
                    logger.warning("Rollback failed to move file back", extra={"domain": domain, "current_location": current_loc, "error": str(rollback_err)})
            
            # Restore metadata to pre-publish state
            write_domain_metadata(db_dir, rollback_metadata)
            logger.info("Rollback restored metadata to pre-publish state", extra={"domain": domain})
            
            raise HTTPException(status_code=500, detail=f"Publish failed (rolled back): {str(e)}")
            
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Publish failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Publish failed: {str(e)}")


@router.post("/delete-domain")
async def delete_domain(
    domain: str = Form(...)
):
    """Delete entire domain and all its files from documents, unpublished, and db folders."""
    logger.info("Delete domain requested", extra={"domain": domain})
    try:
        deleted_items = []
        
        # Delete from documents folder
        documents_dir = os.path.join("documents", domain)
        logger.debug("Checking documents directory before domain deletion", extra={"domain": domain, "documents_dir": documents_dir, "exists": os.path.exists(documents_dir)})
        if os.path.exists(documents_dir):
            shutil.rmtree(documents_dir)
            deleted_items.append(f"documents/{domain}")
        
        # Delete from unpublished folder
        unpublished_dir = os.path.join("unpublished", domain)
        if os.path.exists(unpublished_dir):
            shutil.rmtree(unpublished_dir)
            deleted_items.append(f"unpublished/{domain}")
        
        # Delete from db folder
        db_dir = os.path.join("db", domain)
        if os.path.exists(db_dir):
            shutil.rmtree(db_dir)
            deleted_items.append(f"db/{domain}")
        
        # Remove from admin collection
        dq_admin = SESSION_DS["admin"]
        if domain in dq_admin.collections:
            del dq_admin.collections[domain]
            deleted_items.append(f"admin collection: {domain}")

        logger.info("Domain deletion completed in SOP compendium storage", extra={"domain": domain, "deleted_items_count": len(deleted_items)})
        
        # Remove from all user sessions
        for key, dq in SESSION_DS.items():
            if key != "admin" and domain in dq.collections:
                del dq.collections[domain]
                deleted_items.append(f"session {key} collection: {domain}")
        
        return {
            "status": "deleted", 
            "domain": domain,
            "deleted_items": deleted_items
        }
    except Exception as e:
        logger.exception("Delete domain failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Domain deletion failed: {str(e)}")


@router.post("/download")
async def download_file(
    domain: str = Form(...),
    filename: str = Form(...)
):
    """Download a file from a domain."""
    logger.info("Download file requested", extra={"domain": domain, "file_name": filename})
    try:
        # normalize filename for both encoded and decoded storage
        decoded_name = urllib.parse.unquote(filename)
        encoded_name = urllib.parse.quote(decoded_name, safe='')

        # Try published directory first (decoded)
        published_path = os.path.join("documents", domain, decoded_name)
        if os.path.exists(published_path):
            logger.info("Download file served from published storage", extra={"domain": domain, "file_name": decoded_name})
            return FileResponse(path=published_path, filename=decoded_name, media_type='application/octet-stream')

        # Try unpublished directory (encoded then decoded)
        unpublished_path = os.path.join("unpublished", domain, encoded_name)
        if os.path.exists(unpublished_path):
            logger.info("Download file served from unpublished encoded storage", extra={"domain": domain, "file_name": decoded_name})
            return FileResponse(path=unpublished_path, filename=decoded_name, media_type='application/octet-stream')

        unpublished_path_decoded = os.path.join("unpublished", domain, decoded_name)
        if os.path.exists(unpublished_path_decoded):
            logger.info("Download file served from unpublished decoded storage", extra={"domain": domain, "file_name": decoded_name})
            return FileResponse(path=unpublished_path_decoded, filename=decoded_name, media_type='application/octet-stream')

        raise HTTPException(status_code=404, detail="File not found")

        # Try published directory first (decoded)
        published_path = os.path.join("documents", domain, decoded_name)
        if os.path.exists(published_path):
            return FileResponse(path=published_path, filename=decoded_name, media_type='application/octet-stream')

        # Try unpublished directory (encoded then decoded)
        unpublished_path = os.path.join("unpublished", domain, encoded_name)
        if os.path.exists(unpublished_path):
            return FileResponse(path=unpublished_path, filename=decoded_name, media_type='application/octet-stream')

        unpublished_path_decoded = os.path.join("unpublished", domain, decoded_name)
        if os.path.exists(unpublished_path_decoded):
            return FileResponse(path=unpublished_path_decoded, filename=decoded_name, media_type='application/octet-stream')
        
        raise HTTPException(status_code=404, detail="File not found")
    except HTTPException:
        logger.warning("Download file failed with HTTP exception", extra={"domain": domain, "file_name": filename})
        raise
    except Exception as e:
        logger.exception("Download file failed", extra={"domain": domain, "file_name": filename, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")



@router.post("/download-all")
async def download_all_files(domain: str = Form(...)):
    """Download all files from a domain as a ZIP archive.
    
    Supports both published (documents/) and unpublished files.
    Uses run_in_executor for cleaner async handling with single worker.
    """
    import asyncio
    logger.info("Download all files requested", extra={"domain": domain})
    try:
        files_to_zip = []
        
        # Collect files from published directory
        published_dir = os.path.join("documents", domain)
        if os.path.isdir(published_dir):
            for filename in os.listdir(published_dir):
                file_path = os.path.join(published_dir, filename)
                if os.path.isfile(file_path) and not filename.startswith("."):
                    files_to_zip.append((file_path, filename))
        
        # Collect files from unpublished directory
        unpublished_dir = os.path.join("unpublished", domain)
        if os.path.isdir(unpublished_dir):
            for filename in os.listdir(unpublished_dir):
                file_path = os.path.join(unpublished_dir, filename)
                if os.path.isfile(file_path) and not filename.startswith("."):
                    # Decode URL-encoded filenames for proper display in ZIP
                    decoded_filename = urllib.parse.unquote(filename)
                    # Avoid duplicates (same file in both dirs)
                    if not any(f[1] == decoded_filename for f in files_to_zip):
                        files_to_zip.append((file_path, decoded_filename))
        
        if not files_to_zip:
            raise HTTPException(status_code=404, detail="No files found in domain")
        logger.info("Prepared files for domain zip", extra={"domain": domain, "files_count": len(files_to_zip)})
        
        def create_zip_sync(files):
            """Create ZIP in thread pool - blocking I/O offloaded from event loop."""
            buffer = io.BytesIO()
            # Use ZIP_STORED (no compression) for faster processing with single worker
            with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_STORED) as zf:
                for file_path, arcname in files:
                    zf.write(file_path, arcname)
            buffer.seek(0)
            return buffer.read()
        
        async def generate_zip_async():
            """Async generator that yields ZIP data using executor."""
            loop = asyncio.get_event_loop()
            # Run blocking ZIP creation in thread pool executor
            zip_data = await loop.run_in_executor(None, create_zip_sync, files_to_zip)
            yield zip_data
        
        zip_filename = f"{domain}_files.zip"
        
        return StreamingResponse(
            generate_zip_async(),
            media_type='application/zip',
            headers={
                "Content-Disposition": f"attachment; filename=\"{zip_filename}\""
            }
        )
        
    except HTTPException:
        logger.warning("Download all files failed with HTTP exception", extra={"domain": domain})
        raise
    except Exception as e:
        logger.exception("Download all files failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Download all failed: {str(e)}")


@router.post("/domain/summary")
async def get_domain_summary(domain: str = Form(...)):
    """Get summary and suggested questions for a specific domain."""
    logger.info("Domain summary requested", extra={"domain": domain})
    try:
        dq = SESSION_DS["admin"]
        if domain not in dq.collections:
            # Lazy-load admin domain if persisted DB exists after restart
            if os.path.exists(f"db/{domain}"):
                from ds import DocumentQuerySystem
                dq.collections[domain] = DocumentQuerySystem(persist_dir=f"db/{domain}")
            else:
                raise HTTPException(status_code=404, detail="Domain not found")
        
        summary_data = dq.get_domain_summary_and_questions(domain)
        logger.info("Domain summary fetched", extra={"domain": domain, "questions_count": len(summary_data.get('suggested_questions', []))})
        return {
            "domain": domain,
            "summary": summary_data.get("summary", ""),
            "suggested_questions": summary_data.get("suggested_questions", [])
        }
    except Exception as e:
        logger.exception("Domain summary fetch failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get domain summary: {str(e)}")

@router.post("/unpublish")
async def unpublish_domain_files(
    domain: str = Form(...)
):
    """Unpublish published files for a domain - preserves vector DB for incremental updates."""
    logger.info("Unpublish requested", extra={"domain": domain})
    try:
        published_dir = os.path.join("documents", domain)
        if not os.path.isdir(published_dir):
            logger.info("Unpublish no-op; no published directory", extra={"domain": domain})
            return {"status": "unpublished", "message": "No published files to unpublish", "filenames": []}
        
        filenames = [f for f in os.listdir(published_dir) if os.path.isfile(os.path.join(published_dir, f))]
        if not filenames:
            logger.info("Unpublish no-op; no published files", extra={"domain": domain})
            return {"status": "unpublished", "message": "No published files to unpublish", "filenames": []}
        
        # Create unpublished directory
        unpublished_dir = os.path.join("unpublished", domain)
        os.makedirs(unpublished_dir, exist_ok=True)
        
        # Move files from published to unpublished
        encoded_filenames = []
        for filename in filenames:
            # URL-encode filename to handle spaces
            encoded_filename = urllib.parse.quote(filename, safe='')
            encoded_filenames.append(encoded_filename)
            src = os.path.join(published_dir, filename)
            dst = os.path.join(unpublished_dir, filename)
            shutil.move(src, dst)
        
        # Remove empty published directory
        try:
            os.rmdir(published_dir)
        except OSError:
            pass  # Directory might not be empty if there are hidden files
        
        # === PRESERVE VECTOR DB - DO NOT CLEAR ===
        # Vector DB is preserved for incremental updates on next publish
        # Only clear pending lists since files are now in unpublished state
        from ds import read_domain_metadata, write_domain_metadata
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        metadata["pending_added_files"] = []
        metadata["pending_deleted_files"] = []
        # Keep last_published_files intact - needed for tracking deletions
        write_domain_metadata(db_dir, metadata)
        logger.info("Unpublish completed", extra={"domain": domain, "moved_files_count": len(filenames)})
        return {
            "status": "unpublished", 
            "message": "Files unpublished successfully. Vector DB preserved for incremental updates.", 
            "filenames": filenames
        }
    except Exception as e:
        logger.exception("Unpublish failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Unpublish failed: {str(e)}")


@router.post("/pending-changes")
async def get_pending_changes(
    domain: str = Form(...)
):
    """Get pending file changes for admin review before publishing."""
    logger.info("Pending changes requested", extra={"domain": domain})
    try:
        from ds import read_domain_metadata
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        logger.info("Pending changes fetched", extra={"domain": domain, "pending_added_count": len(metadata.get('pending_added_files', [])), "pending_deleted_count": len(metadata.get('pending_deleted_files', []))})
        return {
            "domain": domain,
            "pending_added_files": metadata.get("pending_added_files", []),
            "pending_deleted_files": metadata.get("pending_deleted_files", []),
            "last_published_files": metadata.get("last_published_files", []),
            "last_published_at": metadata.get("last_published_at")
        }
    except Exception as e:
        logger.exception("Pending changes fetch failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get pending changes: {str(e)}")