import os
import asyncio
import shutil
import urllib.parse
import zipfile
import logging
import json
import time
import tempfile

from datetime import datetime, timezone
from http import HTTPStatus
from fastapi import UploadFile, Form, File, APIRouter, HTTPException, Request, Response
from fastapi.routing import APIRoute
from typing import Optional, List, Dict, Any
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask
from ds import MultiCollectionQueryManager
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

_admin_dq: Optional[MultiCollectionQueryManager] = None
# NOTE: The admin MCQ is initialized in main.py's @app.on_event("startup")
# handler via set_admin_dq(). Do NOT create one at module-import time.






# Per-domain locks to serialise mutating operations (rename, publish, delete)
# on the same domain.  Each domain gets its own asyncio.Lock so different
# domains can be mutated concurrently.
_domain_locks: Dict[str, asyncio.Lock] = {}

def _get_domain_lock(domain: str) -> asyncio.Lock:
    """Return (or create) an asyncio.Lock for *domain*."""
    if domain not in _domain_locks:
        _domain_locks[domain] = asyncio.Lock()
    return _domain_locks[domain]



# Maximum allowed lengths for domain/file names to prevent abuse
_MAX_NAME_LENGTH = 255


def _sanitize_domain_name(domain: str) -> str:
    """Reject dangerous domain names that could escape storage roots."""
    cleaned = (domain or "").strip()
    if (
        not cleaned
        or "\x00" in cleaned
        or len(cleaned) > _MAX_NAME_LENGTH
        or os.path.isabs(cleaned)
        or "/" in cleaned
        or "\\" in cleaned
        or cleaned in {".", ".."}
    ):
        raise HTTPException(status_code=400, detail="Invalid domain name")
    return cleaned


def _sanitize_filename(filename: str) -> str:
    """Reject path-like filenames while still supporting URL-encoded input.

    Decodes percent-encoded input then validates the result contains no
    directory traversal sequences, null bytes, or OS-reserved characters.
    """
    decoded = urllib.parse.unquote((filename or "").strip())
    safe_name = os.path.basename(decoded)
    if (
        not safe_name
        or safe_name in {".", ".."}
        or safe_name != decoded
        or "\x00" in safe_name
        or len(safe_name) > _MAX_NAME_LENGTH
        or "/" in decoded
        or "\\" in decoded
    ):
        raise HTTPException(status_code=400, detail="Invalid filename")
    return safe_name


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _require_admin_dq() -> MultiCollectionQueryManager:
    """Return admin DQ, creating an empty fallback shell if startup has not run yet."""
    global _admin_dq
    if _admin_dq is None:
        logger.warning("Admin query manager missing; creating empty fallback shell")
        _admin_dq = MultiCollectionQueryManager("db", load_collections=False)
    return _admin_dq


def set_admin_dq(dq: MultiCollectionQueryManager) -> None:
    """Set the admin MCQ instance (called from main.py startup)."""
    global _admin_dq
    _admin_dq = dq





