import os
import shutil
import mimetypes
import urllib.parse
from fastapi import UploadFile, Form, File, APIRouter, HTTPException
from typing import Optional, List
import subprocess
from fastapi.responses import FileResponse
from ds import MultiCollectionQueryManager
from langchain_core.messages import HumanMessage
from models import QueryRequest
router = APIRouter()
import time

SESSION_DS = {}
try:
    SESSION_DS["admin"] = MultiCollectionQueryManager("db")
except Exception:
    SESSION_DS["admin"] = MultiCollectionQueryManager("db")

def get_dq(user_id: str, session_id: str) -> MultiCollectionQueryManager:
    """Get or create MultiCollectionQueryManager for user session."""
    key = (user_id,session_id)
    if key not in SESSION_DS:
        dq = MultiCollectionQueryManager("db")
        # Copy admin collections to user session
        admin_dq = SESSION_DS["admin"]
        for domain, collection in admin_dq.collections.items():
            dq.collections[domain] = collection
        SESSION_DS[key]=dq
    return SESSION_DS[key]


def get_files(domain: str):
    """Get files from specified domain directory."""
    collection_files = {}

    folder_path = os.path.abspath(f"documents/{domain}")
    os.makedirs(folder_path, exist_ok=True)  

    files = [
        os.path.join(folder_path, f)
        for f in os.listdir(folder_path)
        if os.path.isfile(os.path.join(folder_path, f)) and not f.startswith(".")
    ]
    collection_files[domain] = files
    return collection_files

@router.post("/rename-domain")
async def rename_domain(
    old_domain: str = Form(...),
    new_domain: str = Form(...),
):
    """Rename a domain across SOP storage (documents/unpublished/db) and reload in-memory collections."""
    old_domain = (old_domain or "").strip()
    new_domain = (new_domain or "").strip()
    if not old_domain or not new_domain:
        raise HTTPException(status_code=400, detail="old_domain and new_domain are required")
    if old_domain == new_domain:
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
    return {"status": "renamed", "old_domain": old_domain, "new_domain": new_domain, "moved": moved}
    
@router.post("/upload")
async def upload_files(
    files: List[UploadFile] = File(...),
    domain: str = Form(...),
):
    """Upload files to specified domain and ingest into SOP system."""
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
    
    return {
        "status": "uploaded",
        "filenames": uploaded_filenames,
        "summary": domain_summary_data.get("summary", ""),
        "suggested_questions": domain_summary_data.get("suggested_questions", []),
        "ingest_results": ingest_results.get(domain, {})
    }

@router.post("/query/")
async def query_docs(data: QueryRequest):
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
    print("***************************************")
    print(custom_prompt)

    if data.query.strip() == "give me the synopsis":
        summary_data = dq.get_domain_summary_and_questions(domain)

        summary_text = summary_data.get("summary", "") or ""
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

    return {
        "query": data.query,
        "answer": answer,
        "context": final_docs,
        "metadata": metadata,
    }


@router.post("/clear-session/")
async def clear_user_session(user_id: str = Form(...), session_id: str = Form(...)):
    """Clear user session data and files."""
    user_dir = f"rag/{user_id}/{session_id}"
    db_path = f"db/{user_id}/{session_id}"
    if os.path.exists(user_dir):
        shutil.rmtree(user_dir)
    if os.path.exists(db_path):
        shutil.rmtree(db_path)
    
    key = (user_id, session_id)
    SESSION_DS.pop(key,None)
    return {"status": "cleared", "user_id": user_id, "session_id":session_id}

@router.post("/delete")
async def delete_file(domain: str = Form(...), filename: str = Form(...)):
    """Delete file from specified domain."""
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
                    print(f"Warning: Could not delete from session {key}: {e}")
        
        return {"status": "deleted", "filename": filename}
    else:
        return {"status": "not_found", "filename": filename}
    
