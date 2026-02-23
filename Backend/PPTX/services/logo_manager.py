import tempfile
from typing import Tuple
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from fastapi import UploadFile
from models.models import LogoSettings, LogoPosition1, LogoPosition2
from PIL import Image, ImageDraw
import os


class LogoManager:
    """Handles logo processing and placement"""

    def __init__(self):
        self.slide_width = 13.33  # Standard slide width in inches
        self.slide_height = 7.5  # Standard slide height in inches

    def should_apply_logo_to_slide(
        self, slide_number: int, logo_settings: LogoSettings
    ) -> bool:
        """Check if logo should be applied to specific slide"""
        return logo_settings.apply_to_all_slides

    def add_logo_to_slide(
        self,
        slide,
        logo: UploadFile,
        position: LogoPosition1,
        first_slide: bool = False,
        last_slide: bool = False,
    ):
        """Add logo to slide with first-slide special case"""
        try:
            # First slide special case - use mid_left
            if first_slide or last_slide:
                self._add_positioned_logo(slide, logo, LogoPosition1.mid_left)
                return
            if position == LogoPosition1.CENTER:
                self._add_watermark_logo(slide, logo)
            elif position == LogoPosition1.TOP_LEFT:
                self._add_positioned_logo(slide, logo, position)
            elif position == LogoPosition1.CENTER_LEFT:
                self._add_watermark_logo(slide, logo)
                self._add_positioned_logo(slide, logo, LogoPosition1.TOP_LEFT)
            else:
                self._add_positioned_logo(slide, logo, position)
        except Exception as e:
            print(f"Error adding logo to slide: {e}")
            self._add_logo_placeholder(slide, position)

    def add_logo2_to_slide(
        self,
        slide,
        logo: UploadFile,
        position: LogoPosition2,
        first_slide=False,
        last_slide: bool = False,
    ):
        """Add logo2 with last-slide special case"""
        try:
            # Last slide special case - use mid_right
            if last_slide or first_slide:
                self._add_positioned_logo2(slide, logo, LogoPosition2.mid_right)
                return

            self._add_positioned_logo2(slide, logo, position)
        except Exception as e:
            print(f"Error adding logo2 to slide: {e}")
            self._add_logo2_placeholder(slide, position)

    def _add_watermark_logo(self, slide, logo: UploadFile):
        """Add large semi-transparent logo as watermark"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as temp_file:
            logo.file.seek(0)
            image = Image.open(logo.file).convert("RGBA")

            watermark_size = 500
            width, height = image.size
            scale = watermark_size / max(width, height)
            image = image.resize((int(width * scale), int(height * scale)))

            alpha = image.split()[3].point(lambda p: int(p * 0.15))
            image.putalpha(alpha)
            image.save(temp_file.name, format="PNG")

            img_width = Inches(image.width / 96)
            img_height = Inches(image.height / 96)
            left = (Inches(self.slide_width) - img_width) / 2
            top = (Inches(self.slide_height) - img_height) / 2

            logo_shape = slide.shapes.add_picture(
                temp_file.name, left, top, width=img_width, height=img_height
            )

            # Send to back
            slide.shapes._spTree.remove(logo_shape.element)
            slide.shapes._spTree.insert(2, logo_shape.element)
            os.unlink(temp_file.name)

    def _add_positioned_logo(self, slide, logo: UploadFile, position: LogoPosition1):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as temp_file:
            logo.file.seek(0)
            image = Image.open(logo.file).convert("RGBA")

            # Save the original image without cropping
            image.save(temp_file.name, format="PNG")

            # Logo size (square)
            hight = Inches(0.8)
            width = Inches(1.1)
            left, top = self._get_logo_position(position, 0.8, 1.8)

            logo_shape = slide.shapes.add_picture(
                temp_file.name, Inches(left), Inches(top), width, hight
            )
            # Bring logo to front
            logo_shape.element.getparent().remove(logo_shape.element)
            slide.shapes._spTree.append(logo_shape.element)

            os.unlink(temp_file.name)

    def _add_positioned_logo2(self, slide, logo: UploadFile, position: LogoPosition2):
        """Add circular logo2 at specified position"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as temp_file:
            logo.file.seek(0)
            image = Image.open(logo.file).convert("RGBA")

            # Create circular mask
            size = min(image.size)
            mask = Image.new("L", (size, size), 0)
            draw = ImageDraw.Draw(mask)
            draw.ellipse((0, 0, size, size), fill=255)

            # Apply circular crop
            cropped = image.crop((0, 0, size, size))
            circular = Image.new("RGBA", (size, size))
            circular.paste(cropped, (0, 0), mask=mask)
            circular.save(temp_file.name, format="PNG")

            logo_diameter = Inches(0.8)
            left, top = self._get_logo2_position(position, 0.8, 1.8)

            logo_shape = slide.shapes.add_picture(
                temp_file.name,
                Inches(left),
                Inches(top),
                logo_diameter,
                logo_diameter,
            )
            # Bring to front
            logo_shape.element.getparent().remove(logo_shape.element)
            slide.shapes._spTree.append(logo_shape.element)

            os.unlink(temp_file.name)

    def _add_logo_placeholder(self, slide, position: LogoPosition1):
        left, top = self._get_logo_position(position, 0.8, 0.8)
        self._create_logo_placeholder(slide, Inches(left), Inches(top))

    def _add_logo2_placeholder(self, slide, position: LogoPosition2):
        left, top = self._get_logo2_position(position, 0.8, 0.8)
        self._create_logo_placeholder(slide, Inches(left), Inches(top))

    def _create_logo_placeholder(self, slide, left, top):
        diameter = Inches(0.8)
        shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, left, top, diameter, diameter)
        shape.fill.solid()
        shape.fill.fore_color.rgb = RGBColor(200, 200, 200)
        shape.line.color.rgb = RGBColor(150, 150, 150)
        text_frame = shape.text_frame
        text_frame.text = "LOGO"
        text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
        text_frame.paragraphs[0].font.size = Pt(8)
        text_frame.vertical_anchor = MSO_ANCHOR.MIDDLE

    def _get_logo_position(
        self, position: LogoPosition1, width: float, height: float
    ) -> Tuple[float, float]:
        margin = 0.15
        position_map = {
            LogoPosition1.TOP_LEFT: (margin, margin),
            LogoPosition1.CENTER_LEFT: (margin, self.slide_height - height - margin),
            LogoPosition1.CENTER: (
                (self.slide_width - width) / 2,
                (self.slide_height - height) / 2 + 1.5,
            ),
            LogoPosition1.mid_left: (margin, (self.slide_height - height) / 2 - 0.75),
        }
        return position_map.get(position, (margin, margin))

    def _get_logo2_position(
        self, position: LogoPosition2, width: float, height: float
    ) -> Tuple[float, float]:
        margin = 0.15
        position_map = {
            LogoPosition2.TOP_RIGHT: (self.slide_width - width - margin, margin),
            LogoPosition2.mid_right: (
                self.slide_width - width - margin,
                (self.slide_height - height) / 2 - 0.75,
            ),
        }
        return position_map.get(position, (self.slide_width - width - margin, margin))
