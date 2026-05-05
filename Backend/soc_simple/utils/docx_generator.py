"""DOCX generation utilities."""
import os
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))
from typing import List, Dict, Any
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.shared import Pt, Inches
from docx.oxml.ns import qn
from schemas.soc import SOCData, SectionContent
from config import Config


def _render_point(doc: Document, point: Dict[str, Any], indent_level: int = 0):
    """Recursively render a point and its subpoints to DOCX."""
    # Create paragraph for this point
    para = doc.add_paragraph()
    para.paragraph_format.space_before = Pt(0)
    para.paragraph_format.space_after = Pt(12)
    para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    para.paragraph_format.line_spacing = Pt(12)
    
    # Set left indentation based on depth
    indent_inches = indent_level * 0.5
    para.paragraph_format.left_indent = Inches(indent_inches)
    
    # Add the numbered point with text (with tab after numbering)
    # Only add period for main points (no decimal in number), not for subpoints
    number = str(point['number'])
    if '.' in number:
        # Subpoint like "1.1" or "2.2.4" - no trailing period
        full_text = f"{number}\t{point['text']}"
    else:
        # Main point like "1" or "2" - add trailing period
        full_text = f"{number}.\t{point['text']}"
    
    run = para.add_run(full_text)
    run.font.size = Pt(12)
    
    # Recursively render subpoints
    if point.get('subpoints'):
        for subpoint in point['subpoints']:
            _render_point(doc, subpoint, indent_level + 1)


def _render_section_content(doc: Document, section_content: Dict[str, Any], section_title: str = None, is_first: bool = False):
    """Render section content with nested points structure."""
    if not section_content or 'points' not in section_content:
        return
    
    # Add section title if provided
    if section_title:
        title_para = doc.add_paragraph()
        title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
        # First section has 0pt space_before (only title's space_after applies)
        # Subsequent sections have 12pt space_before for separation
        title_para.paragraph_format.space_before = Pt(0) if is_first else Pt(12)
        title_para.paragraph_format.space_after = Pt(12)
        title_para.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
        title_para.paragraph_format.line_spacing = Pt(14)
        
        title_run = title_para.add_run(section_title)
        title_run.bold = True
        title_run.font.size = Pt(12)
    
    # Render all points recursively
    for point in section_content['points']:
        _render_point(doc, point, indent_level=0)


def _new_soc_doc() -> Document:
    """Create a new SOC document with proper formatting."""
    doc = Document()
    section = doc.sections[0]

    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.5)
    section.top_margin = Inches(0.5)
    section.bottom_margin = Inches(0.5)

    style = doc.styles["Normal"]
    style.font.name = "Arial"
    style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
    style.font.size = Pt(12)

    return doc


def build_soc_doc(data: SOCData) -> str:
    """Builds the SOC .docx file with nested structure."""
    doc = _new_soc_doc()
    
    # Document title
    title = data.title or "STATEMENT OF CASE"
    if title.endswith('.'):
        title = title[:-1]
    
    title_para = doc.add_paragraph()
    title_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title_para.paragraph_format.space_after = Pt(12)
    title_run = title_para.add_run(title.upper())
    title_run.bold = True
    title_run.font.size = Pt(12)

    # Add sections with nested structure
    sections = [
        ("INTRODUCTION", data.introduction_content),
        ("PROPOSAL", data.proposal_content),
        ("JUSTIFICATION", data.justification_content),
        ("FINANCIAL EFFECT", data.financial_content),
        ("SUMMARY", data.summary_content),
    ]
    
    is_first_section = True
    for section_title, content in sections:
        if content:
            # Convert SectionContent to dict if it's a Pydantic model
            content_dict = content.dict() if hasattr(content, 'dict') else content
            _render_section_content(doc, content_dict, section_title, is_first=is_first_section)
            is_first_section = False

    # Add station and date
    station_para = doc.add_paragraph()
    station_para.paragraph_format.space_before = Pt(60)
    station_para.paragraph_format.space_after = Pt(12)
    station_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    station_run = station_para.add_run("Station: New Delhi")
    station_run.font.size = Pt(12)

    current_date = datetime.now(IST).strftime("%d %b %Y")
    date_para = doc.add_paragraph()
    date_para.paragraph_format.space_before = Pt(0)
    date_para.paragraph_format.space_after = Pt(0)
    date_para.alignment = WD_ALIGN_PARAGRAPH.LEFT
    date_run = date_para.add_run(f"Dated: {current_date}")
    date_run.font.size = Pt(12)

    # Save the document
    os.makedirs(Config.SAVE_FOLDER, exist_ok=True)
    out_path = os.path.join(
        Config.SAVE_FOLDER, f"SOC_{datetime.now(IST).strftime('%Y%m%d_%H%M%S')}.docx"
    )
    doc.save(out_path)
    return out_path