@router.post("/preview/")
async def preview_file(
    filename: str = Form(...),
    user_id: str = Form(...),
    session_id: str = Form(...)
):
    """Preview SOP document file as PDF or original format."""
    
    temp_dir = os.path.join("temp", str(user_id), str(session_id))
    os.makedirs(temp_dir, exist_ok=True)
    
    upload_path = f"rag/{user_id}/{session_id}/data/uploads"
    file_path = os.path.join(upload_path, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    ext = os.path.splitext(filename)[1].lower()
    if ext == ".docx":
        pdf_filename = os.path.splitext(filename)[0] + ".pdf"
        pdf_path = os.path.join(temp_dir, pdf_filename)
        try:
            subprocess.run(
                [
                    "soffice", "--headless", "--convert-to", "pdf",
                    "--outdir", temp_dir, file_path
                ],
                check=True
            )
        except subprocess.CalledProcessError:
            raise HTTPException(status_code=500, detail="DOCX to PDF conversion failed")
        if not os.path.exists(pdf_path):
            raise HTTPException(status_code=500, detail="PDF not generated")
        return FileResponse(
            path=pdf_path,
            media_type="application/pdf",
            filename=pdf_filename,
            headers={"Content-Disposition": f'inline; filename="{pdf_filename}"'},
        )
    
    mime_type, _ = mimetypes.guess_type(file_path)
    return FileResponse(
        path=file_path,
        media_type=mime_type or "application/octet-stream",
        filename=filename
    )


@router.post("/upload-unpublished")
async def upload_unpublished_files(
    files: List[UploadFile] = File(...),
    domain: str = Form(...),
    unpublished: str = Form(...)
):
    """Upload files to unpublished storage."""
    try:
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
        
        return {"message": "Files uploaded to unpublished storage", "filenames": saved_files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Upload failed: {str(e)}")


@router.post("/delete-unpublished")
async def delete_unpublished_file(
    domain: str = Form(...),
    filename: str = Form(...),
    unpublished: str = Form(...)
):
    """Delete a file from unpublished storage."""
    try:
        file_path = os.path.join("unpublished", domain, filename)
        if os.path.exists(file_path):
            os.remove(file_path)
        return {"message": "File deleted from unpublished storage", "filename": filename}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Delete failed: {str(e)}")


@router.post("/publish")
async def publish_domain_files(
    domain: str = Form(...)
):
    """Publish unpublished files for a domain."""
    try:
        unpublished_dir = os.path.join("unpublished", domain)
        if not os.path.isdir(unpublished_dir):
            return {"status": "published", "message": "No unpublished files to publish", "filenames": []}
        
        filenames = [f for f in os.listdir(unpublished_dir) if os.path.isfile(os.path.join(unpublished_dir, f))]
        if not filenames:
            return {"status": "published", "message": "No unpublished files to publish", "filenames": []}
        
        # Create published directory
        published_dir = os.path.join("documents", domain)
        os.makedirs(published_dir, exist_ok=True)
        
        print("working")
        # Move files from unpublished to published
        decoded_filenames = []
        for filename in filenames:
            # Decode URL-encoded filename to restore spaces
            decoded_filename = urllib.parse.unquote(filename)
            decoded_filenames.append(decoded_filename)
            src = os.path.join(unpublished_dir, filename)
            dst = os.path.join(published_dir, decoded_filename)
            shutil.move(src, dst)
        print("working till here")
        # Remove empty unpublished directory
        os.rmdir(unpublished_dir)
        
        # Ingest files into the domain collection
        dq = SESSION_DS["admin"]
        if domain not in dq.collections:
            from ds import DocumentQuerySystem
            dq.collections[domain] = DocumentQuerySystem(persist_dir=f"db/{domain}")
        else:
            # Clear existing vectors while keeping the db folder to avoid ID collisions
            try:
                dq.collections[domain].clear_all_documents()
            except Exception as e:
                print(f"Warning: could not clear existing vectors for {domain}: {e}")
        print("yo")
        print(get_files(domain))
        start_time = time.time()

        ingest_results = dq.ingest_all(get_files(domain))
        end = time.time()
        print("debug ", end - start_time)
        print("working pakka")
        # Get summary and questions for the domain
        domain_summary_data = dq.get_domain_summary_and_questions(domain)
        print("debuggg ", time.time() - end)
        return {
            "status": "published", 
            "message": "Files published successfully", 
            "filenames": decoded_filenames,
            "summary": domain_summary_data.get("summary", ""),
            "suggested_questions": domain_summary_data.get("suggested_questions", []),
            "ingest_results": ingest_results.get(domain, {})
        }
    except Exception as e:
        # # Rollback: move files back to unpublished
        # published_dir = os.path.join("documents", domain)
        # unpublished_dir = os.path.join("unpublished", domain)
        # if os.path.exists(published_dir):
        #     os.makedirs(unpublished_dir, exist_ok=True)
        #     for f in os.listdir(published_dir):
        #         src = os.path.join(published_dir, f)
        #         dst = os.path.join(unpublished_dir, urllib.parse.quote(f, safe=''))
        #         if os.path.isfile(src):
        #             shutil.move(src, dst)
        #     try:
        #         os.rmdir(published_dir)
        #     except OSError:
        #         pass
        raise HTTPException(status_code=500, detail=f"Publish failed: {str(e)}")


@router.post("/delete-domain")
async def delete_domain(
    domain: str = Form(...)
):
    """Delete entire domain and all its files from documents, unpublished, and db folders."""
    try:
        deleted_items = []
        
        # Delete from documents folder
        documents_dir = os.path.join("documents", domain)
        print("===============================================================================path")
        print(os.path.exists(documents_dir))
        print("===============================================================================path")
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

        print(deleted_items)
        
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
        raise HTTPException(status_code=500, detail=f"Domain deletion failed: {str(e)}")


@router.post("/download")
async def download_file(
    domain: str = Form(...),
    filename: str = Form(...)
):
    """Download a file from a domain."""
    try:
        # normalize filename for both encoded and decoded storage
        decoded_name = urllib.parse.unquote(filename)
        encoded_name = urllib.parse.quote(decoded_name, safe='')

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
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Download failed: {str(e)}")


@router.post("/domain/summary")
async def get_domain_summary(domain: str = Form(...)):
    """Get summary and suggested questions for a specific domain."""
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
        return {
            "domain": domain,
            "summary": summary_data.get("summary", ""),
            "suggested_questions": summary_data.get("suggested_questions", [])
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get domain summary: {str(e)}")

@router.post("/unpublish")
async def unpublish_domain_files(
    domain: str = Form(...)
):
    """Unpublish published files for a domain by moving them back to unpublished."""
    try:
        published_dir = os.path.join("documents", domain)
        if not os.path.isdir(published_dir):
            return {"status": "unpublished", "message": "No published files to unpublish", "filenames": []}
        
        filenames = [f for f in os.listdir(published_dir) if os.path.isfile(os.path.join(published_dir, f))]
        if not filenames:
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
        
        # Remove from admin collection and clear database
        dq_admin = SESSION_DS["admin"]
        if domain in dq_admin.collections:
            # Clear the vector database for this domain
            try:
                dq_admin.collections[domain].clear_all_documents()
            except Exception as e:
                print(f"Warning: Could not clear documents for {domain}: {e}")
            del dq_admin.collections[domain]
        
        # Remove from all user sessions
        for key, dq in SESSION_DS.items():
            if key != "admin" and domain in dq.collections:
                del dq.collections[domain]
        
        return {
            "status": "unpublished", 
            "message": "Files unpublished successfully", 
            "filenames": filenames
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Unpublish failed: {str(e)}")