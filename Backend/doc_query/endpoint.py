# import os
# import shutil
# import mimetypes
# from fastapi import UploadFile, Form, File, APIRouter, HTTPException
# from typing import Optional, List
# import subprocess
# from fastapi.responses import FileResponse
# from ds import DocumentQuerySystem
# from models import QueryRequest

# router = APIRouter()
# SESSION_DS = {}

# def get_dq(user_id: str, session_id: str) -> DocumentQuerySystem:
#     """Get or create DocumentQuerySystem for user session."""
#     key = (user_id,session_id)
#     if key not in SESSION_DS:
#         persist_path = f"db/{user_id}/{session_id}"
#         dq = DocumentQuerySystem(persist_dir=persist_path)
#         SESSION_DS[key] = dq
#     return SESSION_DS[key]

# def get_user_files(user_id: str, session_id: str):
#     """Get list of uploaded files for user session."""
#     folder = f"documents/{user_id}/{session_id}/"
#     os.makedirs(folder, exist_ok=True)
#     return [os.path.join(folder, f) for f in os.listdir(folder) if not f.startswith('.')]

# @router.post("/upload/")
# async def upload_files(
#     files: List[UploadFile] = File(...),
#     user_id: str = Form(...),
#     session_id: str = Form(...)
# ):
#     """Upload files and ingest into document query system."""
#     upload_path = f"documents/{user_id}/{session_id}/"
#     os.makedirs(upload_path, exist_ok=True)
#     uploaded_filenames = []
#     for file in files:
#         file_path = os.path.join(upload_path, file.filename)
#         with open(file_path, "wb") as f:
#             f.write(await file.read())
#         uploaded_filenames.append(file.filename)

#     dq = get_dq(user_id, session_id)
#     user_files = get_user_files(user_id, session_id)
#     ingest_results = dq.ingest_files(user_files) 
    
#     return {
#         "status": "uploaded",
#         "filenames": uploaded_filenames,
#         "summary": ingest_results.get("summary", ""),
#         "suggested_questions": ingest_results.get("suggested_questions", []),
#         "ingest_results": ingest_results
#     }

# @router.post("/query/")
# async def query_docs(data: QueryRequest):
#     """Query documents using AI and return answer with context."""
#     dq = get_dq(data.user_id, data.session_id)
#     agent = dq.as_agent()
#     response = await agent.ainvoke(
#         {"input":data.query},
#         config={"configurable":{"session_id":data.session_id}}
#     )

#     final_docs = response.get("source_documents", [])
#     return {
#         "query": data.query,
#         "answer": response.get("answer",""),
#         "context": final_docs
#     }

# @router.post("/clear-session/")
# async def clear_user_session(user_id: str = Form(...), session_id: str = Form(...)):
#     """Clear user session data and files."""
#     user_dir = f"documents/{user_id}/{session_id}"
#     db_path = f"db/{user_id}/{session_id}"
#     if os.path.exists(user_dir):
#         shutil.rmtree(user_dir)
#     if os.path.exists(db_path):
#         shutil.rmtree(db_path)

#     key = (user_id, session_id)
#     SESSION_DS.pop(key,None)
#     return {"status": "cleared", "user_id": user_id, "session_id":session_id}

# @router.post("/delete-file/")
# async def delete_file(user_id: str = Form(...), session_id: str = Form(...), filename: str = Form(...)):
#     """Delete a specific file from user session."""
#     file_path = f"documents/{user_id}/{session_id}/{filename}"
#     if os.path.exists(file_path):
#         os.remove(file_path)
#         dq = get_dq(user_id, session_id)
#         dq.delete_file_from_vectordb(filename)
#         summary_data = dq.get_summary_and_questions()
#         return {
#             "status": "deleted", 
#             "filename": filename, 
#             "summary": summary_data.get("summary", ""),
#             "suggested_questions": summary_data.get("suggested_questions", [])
#         }
#     else:
#         return {"status": "not_found", "filename": filename, "suggested_questions": []}
    
# @router.post("/preview/")
# async def preview_file(
#     filename: str = Form(...),
#     user_id: str = Form(...),
#     session_id: str = Form(...)
# ):
#     """Preview document file as PDF or original format."""
    
