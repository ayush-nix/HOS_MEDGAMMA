from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN


class WatermarkManager:
    """Handles watermark text application"""

    def add_watermark_to_slide(self, slide, watermark_text: str):
        """Add watermark text to slide in multiple positions"""
        try:
            positions = [
        
                (Inches(5.2), Inches(5.6)),
            ]

            for left, top in positions:
                self._create_watermark_text(slide, watermark_text, left, top)

        except Exception as e:
            print(f"Error adding watermark to slide: {e}")

    def _create_watermark_text(self, slide, text: str, left, top):
        """Create individual watermark text element"""
        textbox = slide.shapes.add_textbox(left, top, Inches(4), Inches(1))
        textbox.rotation = -30  # Diagonal
        text_frame = textbox.text_frame
        text_frame.text = text

        paragraph = text_frame.paragraphs[0]
        paragraph.alignment = PP_ALIGN.CENTER
        paragraph.font.size = Pt(20)
        paragraph.font.bold = False
        paragraph.font.color.rgb = RGBColor(220, 220, 220)