def get_files(domain: str):
    """Get files from specified domain directory."""
    domain = _sanitize_domain_name(domain)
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
    old_domain = _sanitize_domain_name(old_domain)
    new_domain = _sanitize_domain_name(new_domain)
    if old_domain == new_domain:
        logger.info("Rename domain noop; old and new names are identical", extra={"domain": old_domain})
        return {"status": "noop", "old_domain": old_domain, "new_domain": new_domain}

    # Acquire domain lock to prevent concurrent rename/publish/delete on the same domain
    domain_lock = _get_domain_lock(old_domain)
    async with domain_lock:
        # Offload blocking filesystem moves to threadpool
        loop = asyncio.get_running_loop()

        def _rename_fs():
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
            return moved

        moved = await loop.run_in_executor(None, _rename_fs)

        # Rename the Qdrant collection (old_domain → new_domain)
        # Qdrant has no native rename, so we create a new collection, copy points, then delete old.
        def _rename_qdrant_collection():
            try:
                from ds import _get_qdrant_client
                client = _get_qdrant_client()
                existing = [c.name for c in client.get_collections().collections]
                if old_domain in existing and new_domain not in existing:
                    # Get old collection config to replicate it
                    old_info = client.get_collection(old_domain)
                    vectors_config = old_info.config.params.vectors

                    # Create new collection with same config
                    from qdrant_client.models import VectorParams
                    if isinstance(vectors_config, dict):
                        client.create_collection(
                            collection_name=new_domain,
                            vectors_config=vectors_config,
                        )
                    else:
                        client.create_collection(
                            collection_name=new_domain,
                            vectors_config=VectorParams(
                                size=vectors_config.size,
                                distance=vectors_config.distance,
                            ),
                        )

                    # Scroll all points WITH vectors for copying
                    all_points = []
                    offset = None
                    while True:
                        batch, next_offset = client.scroll(
                            collection_name=old_domain,
                            limit=100,
                            offset=offset,
                            with_payload=True,
                            with_vectors=True,
                        )
                        all_points.extend(batch)
                        if next_offset is None:
                            break
                        offset = next_offset

                    # Copy points to new collection
                    if all_points:
                        from qdrant_client.models import PointStruct
                        batch_size = 100
                        for i in range(0, len(all_points), batch_size):
                            batch = all_points[i:i + batch_size]
                            client.upsert(
                                collection_name=new_domain,
                                points=[
                                    PointStruct(
                                        id=p.id,
                                        vector=p.vector,
                                        payload=p.payload,
                                    )
                                    for p in batch
                                ],
                            )

                    # Delete old collection
                    client.delete_collection(old_domain)
                    logger.info("Renamed Qdrant collection", extra={"old": old_domain, "new": new_domain, "points": len(all_points)})
            except Exception as e:
                logger.warning("Qdrant collection rename failed (non-fatal)", extra={"old": old_domain, "new": new_domain, "error": str(e)})

        await loop.run_in_executor(None, _rename_qdrant_collection)

        # Refresh in-memory admin collection
        try:
            from ds import DocumentQuerySystem
        except Exception:
            DocumentQuerySystem = None  # type: ignore

        dq = _require_admin_dq()
        if old_domain in dq.collections:
            dq.collections.pop(old_domain, None)
            if DocumentQuerySystem is not None and os.path.exists(f"db/{new_domain}"):
                try:
                    dq.collections[new_domain] = DocumentQuerySystem(persist_dir=f"db/{new_domain}")
                except Exception:
                    pass

    logger.info("Rename domain completed", extra={"old_domain": old_domain, "new_domain": new_domain, "moved_count": len(moved)})
    return {"status": "renamed", "old_domain": old_domain, "new_domain": new_domain, "moved": moved}
    
@router.post("/upload")
async def upload_files(
    files: List[UploadFile] = File(...),
    domain: str = Form(...),
):
    """Upload files to specified domain and ingest into SOP system."""
    domain = _sanitize_domain_name(domain)
    logger.info("Upload files requested", extra={"domain": domain, "files_count": len(files)})
    upload_path = f"documents/{domain}/"
    os.makedirs(upload_path, exist_ok=True)
    uploaded_filenames = []
    for file in files:
        safe_filename = _sanitize_filename(file.filename)
        file_path = os.path.join(upload_path, safe_filename)
        content = await file.read()
        with open(file_path, "wb") as f:
            f.write(content)
        uploaded_filenames.append(safe_filename)

    loop = asyncio.get_event_loop()
    db_dir = f"db/{domain}"
    file_paths = [os.path.join(upload_path, f) for f in uploaded_filenames]

    from ds import ingest_worker, DocumentQuerySystem
    result = await loop.run_in_executor(None, ingest_worker, file_paths, db_dir)

    # Lightweight reload in main process — re-mmap ChromaDB, rebuild retriever
    def _reload_sync():
        dq = _require_admin_dq()
        if domain not in dq.collections:
            dq.collections[domain] = DocumentQuerySystem(persist_dir=db_dir, load_existing=False)
        dq.collections[domain].reload_from_disk()

    await loop.run_in_executor(None, _reload_sync)

    logger.info("Upload and ingest completed", extra={"domain": domain, "uploaded_count": len(uploaded_filenames)})
    return {
        "status": "uploaded",
        "filenames": uploaded_filenames,
        "summary": result.get("summary", ""),
        "suggested_questions": result.get("suggested_questions", []),
        "ingest_results": result
    }