#     temp_dir = os.path.join("temp", str(user_id), str(session_id))
#     os.makedirs(temp_dir, exist_ok=True)
#     upload_path = f"documents/{user_id}/{session_id}"
#     file_path = os.path.join(upload_path, filename)
#     if not os.path.exists(file_path):
#         raise HTTPException(status_code=404, detail="File not found")
#     ext = os.path.splitext(filename)[1].lower()
#     if ext == ".docx":
#         pdf_filename = os.path.splitext(filename)[0] + ".pdf"
#         pdf_path = os.path.join(temp_dir, pdf_filename)
#         try:
#             subprocess.run(
#                 [
#                     "soffice", "--headless", "--convert-to", "pdf",
#                     "--outdir", temp_dir, file_path
#                 ],
#                 check=True
#             )
#         except subprocess.CalledProcessError:
#             raise HTTPException(status_code=500, detail="DOCX to PDF conversion failed")
#         if not os.path.exists(pdf_path):
#             raise HTTPException(status_code=500, detail="PDF not generated")
#         return FileResponse(
#             path=pdf_path,
#             media_type="application/pdf",
#             filename=pdf_filename,
#             headers={"Content-Disposition": f'inline; filename="{pdf_filename}"'},
#         )

#     mime_type, _ = mimetypes.guess_type(file_path)
#     return FileResponse(
#         path=file_path,
#         media_type=mime_type or "application/octet-stream",
#         filename=filename
#     )


# @router.get("/session/{user_id}/{session_id}/summary")
# async def get_session_summary(user_id: str, session_id: str):
#     """Get summary and suggested questions for a specific session."""
#     try:
#         dq = get_dq(user_id, session_id)
#         summary_data = dq.get_summary_and_questions()
#         return {
#             "user_id": user_id,
#             "session_id": session_id,
#             "summary": summary_data.get("summary", ""),
#             "suggested_questions": summary_data.get("suggested_questions", [])
#         }
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Failed to get session summary: {str(e)}")

import os
import shutil
import mimetypes
from fastapi import UploadFile, Form, File, APIRouter, HTTPException
from typing import Optional, List
import subprocess
from fastapi.responses import FileResponse
from ds import DocumentQuerySystem
from models import QueryRequest

router = APIRouter()
SESSION_DS = {}

def get_dq(user_id: str, session_id: str) -> DocumentQuerySystem:
    """Get or create DocumentQuerySystem for user session."""
    key = (user_id,session_id)
    if key not in SESSION_DS:
        persist_path = f"db/{user_id}/{session_id}"
        dq = DocumentQuerySystem(persist_dir=persist_path)
        SESSION_DS[key] = dq
    return SESSION_DS[key]

def get_user_files(user_id: str, session_id: str):
    """Get list of uploaded files for user session."""
    folder = f"documents/{user_id}/{session_id}/"
    os.makedirs(folder, exist_ok=True)
    return [os.path.join(folder, f) for f in os.listdir(folder) if not f.startswith('.')]

@router.post("/upload/")
async def upload_files(
    files: List[UploadFile] = File(...),
    user_id: str = Form(...),
    session_id: str = Form(...)
):
    """Upload files and ingest into document query system."""
    upload_path = f"documents/{user_id}/{session_id}/"
    os.makedirs(upload_path, exist_ok=True)
    uploaded_filenames = []
    for file in files:
        file_path = os.path.join(upload_path, file.filename)
        with open(file_path, "wb") as f:
            f.write(await file.read())
        uploaded_filenames.append(file.filename)

    dq = get_dq(user_id, session_id)
    # user_files = get_user_files(user_id, session_id)
    uploaded_path = [os.path.join(upload_path, name) for name in uploaded_filenames]
    ingest_results = dq.ingest_files(uploaded_path) 
    
    return {
        "status": "uploaded",
        "filenames": uploaded_filenames,
        "summary": ingest_results.get("summary", ""),
        "suggested_questions": ingest_results.get("suggested_questions", []),
        "ingest_results": ingest_results
    }

