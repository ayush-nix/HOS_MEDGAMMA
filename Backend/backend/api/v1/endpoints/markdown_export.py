import os
import shutil
import subprocess
import tempfile
import logging
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User

router = APIRouter()
logger = logging.getLogger(__name__)


class MarkdownExportRequest(BaseModel):
    markdown: str
    title: str = "Export"
    format: str = "pdf"  # pdf | docx
    source_ip: str | None = None


def _safe_filename(name: str) -> str:
    safe = "".join(ch if ch.isalnum() or ch in ("-", "_", " ") else "_" for ch in name).strip()
    return safe.replace(" ", "_")[:80] or "export"


def _latex_escape(text: str) -> str:
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(ch, ch) for ch in text)


def _resolve_source_ip(request: Request, payload_ip: str | None) -> str:
    if payload_ip:
        return payload_ip
    forwarded_for = request.headers.get("x-forwarded-for")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def _cleanup_temp_artifacts(output_path: str, tmpdir: str) -> None:
    try:
        if os.path.exists(output_path):
            os.remove(output_path)
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


@router.post("/export/markdown")
async def export_markdown_document(
    payload: MarkdownExportRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_active_user),
):
    if payload.format not in {"pdf", "docx"}:
        raise HTTPException(status_code=400, detail="Unsupported format. Use pdf or docx.")
    if not payload.markdown.strip():
        raise HTTPException(status_code=400, detail="Markdown content is empty.")

    pandoc_path = shutil.which("pandoc")
    if not pandoc_path:
        raise HTTPException(
            status_code=503,
            detail="Pandoc is not installed on the backend runtime.",
        )

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    source_ip = _resolve_source_ip(request, payload.source_ip)
    watermark_text = f"{now} | {source_ip}"
    title = payload.title.strip() or "Export"
    title = title.replace("\n", " ").replace("\r", " ")
    filename_base = _safe_filename(title)

    tmpdir = tempfile.mkdtemp(prefix=f"md_export_{current_user.id}_")
    input_path = os.path.join(tmpdir, "input.md")
    header_path = os.path.join(tmpdir, "header.tex")
    output_ext = "pdf" if payload.format == "pdf" else "docx"
    output_path = os.path.join(tmpdir, f"{filename_base}.{output_ext}")

    metadata_block = (
        f"**Generated:** {now}\n\n"
        f"**Source IP:** {source_ip}\n\n"
        "---\n\n"
    )
    with open(input_path, "w", encoding="utf-8") as f:
        f.write(metadata_block + payload.markdown.strip() + "\n")

    command = [pandoc_path, input_path, "-f", "gfm", "-o", output_path, "--standalone"]

    if payload.format == "pdf":
        with open(header_path, "w", encoding="utf-8") as f:
            f.write("\\usepackage{draftwatermark}\n")
            f.write(f"\\SetWatermarkText{{{_latex_escape(watermark_text)}}}\n")
            f.write("\\SetWatermarkScale{0.25}\n")
            f.write("\\SetWatermarkColor[gray]{0.88}\n")
        command.extend(
            [
                "--pdf-engine=xelatex",
                "--include-in-header",
                header_path,
                "-V",
                "geometry:margin=1in",
            ]
        )
    else:
        command.extend(["-M", f"title={title}"])

    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as exc:
        shutil.rmtree(tmpdir, ignore_errors=True)
        detail = exc.stderr.strip() or "Pandoc conversion failed."
        logger.error("Pandoc conversion failed. cmd=%s stderr=%s", command, detail)
        raise HTTPException(status_code=500, detail=detail)
    except Exception:
        shutil.rmtree(tmpdir, ignore_errors=True)
        logger.exception("Unexpected markdown export failure")
        raise

    media_type = (
        "application/pdf"
        if payload.format == "pdf"
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    background_tasks.add_task(_cleanup_temp_artifacts, output_path, tmpdir)
    return FileResponse(
        output_path,
        media_type=media_type,
        filename=f"{filename_base}.{output_ext}",
    )

