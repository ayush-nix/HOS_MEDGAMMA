import os
import shutil
import subprocess
import tempfile
import logging
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel

from api.v1.auth.dependencies import get_current_active_user
from api.v1.auth.models import User
from api.v1.utils.logging_helper import track_service_utilization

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

    now = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    source_ip = _resolve_source_ip(request, payload.source_ip)
    watermark_text = f"{now} | {source_ip}"
    title = payload.title.strip() or "Export"
    title = title.replace("\n", " ").replace("\r", " ")
    filename_base = _safe_filename(title)

    tmpdir = tempfile.mkdtemp(prefix=f"md_export_{current_user.id}_")
    input_path = os.path.join(tmpdir, "input.md")
    header_path = os.path.join(tmpdir, "header.tex")
    lua_filter_path = os.path.join(tmpdir, "table_fit.lua")
    output_ext = "pdf" if payload.format == "pdf" else "docx"
    output_path = os.path.join(tmpdir, f"{filename_base}.{output_ext}")

    metadata_block = (
        f"**Generated:** {now}\n\n"
        f"**Source IP:** {source_ip}\n\n"
        "---\n\n"
    )
    with open(input_path, "w", encoding="utf-8") as f:
        f.write(metadata_block + payload.markdown.strip() + "\n")

    # Lua filter: distribute table column widths equally so text wraps
    with open(lua_filter_path, "w", encoding="utf-8") as f:
        f.write(
            'function Table(tbl)\n'
            '  local ncols = #tbl.colspecs\n'
            '  if ncols > 0 then\n'
            '    local w = 1.0 / ncols\n'
            '    for i, cs in ipairs(tbl.colspecs) do\n'
            '      tbl.colspecs[i] = {cs[1], w}\n'
            '    end\n'
            '  end\n'
            '  return tbl\n'
            'end\n'
        )

    command = [pandoc_path, input_path, "-f", "gfm", "-o", output_path, "--standalone",
               "--lua-filter", lua_filter_path]

    if payload.format == "pdf":
        with open(header_path, "w", encoding="utf-8") as f:
            f.write(r"""
% --- Watermark ---
\usepackage{draftwatermark}
""")
            f.write(f"\\SetWatermarkText{{{_latex_escape(watermark_text)}}}\n")
            f.write(r"""
\SetWatermarkScale{0.22}
\SetWatermarkColor[gray]{0.90}

% --- Typography & spacing ---
\usepackage{setspace}
\setstretch{1.15}
\setlength{\parskip}{6pt}
\setlength{\parindent}{0pt}

% --- Colors ---
\usepackage{xcolor}
\definecolor{primaryblue}{HTML}{1A365D}
\definecolor{accentgray}{HTML}{4A5568}
\definecolor{lightgray}{HTML}{EDF2F7}
\definecolor{rulecolor}{HTML}{CBD5E0}
\definecolor{sourcegreen}{HTML}{276749}

% --- Headers styling ---
\usepackage{titlesec}
\titleformat{\section}
  {\LARGE\bfseries\color{primaryblue}}{\thesection}{0.5em}{}
  [\vspace{-4pt}{\color{rulecolor}\rule{\textwidth}{1pt}}]
\titleformat{\subsection}
  {\Large\bfseries\color{primaryblue}}{\thesubsection}{0.5em}{}
\titleformat{\subsubsection}
  {\large\bfseries\color{accentgray}}{\thesubsubsection}{0.5em}{}

\titlespacing*{\section}{0pt}{14pt}{6pt}
\titlespacing*{\subsection}{0pt}{10pt}{4pt}
\titlespacing*{\subsubsection}{0pt}{8pt}{4pt}

% --- Horizontal rules ---
\usepackage{booktabs}
\let\oldtoprule\toprule
\renewcommand{\toprule}{\oldtoprule[1pt]}

% --- Better tables (auto-fit to page width) ---
\usepackage{array}
\usepackage{longtable}
\usepackage{tabularx}
\usepackage{etoolbox}
\renewcommand{\arraystretch}{1.4}

% Shrink table font & allow text wrapping so wide tables fit within margins
\AtBeginEnvironment{longtable}{%
  \small%
  \setlength{\LTleft}{0pt}%
  \setlength{\LTright}{0pt}%
}

% --- Header & footer ---
\usepackage{fancyhdr}
\pagestyle{fancy}
\fancyhf{}
\renewcommand{\headrulewidth}{0.4pt}
\renewcommand{\footrulewidth}{0.4pt}
\fancyhead[L]{\small\color{accentgray}\textit{""" + _latex_escape(title) + r"""}}
\fancyhead[R]{\small\color{accentgray}""" + _latex_escape(now) + r"""}
\fancyfoot[C]{\small\color{accentgray}Page \thepage}

% --- Blockquote styling (for metadata block) ---
\usepackage{mdframed}
\let\oldquote\quote
\let\endoldquote\endquote
\renewenvironment{quote}{%
  \begin{mdframed}[
    backgroundcolor=lightgray,
    linecolor=rulecolor,
    linewidth=1pt,
    leftline=true,
    rightline=false,
    topline=false,
    bottomline=false,
    innerleftmargin=10pt,
    innerrightmargin=10pt,
    innertopmargin=6pt,
    innerbottommargin=6pt,
    skipabove=8pt,
    skipbelow=8pt
  ]
}{\end{mdframed}}
""")
        command.extend(
            [
                "--pdf-engine=xelatex",
                "--include-in-header",
                header_path,
                "-V", "geometry:margin=0.9in",
                "-V", "fontsize=11pt",
                "-V", "linkcolor=primaryblue",
                "-V", "urlcolor=primaryblue",
            ]
        )
    else:
        command.extend(["-M", f"title={title}"])

    async with track_service_utilization(
        service_name="markdown_export",
        user_id=str(current_user.id),
        request_data={"title": payload.title, "format": payload.format},
        background_tasks=background_tasks
    ) as tracker:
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
        tracker.set_response({"status": "success", "file": f"{filename_base}.{output_ext}"})
        return FileResponse(
            output_path,
            media_type=media_type,
            filename=f"{filename_base}.{output_ext}",
        )

