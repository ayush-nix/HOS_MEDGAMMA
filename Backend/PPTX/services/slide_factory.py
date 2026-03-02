from typing import Dict, Any, List
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from models.models import TemplateType
from .slidestyler import SlideStyler
from pptx.enum.text import PP_ALIGN
from pptx.enum.text import MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.dml.color import RGBColor


class SlideFactory:
    """Factory for creating different types of slides"""

    def __init__(self, slide_styler: SlideStyler):
        self.slide_styler = slide_styler

    def create_slide(
        self, prs: Presentation, slide_data: Dict[str, Any], template_type: TemplateType
    ):
        """Create a slide based on its type"""
        slide_type = slide_data.get("type", "content")

        slide_creators = {
            "title": self._create_title_slide,
            "bullet-points": self._create_bullet_slide,
            "table": self._create_table_slide,
            "content": self._create_content_slide,
        }

        creator = slide_creators.get(slide_type, self._create_content_slide)
        slide = creator(prs, slide_data, template_type)
        self.slide_styler.apply_slide_styling(slide, template_type)
        return slide

    def _clear_slide_placeholders(self, slide):
        """Remove all placeholders from a slide"""
        shapes_to_remove = [shape for shape in slide.shapes if shape.is_placeholder]
        for shape in shapes_to_remove:
            slide.shapes._spTree.remove(shape._element)

    def _create_title_slide(
        self, prs: Presentation, slide_data: Dict[str, Any], template_type: TemplateType
    ):
        """Create a title slide using the first layout if available, else blank"""
        slide_layout = (
            prs.slide_layouts[0] if len(prs.slide_layouts) > 0 else prs.slide_layouts[6]
        )
        slide = prs.slides.add_slide(slide_layout)
        self._clear_slide_placeholders(slide)

        theme = self.slide_styler.get_theme_config(template_type)
        slide_width = prs.slide_width

        # Add main title - centered with dynamic height
        title_width = slide_width
        title_left = Inches(0)
        title_top = Inches(3)  # Start from vertical center
        initial_height = Inches(1)

        title_shape = slide.shapes.add_textbox(
            title_left, title_top, title_width, initial_height
        )
        title_shape.line.fill.background()  # remove border
        title_frame = title_shape.text_frame
        title_frame.clear()
        title_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
        title_frame.word_wrap = True

        # Add padding to textbox
        title_frame.margin_top = Inches(0.3)
        title_frame.margin_bottom = Inches(0.3)
        title_frame.margin_left = Inches(0.5)
        title_frame.margin_right = Inches(0.5)

        p = title_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = slide_data.get("title", "").upper()
        run.font.size = Pt(35)
        run.font.bold = True
        run.font.color.rgb = theme["title_text_color"]

        # Apply background fill
        title_shape.fill.solid()
        title_shape.fill.fore_color.rgb = theme["title_bg_color"]

        if slide_data.get("subtitle"):
            subtitle_top = title_top + initial_height + Inches(0.5)
            subtitle_shape = slide.shapes.add_textbox(
                title_left, subtitle_top, title_width, Inches(1.5)
            )
            subtitle_shape.line.fill.background()  # no border
            subtitle_frame = subtitle_shape.text_frame
            subtitle_frame.clear()
            subtitle_frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            subtitle_frame.word_wrap = True

            # Add padding to subtitle
            subtitle_frame.margin_top = Inches(0.2)
            subtitle_frame.margin_bottom = Inches(0.2)
            subtitle_frame.margin_left = Inches(0.5)
            subtitle_frame.margin_right = Inches(0.5)

            p = subtitle_frame.paragraphs[0]
            p.alignment = PP_ALIGN.CENTER
            run = p.add_run()
            run.text = slide_data.get("subtitle", "").upper()
            run.font.size = Pt(28)
            run.font.color.rgb = (
                RGBColor(220, 220, 220) if theme["is_dark"] else RGBColor(100, 100, 100)
            )

        return slide

    def _create_bullet_slide(
        self, prs: Presentation, slide_data: Dict[str, Any], template_type: TemplateType
    ):
        """Create a bullet point slide with minimal margins and colorful bullets"""
        slide_layout = (
            prs.slide_layouts[1] if len(prs.slide_layouts) > 1 else prs.slide_layouts[6]
        )
        slide = prs.slides.add_slide(slide_layout)
        self._clear_slide_placeholders(slide)

        theme = self.slide_styler.get_theme_config(template_type)

        self._add_slide_title(
            slide, slide_data.get("title", "").upper(), prs.slide_width, theme
        )

        # Bullet content area with minimal margin
        content_shape = slide.shapes.add_textbox(
            Inches(0.3),  # left margin
            Inches(1.5),  # top margin (enough room for title)
            prs.slide_width - Inches(0.6),  # width
            prs.slide_height - Inches(2.0),  # height: minimal bottom space
        )
        content_shape.line.fill.background()  # no border
        text_frame = content_shape.text_frame
        text_frame.word_wrap = True
        text_frame.clear()

        # Minimize internal textbox margins
        text_frame.margin_top = Inches(0.15)
        text_frame.margin_bottom = Inches(0.15)
        text_frame.margin_left = Inches(0.1)
        text_frame.margin_right = Inches(0.1)

        # Define bullet colors (cycle) - more vibrant colors
        bullet_colors = [
            RGBColor(139, 0, 0),  # Bright Red
            RGBColor(0, 70, 0),  # Bright Green
            RGBColor(0, 0, 139),  # Bright Blue
            RGBColor(0, 0, 0),  # Black
        ]

        bullets = slide_data.get("bullets", [])
        for i, bullet in enumerate(bullets):
            para = text_frame.paragraphs[i] if i == 0 else text_frame.add_paragraph()
            para.level = 0
            para.space_before = Pt(10)
            para.space_after = Pt(10)
            para.line_spacing = Pt(25)

            # Create run for text - use custom attribute to preserve colors
            run = para.add_run()
            run.text = f"• {bullet.strip()}"
            run.font.size = Pt(20)
            # Store the color in a custom attribute to prevent override
            run._bullet_color = bullet_colors[i % len(bullet_colors)]
            run.font.color.rgb = run._bullet_color

        return slide

    def _create_table_slide(
        self, prs: Presentation, slide_data: Dict[str, Any], template_type: TemplateType
    ):
        """Create a table slide using the third layout if available, else blank"""
        slide_layout = (
            prs.slide_layouts[2] if len(prs.slide_layouts) > 2 else prs.slide_layouts[6]
        )
        slide = prs.slides.add_slide(slide_layout)
        self._clear_slide_placeholders(slide)

        theme = self.slide_styler.get_theme_config(template_type)
        slide_width = prs.slide_width

        title_height = self._add_slide_title(
            slide, slide_data.get("title", "").upper(), slide_width, theme
        )

        table_data = slide_data.get("table", {})
        headers = table_data.get("headers", [])
        rows_data = table_data.get("rows", [])

        if headers and rows_data:
            self._create_table(slide, headers, rows_data, title_height, theme)

        return slide

    def _create_content_slide(
        self, prs: Presentation, slide_data: Dict[str, Any], template_type: TemplateType
    ):
        """Create a general content slide using the fourth layout if available, else blank"""
        slide_layout = (
            prs.slide_layouts[3] if len(prs.slide_layouts) > 3 else prs.slide_layouts[6]
        )
        slide = prs.slides.add_slide(slide_layout)
        self._clear_slide_placeholders(slide)

        theme = self.slide_styler.get_theme_config(template_type)
        slide_width = prs.slide_width

        title_height = self._add_slide_title(
            slide, slide_data.get("title", "").upper(), slide_width, theme
        )

        # Add content
        content_top = Inches(0.5) + title_height + Inches(0.3)
        content_shape = slide.shapes.add_textbox(
            Inches(1.5), content_top, Inches(10), Inches(4.5)
        )
        content_shape.line.fill.background()  # no border
        content_frame = content_shape.text_frame
        content_frame.clear()

        p = content_frame.paragraphs[0]
        p.text = slide_data.get("content", "")
        p.font.size = Pt(18)
        p.font.color.rgb = theme["title_text_color"]

        return slide

    def _add_slide_title(
        self, slide, title_text: str, slide_width, theme: Dict[str, Any]
    ) -> Inches:
        """Add title to slide and return title height"""
        # Background box dimensions and position
        margin_side = Inches(0)
        top = Inches(0)
        height = Inches(1)
        width = slide_width
        left = margin_side

        # Add background rectangle shape (no border)
        bg_shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, left, top, width, height)
        bg_shape.fill.solid()
        bg_shape.fill.fore_color.rgb = theme["title_bg_color"]
        bg_shape.line.fill.background()  # No border

        # Add textbox on top of the rectangle for the title text (no border)
        title_shape = slide.shapes.add_textbox(left, top, width, height)
        title_shape.line.fill.background()  # no border
        title_frame = title_shape.text_frame
        title_frame.clear()
        title_frame.vertical_anchor = MSO_ANCHOR.MIDDLE

        # Padding inside textbox
        title_frame.margin_top = Inches(0.1)
        title_frame.margin_bottom = Inches(0.1)
        title_frame.margin_left = Inches(0.3)
        title_frame.margin_right = Inches(0.3)

        p = title_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        run = p.add_run()
        run.text = title_text  # Already uppercased when passed
        run.font.size = Pt(36)
        run.font.bold = True
        run.font.color.rgb = theme["title_text_color"]
        return height

    def _create_table(
        self,
        slide,
        headers: List[str],
        rows_data: List[List[str]],
        title_height: Inches,
        theme: Dict[str, Any],
    ):
        """Create and style a table with improved color contrast, harmonious color combinations, and no borders"""
        rows = len(rows_data) + 1  # +1 for headers
        cols = len(headers)

        table_top = Inches(0.5) + title_height + Inches(0.5)
        table = slide.shapes.add_table(
            rows, cols, Inches(1), table_top, Inches(11.5), Inches(4)
        ).table

        # Define table colors based on theme
        if theme["is_dark"]:
            # Dark theme colors - harmoniously darker shades for rows and clear contrast for header
            header_color = theme["title_bg_color"]
            text_color = RGBColor(255, 255, 255)  # White text for clarity on dark background

            # Extract background RGB channels safely
            bg_r, bg_g, bg_b = theme["background_color"]

            # Create two distinct darker row colors by subtracting different amounts
            row1_color = RGBColor(
                max(bg_r - 50, 0), max(bg_g - 50, 0), max(bg_b - 50, 0)
            )
            row2_color = RGBColor(
                max(bg_r - 80, 0), max(bg_g - 80, 0), max(bg_b - 80, 0)
            )
        else:
            # Light theme colors - soft contrast with gentle alternate row shading
            header_color = theme["title_bg_color"]
            text_color = RGBColor(51, 51, 51)  # Dark gray text for readability

            row1_color = RGBColor(255, 255, 255)  # White for odd rows
            row2_color = RGBColor(235, 235, 235)  # Soft light gray for even rows

        # Style headers (convert to uppercase)
        for j, header in enumerate(headers):
            cell = table.cell(0, j)
            cell.text = header.upper()  # Uppercase headers
            cell.fill.solid()
            cell.fill.fore_color.rgb = header_color

            for paragraph in cell.text_frame.paragraphs:
                paragraph.font.bold = True
                paragraph.font.size = Pt(22)
                paragraph.alignment = PP_ALIGN.CENTER
                paragraph.font.color.rgb = RGBColor(255, 255, 255) 

        # Style and populate data rows
        for i, row_data in enumerate(rows_data):
            for j, cell_data in enumerate(row_data):
                if j < cols:
                    cell = table.cell(i + 1, j)
                    cell.text = str(cell_data)

                    # Alternate row colors for better readability
                    if (i + 1) % 2 == 0:
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = row1_color
                    else:
                        cell.fill.solid()
                        cell.fill.fore_color.rgb = row2_color

                    for paragraph in cell.text_frame.paragraphs:
                        paragraph.font.size = Pt(18)
                        paragraph.font.color.rgb = text_color
                        # Add vertical padding inside cells
                        paragraph.space_before = Pt(4)
                        paragraph.space_after = Pt(4)