@router.post("/query/")
async def query_docs(data: QueryRequest):
    logger.info("Query request received", extra={"user_id": data.user_id, "session_id": data.session_id})
    request_start = time.perf_counter()
    stage_ms: Dict[str, float] = {}

    def mark_stage(stage_name: str, stage_start: float) -> None:
        stage_ms[stage_name] = round((time.perf_counter() - stage_start) * 1000, 2)

    # --- Resolve target domain(s) ---
    stage_start = time.perf_counter()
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
    target_domains = [_sanitize_domain_name(domain) for domain in target_domains]
    mark_stage("resolve_domains", stage_start)

    # --- FAST PATH: Synopsis short-circuit (no MCQ / session needed) ---
    # Use only MongoDB-injected fields from backend proxy.
    if data.query.strip() == "give me the synopsis" and len(target_domains) == 1:
        stage_start = time.perf_counter()
        domain = target_domains[0]
        summary_text = data.summary or ""
        questions_list = data.history or []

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
        mark_stage("fast_path_synopsis", stage_start)
        logger.info(
            "Synopsis query completed (fast path)",
            extra={
                "domain": domain,
                "user_id": data.user_id,
                "session_id": data.session_id,
                "latency_ms": round((time.perf_counter() - request_start) * 1000, 2),
                "stage_ms": stage_ms,
            },
        )
        return {
            "query": data.query,
            "answer": combined_answer,
            "context": [],
            "metadata": {},
        }

    # --- Normal path: use admin MCQ ---
    dq = _require_admin_dq()
    logger.debug("Resolved query target domains", extra={"user_id": data.user_id, "session_id": data.session_id, "domains_count": len(target_domains)})

    from ds import DocumentQuerySystem
    loop = asyncio.get_running_loop()

    stage_start = time.perf_counter()
    def _ensure_domain_collections_loaded():
        for domain in target_domains:
            if domain not in dq.collections and os.path.exists(f"db/{domain}"):
                dq.collections[domain] = DocumentQuerySystem(
                    persist_dir=f"db/{domain}"
                )

    await loop.run_in_executor(None, _ensure_domain_collections_loaded)
    mark_stage("lazy_domain_load", stage_start)

    if len(target_domains) > 1 or (
        hasattr(data, "domains") and data.domains
    ):
        custom_prompt = (
            data.custom_prompt if hasattr(data, "custom_prompt") else None
        )

        stage_start = time.perf_counter()
        response = await loop.run_in_executor(
            None,
            lambda: dq.ask_multiple(
                domains=target_domains,
                question=data.query,
                chat_history=[],
                custom_prompt=custom_prompt,
            ),
        )
        mark_stage("multi_domain_rag", stage_start)
        logger.info(
            "Multi-domain query completed",
            extra={
                "user_id": data.user_id,
                "session_id": data.session_id,
                "domains_count": len(target_domains),
                "latency_ms": round((time.perf_counter() - request_start) * 1000, 2),
                "stage_ms": stage_ms,
            },
        )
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

    # Seed session history from MongoDB so LLM has full context (including Redis-cached exchanges)
    # For normal queries, history entries are JSON strings with {"query","answer"}.
    if data.history:
        from langchain_core.messages import HumanMessage, AIMessage
        messages = []
        for entry in data.history:
            if not isinstance(entry, str):
                continue
            try:
                payload = json.loads(entry)
            except Exception:
                continue

            if not isinstance(payload, dict):
                continue
            q = (payload.get("query") or "").strip()
            a = (payload.get("answer") or "").strip()
            if q:
                messages.append(HumanMessage(content=q))
            if a:
                messages.append(AIMessage(content=a))

        if messages:
            dqs = dq.collections.get(domain)
            if dqs:
                dqs.seed_history(data.session_id, messages)
                logger.debug("Seeded session history from MongoDB", extra={"session_id": data.session_id, "messages_count": len(messages)})

    stage_start = time.perf_counter()
    response = await loop.run_in_executor(
        None,
        lambda: agent.invoke(
            {"input": data.query, "custom_prompt": custom_prompt},
            config={
                "configurable": {
                    "session_id": data.session_id,
                    "custom_prompt": custom_prompt,
                }
            },
        ),
    )
    mark_stage("single_domain_rag", stage_start)

    final_docs = response.get("source_documents", [])
    answer = response.get("answer", "")
    metadata = response.get("metadata", {})
    logger.info(
        "Single-domain query completed",
        extra={
            "domain": domain,
            "user_id": data.user_id,
            "session_id": data.session_id,
            "source_docs_count": len(final_docs),
            "latency_ms": round((time.perf_counter() - request_start) * 1000, 2),
            "stage_ms": stage_ms,
        },
    )
    return {
        "query": data.query,
        "answer": answer,
        "context": final_docs,
        "metadata": metadata,
    }


