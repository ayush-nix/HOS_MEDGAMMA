from __future__ import annotations

import tempfile
from datetime import datetime, timezone, timedelta

import fitz


IST = timezone(timedelta(hours=5, minutes=30))


def resolve_client_ip(request, payload_ip: str | None = None) -> str:
    if payload_ip:
        return payload_ip
    forwarded_for = request.headers.get("x-forwarded-for") if request else None
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    real_ip = request.headers.get("x-real-ip") if request else None
    if real_ip:
        return real_ip.strip()
    if request and request.client:
        return request.client.host
    return "unknown"


def build_ip_watermark_text(source_ip: str) -> str:
    now = datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")
    return f"{now} | {source_ip}"


def watermark_pdf_bytes(pdf_bytes: bytes, watermark_text: str) -> bytes:
    with fitz.open(stream=pdf_bytes, filetype="pdf") as doc:
        _apply_watermark(doc, watermark_text)
        return doc.tobytes()


def watermark_pdf_to_temp_copy(input_path: str, watermark_text: str) -> str:
    temp = tempfile.NamedTemporaryFile(prefix="wm_", suffix=".pdf", delete=False)
    temp_path = temp.name
    temp.close()
    with fitz.open(input_path) as doc:
        _apply_watermark(doc, watermark_text)
        doc.save(temp_path, garbage=3, deflate=True)
    return temp_path


def _apply_watermark(doc: fitz.Document, watermark_text: str) -> None:
    for page in doc:
        rect = page.rect
        fontsize = max(18, rect.width / 22)
        center = fitz.Point(rect.width / 2, rect.height / 2)
        text_width = len(watermark_text) * fontsize * 0.45
        start = fitz.Point(center.x - text_width / 2, center.y + fontsize / 2)
        page.insert_text(
            start,
            watermark_text,
            fontsize=fontsize,
            fontname="helv",
            color=(0.6, 0.6, 0.6),
            fill_opacity=0.28,
            morph=(center, fitz.Matrix(45)),
            overlay=True,
        )