@router.post("/query/")
async def query_docs(data: QueryRequest):
    """Query documents using AI and return answer with context."""
    dq = get_dq(data.user_id, data.session_id)
    # If the exact query matches the synopsis request, return summary and suggested questions as a single string
    if data.query.strip() == "give me the synopsis":
        summary_data = dq.get_summary_and_questions()
        summary_text = summary_data.get("summary", "") or ""
        questions_list = summary_data.get("suggested_questions", []) or []
        questions_block = "\n".join(f"- {q}" for q in questions_list) if questions_list else ""
        combined_answer = (
            f"**Summary**:\n{summary_text}" +
            (f"\n\nPossible follow-up questions:\n{questions_block}" if questions_block else "")
        )
        return {
            "query": data.query,
            "answer": combined_answer,
            "context": []
        }
    # Hydrate LangChain history from MongoDB
    if data.history:
        from langchain_core.messages import HumanMessage, AIMessage
        lc_messages = []
        for h in data.history:
            lc_messages.append(HumanMessage(content=h.query))
            lc_messages.append(AIMessage(content=h.answer))
        dq.seed_history(data.session_id, lc_messages)

    agent = dq.as_agent()
    response = await agent.ainvoke(
        {"input":data.query},
        config={"configurable":{"session_id":data.session_id}}
    )

    final_docs = response.get("source_documents", [])
    return {
        "query": data.query,
        "answer": response.get("answer",""),
        "context": final_docs
    }

@router.post("/clear-session/")
async def clear_user_session(user_id: str = Form(...), session_id: str = Form(...)):
    """Clear user session data and files."""
    user_dir = f"documents/{user_id}/{session_id}"
    db_path = f"db/{user_id}/{session_id}"
    if os.path.exists(user_dir):
        shutil.rmtree(user_dir)
    if os.path.exists(db_path):
        shutil.rmtree(db_path)

    key = (user_id, session_id)
    SESSION_DS.pop(key,None)
    return {"status": "cleared", "user_id": user_id, "session_id":session_id}

@router.post("/delete-file/")
async def delete_file(user_id: str = Form(...), session_id: str = Form(...), filename: str = Form(...)):
    """Delete a specific file from user session."""
    file_path = f"documents/{user_id}/{session_id}/{filename}"
    if os.path.exists(file_path):
        os.remove(file_path)
        dq = get_dq(user_id, session_id)
        dq.delete_file_from_vectordb(filename)
        summary_data = dq.get_summary_and_questions()
        return {
            "status": "deleted", 
            "filename": filename, 
            "summary": summary_data.get("summary", ""),
            "suggested_questions": summary_data.get("suggested_questions", [])
        }
    else:
        return {"status": "not_found", "filename": filename, "suggested_questions": []}
    
@router.post("/preview/")
async def preview_file(
    filename: str = Form(...),
    user_id: str = Form(...),
    session_id: str = Form(...)
):
    """Preview document file as PDF or original format."""
    
    temp_dir = os.path.join("temp", str(user_id), str(session_id))
    os.makedirs(temp_dir, exist_ok=True)
    upload_path = f"documents/{user_id}/{session_id}"
    file_path = os.path.join(upload_path, filename)
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    ext = os.path.splitext(filename)[1].lower()
    if ext in (".docx", ".doc", ".pptx", ".ppt"):
        pdf_filename = os.path.splitext(filename)[0] + ".pdf"
        pdf_path = os.path.join(temp_dir, pdf_filename)
        error_detail = {
            ".docx": "DOCX to PDF conversion failed",
            ".doc": "DOC to PDF conversion failed",
            ".pptx": "PPTX to PDF conversion failed",
            ".ppt": "PPT to PDF conversion failed",
        }.get(ext, "Conversion failed")
        try:
            subprocess.run(
                [
                    "soffice", "--headless", "--convert-to", "pdf",
                    "--outdir", temp_dir, file_path
                ],
                check=True
            )
        except subprocess.CalledProcessError:
            raise HTTPException(status_code=500, detail=error_detail)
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


@router.get("/session/{user_id}/{session_id}/summary")
async def get_session_summary(user_id: str, session_id: str):
    """Get summary and suggested questions for a specific session."""
    try:
        dq = get_dq(user_id, session_id)
        summary_data = dq.get_summary_and_questions()
        return {
            "user_id": user_id,
            "session_id": session_id,
            "summary": summary_data.get("summary", ""),
            "suggested_questions": summary_data.get("suggested_questions", [])
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session summary: {str(e)}")