@router.post("/delete")
async def delete_file(domain: str = Form(...), filename: str = Form(...)):
    """Delete file from specified domain."""
    domain = _sanitize_domain_name(domain)
    filename = _sanitize_filename(filename)
    logger.info("Delete file requested", extra={"domain": domain, "file_name": filename})
    file_path = f"documents/{domain}/{filename}"
    if os.path.exists(file_path):
        os.remove(file_path)

        loop = asyncio.get_running_loop()

        def _delete_from_admin():
            dq = _require_admin_dq()
            try:
                dq.delete_file(domain, filename)
            except Exception as e:
                logger.warning("Could not delete file from admin collection", extra={"domain": domain, "file_name": filename, "error": str(e)})

        await loop.run_in_executor(None, _delete_from_admin)
        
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
    domain = _sanitize_domain_name(domain)
    logger.info("Upload unpublished files requested", extra={"domain": domain, "files_count": len(files)})
    try:
        from ds import read_domain_metadata, write_domain_metadata
        
        # Create unpublished directory for domain
        unpublished_dir = os.path.join("unpublished", domain)
        os.makedirs(unpublished_dir, exist_ok=True)
        
        saved_files = []
        for f in files:
            filename = _sanitize_filename(f.filename)
            file_path = os.path.join(unpublished_dir, filename)
            content = await f.read()
            with open(file_path, "wb") as out:
                out.write(content)
            saved_files.append(filename)
        
        # Track pending additions in metadata with timestamps
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        current_time = _utc_now_iso()
        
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
    domain = _sanitize_domain_name(domain)
    filename = _sanitize_filename(filename)
    logger.info("Delete unpublished file requested", extra={"domain": domain, "file_name": filename})
    try:
        from ds import read_domain_metadata, write_domain_metadata
        
        file_path = os.path.join("unpublished", domain, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
        
        # Track pending deletions in metadata with timestamps
        db_dir = f"db/{domain}"
        metadata = read_domain_metadata(db_dir)
        current_time = _utc_now_iso()
        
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
async def publish_domain_files(
    domain: str = Form(...)
):
    """Incremental publish — only process pending file changes with rollback support.

    Protected by a per-domain lock so concurrent publishes on the same domain
    are serialised.  All work runs in the default threadpool.
    """
    domain = _sanitize_domain_name(domain)
    logger.info("Publish requested", extra={"domain": domain})
    from ds import read_domain_metadata, write_domain_metadata, DocumentQuerySystem, ingest_worker

    db_dir = f"db/{domain}"
    unpublished_dir = os.path.join("unpublished", domain)
    published_dir = os.path.join("documents", domain)

    domain_lock = _get_domain_lock(domain)
    async with domain_lock:
        loop = asyncio.get_running_loop()

        def _pre_ingest_sync():
            """Filesystem + vector-delete work runs here (threadpool).

            Returns either:
              - A final result dict (no-op / re-publish) with key "final" = True
              - A work-in-progress dict with files_to_ingest list and rollback state
            """
            metadata = read_domain_metadata(db_dir)

            # Extract filenames from pending files (handle both old string format and new dict format)
            def get_filename(item):
                return item["filename"] if isinstance(item, dict) else item

            pending_added_raw = list(metadata.get("pending_added_files", []))
            pending_deleted_raw = list(metadata.get("pending_deleted_files", []))
            pending_added = [get_filename(item) for item in pending_added_raw]
            pending_deleted = [get_filename(item) for item in pending_deleted_raw]

            # No pending changes — check if there are files in unpublished (first-time or re-publish)
            already_published_files = []
            if not pending_added and not pending_deleted:
                if os.path.isdir(unpublished_dir):
                    existing_unpublished = [
                        f for f in os.listdir(unpublished_dir)
                        if os.path.isfile(os.path.join(unpublished_dir, f))
                    ]
                    if existing_unpublished:
                        last_published_set = set(metadata.get("last_published_files", []))
                        for f in existing_unpublished:
                            decoded_f = urllib.parse.unquote(f)
                            if decoded_f in last_published_set or f in last_published_set:
                                already_published_files.append(f)
                            else:
                                pending_added.append(f)

                        # All files already published — just move them back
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
                            try:
                                if os.path.isdir(unpublished_dir) and not os.listdir(unpublished_dir):
                                    os.rmdir(unpublished_dir)
                            except OSError:
                                pass
                            return {
                                "final": True,
                                "status": "published",
                                "message": f"Re-published {len(moved_back)} files (vector DB preserved)",
                                "filenames": moved_back, "deleted": [],
                            }
                    else:
                        logger.info("Publish no-op; unpublished directory has no files", extra={"domain": domain})
                        return {"final": True, "status": "published", "message": "No pending changes to publish", "filenames": [], "deleted": []}
                else:
                    logger.info("Publish no-op; no pending changes and no unpublished directory", extra={"domain": domain})
                    return {"final": True, "status": "published", "message": "No pending changes to publish", "filenames": [], "deleted": []}

            # === ROLLBACK CHECKPOINT: Save current state ===
            rollback_metadata = {k: list(v) if isinstance(v, list) else v for k, v in metadata.items()}
            processed_deletes = []
            processed_adds = []
            moved_files = []       # (current_loc, original_loc, original_name)

            os.makedirs(published_dir, exist_ok=True)
            dq = _require_admin_dq()

            # Step 1: Delete vectors for pending_deleted_files
            for filename in pending_deleted:
                try:
                    if domain in dq.collections:
                        dq.collections[domain].delete_file_from_vectordb(filename)
                        logger.info("Deleted vectors during incremental publish", extra={"domain": domain, "file_name": filename})
                    processed_deletes.append(filename)
                except Exception as e:
                    logger.warning("Could not delete vectors during incremental publish", extra={"domain": domain, "file_name": filename, "error": str(e)})
                    processed_deletes.append(filename)

            # Step 2: Move files from unpublished to documents
            files_to_ingest = []
            for filename in pending_added:
                src = os.path.join(unpublished_dir, filename)
                decoded_filename = urllib.parse.unquote(filename)
                dst = os.path.join(published_dir, decoded_filename)

                if os.path.exists(src):
                    shutil.move(src, dst)
                    moved_files.append((dst, src, filename))
                    files_to_ingest.append(dst)
                    processed_adds.append(decoded_filename)
                    logger.info("Moved file from unpublished to published", extra={"domain": domain, "source": src, "destination": dst})
                else:
                    logger.warning("File missing in unpublished directory during publish", extra={"domain": domain, "file_name": filename, "path": src})

            return {
                "final": False,
                "files_to_ingest": files_to_ingest,
                "processed_adds": processed_adds,
                "processed_deletes": processed_deletes,
                "moved_files": moved_files,
                "rollback_metadata": rollback_metadata,
                "metadata": metadata,
                "pending_deleted": pending_deleted,
            }

        def _post_ingest_sync(ingest_results, processed_adds, processed_deletes, pending_deleted, metadata):
            """Post-ingestion work: reload in-memory state, update metadata (threadpool)."""
            dq = _require_admin_dq()
            ingested_files = list(processed_adds)

            # Reload in-memory state from disk after process-pool worker wrote new data
            if ingest_results:
                if domain not in dq.collections:
                    dq.collections[domain] = DocumentQuerySystem(persist_dir=db_dir, load_existing=False)
                dq.collections[domain].reload_from_disk()
                logger.info("Completed incremental ingest", extra={"domain": domain, "files_ingested": len(ingested_files)})

            # Generate follow-up questions from ALL domain chunks (not just new files)
            suggested_questions = []
            if domain in dq.collections and dq.collections[domain].chunks:
                try:
                    dqs = dq.collections[domain]
                    result = dqs._generate_summary_and_questions(dqs.chunks)
                    suggested_questions = result.get("questions", [])
                    dqs.suggested_questions = suggested_questions
                    logger.info("Generated domain-wide follow-up questions", extra={"domain": domain, "count": len(suggested_questions)})
                except Exception as e:
                    logger.warning("Follow-up question generation failed (non-fatal)", extra={"domain": domain, "error": str(e)})

            # Update metadata — SUCCESS
            last_published = set(metadata.get("last_published_files", []))
            for f in pending_deleted:
                last_published.discard(f)
            for f in processed_adds:
                last_published.add(f)

            metadata["last_published_files"] = list(last_published)
            metadata["last_published_at"] = _utc_now_iso()
            metadata["pending_added_files"] = []
            metadata["pending_deleted_files"] = []
            metadata["suggested_questions"] = suggested_questions
            write_domain_metadata(db_dir, metadata)

            try:
                if os.path.isdir(unpublished_dir) and not os.listdir(unpublished_dir):
                    os.rmdir(unpublished_dir)
            except OSError:
                pass

            logger.info("Publish completed", extra={"domain": domain, "added_count": len(processed_adds), "deleted_count": len(processed_deletes)})
            return {
                "status": "published",
                "message": f"Incremental publish: +{len(processed_adds)} -{len(processed_deletes)} files",
                "filenames": processed_adds,
                "deleted": processed_deletes,
                "ingest_results": ingest_results,
                "summary": "",
                "suggested_questions": suggested_questions,
            }

        def _rollback_sync(moved_files, ingested_files, processed_deletes, rollback_metadata):
            """Rollback on failure: restore files + vectors + metadata (threadpool)."""
            logger.exception("Incremental publish failed, initiating rollback", extra={"domain": domain})
            dq = _require_admin_dq()

            # 1) Move files back to unpublished
            os.makedirs(unpublished_dir, exist_ok=True)
            for current_loc, original_loc, original_name in moved_files:
                try:
                    if os.path.exists(current_loc):
                        shutil.move(current_loc, original_loc)
                        logger.info("Rollback: moved file back to unpublished", extra={"domain": domain, "file": original_name})
                except Exception as rb_err:
                    logger.warning("Rollback: failed to move file back", extra={"domain": domain, "file": original_name, "error": str(rb_err)})

            # 2) Revert vector-DB: delete any files we just ingested
            if ingested_files and domain in dq.collections:
                for fname in ingested_files:
                    try:
                        dq.collections[domain].delete_file_from_vectordb(fname)
                        logger.info("Rollback: removed ingested vectors", extra={"domain": domain, "file": fname})
                    except Exception as rb_err:
                        logger.warning("Rollback: failed to remove ingested vectors", extra={"domain": domain, "file": fname, "error": str(rb_err)})

            # 3) Revert vector-DB: re-ingest files whose vectors we deleted
            if processed_deletes and domain in dq.collections:
                restore_paths = []
                for fname in processed_deletes:
                    fpath = os.path.join(published_dir, fname)
                    if os.path.exists(fpath):
                        restore_paths.append(fpath)
                if restore_paths:
                    try:
                        dq.ingest_all({domain: restore_paths})
                        logger.info("Rollback: re-ingested previously deleted files", extra={"domain": domain, "count": len(restore_paths)})
                    except Exception as rb_err:
                        logger.warning("Rollback: failed to re-ingest deleted files", extra={"domain": domain, "error": str(rb_err)})

            # 4) Restore metadata to pre-publish state
            write_domain_metadata(db_dir, rollback_metadata)
            logger.info("Rollback: restored metadata to pre-publish state", extra={"domain": domain})

        try:
            # Phase 1: Filesystem + vector-delete work (threadpool)
            pre_result = await loop.run_in_executor(None, _pre_ingest_sync)

            # Early return for no-op / re-publish cases
            if pre_result.get("final"):
                pre_result.pop("final")
                return pre_result

            files_to_ingest = pre_result["files_to_ingest"]
            processed_adds = pre_result["processed_adds"]
            processed_deletes = pre_result["processed_deletes"]
            moved_files = pre_result["moved_files"]
            rollback_metadata = pre_result["rollback_metadata"]
            metadata = pre_result["metadata"]
            pending_deleted = pre_result["pending_deleted"]

            # Phase 2: Ingestion (threadpool)
            ingest_results = {}
            ingested_files = []
            if files_to_ingest:
                try:
                    ingest_results = await loop.run_in_executor(
                        None, ingest_worker, files_to_ingest, db_dir
                    )
                    ingested_files = list(processed_adds)
                except Exception as e:
                    logger.exception("Ingest worker failed in process pool", extra={"domain": domain, "error": str(e)})
                    await loop.run_in_executor(
                        None, _rollback_sync, moved_files, ingested_files, processed_deletes, rollback_metadata
                    )
                    raise HTTPException(status_code=500, detail=f"Publish failed (rolled back): {str(e)}")

            # Phase 3: Post-ingestion reload + metadata update (threadpool)
            try:
                result = await loop.run_in_executor(
                    None, _post_ingest_sync,
                    ingest_results, processed_adds, processed_deletes, pending_deleted, metadata
                )
                return result
            except Exception as e:
                logger.exception("Post-ingest finalization failed", extra={"domain": domain, "error": str(e)})
                await loop.run_in_executor(
                    None, _rollback_sync, moved_files, ingested_files, processed_deletes, rollback_metadata
                )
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
    domain = _sanitize_domain_name(domain)
    logger.info("Delete domain requested", extra={"domain": domain})

    domain_lock = _get_domain_lock(domain)
    async with domain_lock:
        try:
            loop = asyncio.get_running_loop()

            def _delete_sync():
                """Blocking filesystem deletions run in threadpool."""
                deleted = []
                for base in ("documents", "unpublished", "db"):
                    target = os.path.join(base, domain)
                    if os.path.exists(target):
                        shutil.rmtree(target)
                        deleted.append(f"{base}/{domain}")
                return deleted

            deleted_items = await loop.run_in_executor(None, _delete_sync)

            dq_admin = _require_admin_dq()
            if domain in dq_admin.collections:
                del dq_admin.collections[domain]
                deleted_items.append(f"admin collection: {domain}")

            # Clean up the domain lock entry itself
            _domain_locks.pop(domain, None)

            logger.info("Domain deletion completed in SOP compendium storage", extra={"domain": domain, "deleted_items_count": len(deleted_items)})

            return {
                "status": "deleted",
                "domain": domain,
                "deleted_items": deleted_items,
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
    domain = _sanitize_domain_name(domain)
    filename = _sanitize_filename(filename)
    logger.info("Download file requested", extra={"domain": domain, "file_name": filename})
    try:
        # normalize filename for both encoded and decoded storage
        decoded_name = filename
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
    domain = _sanitize_domain_name(domain)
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
        
        zip_filename = f"{domain}_files.zip"

        tmp_file = tempfile.NamedTemporaryFile(prefix=f"{domain}_", suffix=".zip", delete=False)
        tmp_zip_path = tmp_file.name
        tmp_file.close()

        def create_zip_sync(files, zip_path):
            """Create ZIP on disk to avoid loading large archives into memory."""
            with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_STORED) as zf:
                for file_path, arcname in files:
                    zf.write(file_path, arcname)

        def cleanup_temp(path: str):
            try:
                if os.path.exists(path):
                    os.remove(path)
            except Exception:
                logger.warning("Failed to cleanup temporary zip", extra={"path": path})

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, create_zip_sync, files_to_zip, tmp_zip_path)

        return FileResponse(
            path=tmp_zip_path,
            filename=zip_filename,
            media_type="application/zip",
            background=BackgroundTask(cleanup_temp, tmp_zip_path),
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
    domain = _sanitize_domain_name(domain)
    logger.info("Domain summary requested", extra={"domain": domain})
    try:
        dq = _require_admin_dq()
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
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Domain summary fetch failed", extra={"domain": domain, "error": str(e)})
        raise HTTPException(status_code=500, detail=f"Failed to get domain summary: {str(e)}")

@router.post("/unpublish")
async def unpublish_domain_files(
    domain: str = Form(...)
):
    """Unpublish published files for a domain - preserves vector DB for incremental updates."""
    domain = _sanitize_domain_name(domain)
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
    domain = _sanitize_domain_name(domain)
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