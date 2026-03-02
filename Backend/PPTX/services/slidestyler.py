from typing import Dict, Any
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from models.models import TemplateType


class SlideStyler:
    """Handles all slide styling and theme application"""

    def __init__(self):
        self.theme_configs = {
            # Original Templates (Light Themes)
            TemplateType.TEMPLATE_1: {
                "background_color": RGBColor(249, 249, 249),
                "text_color": RGBColor(0, 0, 0),
                "title_text_color": RGBColor(225, 225, 84),  # Yellow
                "title_bg_color":RGBColor(190, 0, 0),  #(176, 35, 23),  # Red
                "accent_color": RGBColor(225, 0, 0),
                "font_name": "Calibri",
                "is_dark": False,
            },
            TemplateType.TEMPLATE_2: {
                "background_color": RGBColor(255, 251, 234),
                "text_color": RGBColor(75, 54, 33),
                "title_text_color": RGBColor(
                    255, 255, 255
                ),  # White (contrast on orange-brown)
                "title_bg_color": RGBColor(210, 105, 30),
                "accent_color": RGBColor(210, 105, 30),
                "font_name": "Georgia",
                "is_dark": False,
            },
            TemplateType.TEMPLATE_3: {
                "background_color": RGBColor(230, 255, 245),
                "text_color": RGBColor(0, 0, 0),
                "title_text_color": RGBColor(0, 0, 0),  # Black (on mint bg)
                "title_bg_color": RGBColor(178, 240, 220),
                "accent_color": RGBColor(0, 150, 136),
                "font_name": "Segoe UI",
                "is_dark": False,
            },
            # Military Themed Templates
            TemplateType.TEMPLATE_4: {
                "background_color": RGBColor(69, 79, 43),
                "text_color": RGBColor(224, 223, 213),
                "title_text_color": RGBColor(
                    224, 223, 213
                ),  # Light Sand (same as text)
                "title_bg_color": RGBColor(85, 107, 47),
                "accent_color": RGBColor(139, 154, 73),
                "font_name": "Calibri",
                "is_dark": True,
            },
            TemplateType.TEMPLATE_5: {
                "background_color": RGBColor(194, 178, 128),
                "text_color": RGBColor(49, 44, 32),
                "title_text_color": RGBColor(
                    255, 255, 255
                ),  # White (contrast on brown)
                "title_bg_color": RGBColor(140, 120, 83),
                "accent_color": RGBColor(112, 96, 59),
                "font_name": "Georgia",
                "is_dark": False,
            },
            TemplateType.TEMPLATE_6: {
                "background_color": RGBColor(34, 49, 26),
                "text_color": RGBColor(211, 215, 199),
                "title_text_color": RGBColor(211, 215, 199),  # Pale Green
                "title_bg_color": RGBColor(60, 90, 41),
                "accent_color": RGBColor(90, 130, 58),
                "font_name": "Segoe UI",
                "is_dark": True,
            },
            # Dark Professional Templates
            TemplateType.TEMPLATE_7: {
                "background_color": RGBColor(27, 31, 59),
                "text_color": RGBColor(255, 255, 255),
                "title_text_color": RGBColor(255, 255, 255),  # White
                "title_bg_color": RGBColor(59, 76, 138),
                "accent_color": RGBColor(0, 255, 255),
                "font_name": "Calibri Light",
                "is_dark": True,
            },
            TemplateType.TEMPLATE_8: {
                "background_color": RGBColor(46, 46, 46),
                "text_color": RGBColor(255, 255, 255),
                "title_text_color": RGBColor(0, 0, 0),  # Black (on bright orange)
                "title_bg_color": RGBColor(255, 140, 0),
                "accent_color": RGBColor(255, 165, 0),
                "font_name": "Calibri",
                "is_dark": True,
            },
            # New Stylish Templates
            TemplateType.TEMPLATE_9: {
                "background_color": RGBColor(25, 25, 40),
                "text_color": RGBColor(255, 255, 255),
                "title_text_color": RGBColor(255, 255, 255),  # White
                "title_bg_color": RGBColor(147, 51, 234),
                "accent_color": RGBColor(168, 85, 247),
                "font_name": "Segoe UI",
                "is_dark": True,
            },
            TemplateType.TEMPLATE_10: {
                "background_color": RGBColor(255, 237, 213),
                "text_color": RGBColor(51, 65, 85),
                "title_text_color": RGBColor(255, 255, 255),  # White
                "title_bg_color": RGBColor(251, 146, 60),
                "accent_color": RGBColor(239, 68, 68),
                "font_name": "Segoe UI",
                "is_dark": False,
            },
        }

        self.slide_width = 13.33  #
        self.slide_height = 7.5

    def get_theme_config(self, template_type: TemplateType) -> Dict[str, Any]:
        """Get theme configuration for a template type"""
        return self.theme_configs.get(
            template_type, self.theme_configs[TemplateType.TEMPLATE_1]
        )

    def apply_slide_styling(self, slide, template_type: TemplateType):
        """Apply template-specific styling to slide"""
        theme = self.get_theme_config(template_type)

        # Apply background
        slide.background.fill.solid()
        slide.background.fill.fore_color.rgb = theme["background_color"]

        # Style all text shapes
        # self._style_text_shapes(slide, theme)

        # Apply template-specific decorations
        if template_type == TemplateType.TEMPLATE_1:
            self._apply_template_1_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_2:
            self._apply_template_2_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_3:
            self._apply_template_3_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_4:
            self._apply_template_4_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_5:
            self._apply_template_5_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_6:
            self._apply_template_6_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_7:
            self._apply_template_7_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_8:
            self._apply_template_8_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_9:
            self._apply_template_9_decorations(slide, theme)
        elif template_type == TemplateType.TEMPLATE_10:
            self._apply_template_10_decorations(slide, theme)

    def _style_text_shapes(self, slide, theme: Dict[str, Any]):
        """Apply text styling to all text shapes in slide (robust)"""
        for shape in slide.shapes:
            if hasattr(shape, "text_frame") and shape.text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        # Set font name always
                        if not getattr(run.font, "name", None):
                            run.font.name = theme["font_name"]

                        # Don't override if the color is already yellow (for title)
                        current_color = getattr(run.font.color, "rgb", None)
                        if current_color not in [RGBColor(225, 225, 0)]:
                            try:
                                run.font.color.rgb = theme["text_color"]
                            except Exception:
                                pass  # Safe fallback

    def _apply_template_1_decorations(self, slide, theme):
        """Clean Professional Light: Subtle Border + Blue Title"""
        # Add thin border
        # border = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0.05), Inches(0.05), Inches(13.23), Inches(7.4)
        # )
        # border.fill.background()
        # border.line.color.rgb = RGBColor(220, 220, 220)
        # border.line.width = Pt(0.5)

        # # Add bottom accent stripe
        # accent = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0), Inches(7.3), Inches(13.33), Inches(0.1)
        # )
        # accent.fill.solid()
        # accent.fill.fore_color.rgb = theme["accent_color"]
        # accent.line.fill.background()
        pass

    def _apply_template_2_decorations(self, slide, theme):
        """Warm Corporate: Beige Base + Side Accent"""
        # Add vertical accent strip on left
        # accent = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.3), Inches(7.5)
        # )
        # accent.fill.solid()
        # accent.fill.fore_color.rgb = theme["accent_color"]
        # accent.line.fill.background()
        pass

    def _apply_template_3_decorations(self, slide, theme):
        """Fresh Mint: Mint Tone + Top Line"""
        # Add top accent line
        # accent = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.33), Inches(0.1)
        # )
        # accent.fill.solid()
        # accent.fill.fore_color.rgb = theme["accent_color"]
        # accent.line.fill.background()

        # # Add soft bottom shadow
        # shadow = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0.5), Inches(7.4), Inches(12.33), Inches(0.05)
        # )
        # shadow.fill.solid()
        # shadow.fill.fore_color.rgb = RGBColor(200, 200, 200)
        # shadow.line.fill.background()
        pass

    def _apply_template_4_decorations(self, slide, theme):
        """Army Camouflage: Military Style Border"""
        # Add thick military-style border
        # border = slide.shapes.add_shape(
        #     MSO_SHAPE.RECTANGLE, Inches(0.1), Inches(0.1), Inches(13.13), Inches(7.3)
        # )
        # border.fill.background()
        # border.line.color.rgb = theme["accent_color"]
        # border.line.width = Pt(2)

        # # Add corner accents
        # for corner in [(0.2, 0.2), (12.8, 0.2), (0.2, 7.0), (12.8, 7.0)]:
        #     corner_accent = slide.shapes.add_shape(
        #         MSO_SHAPE.RECTANGLE,
        #         Inches(corner[0]),
        #         Inches(corner[1]),
        #         Inches(0.3),
        #         Inches(0.3),
        #     )
        #     corner_accent.fill.solid()
        #     corner_accent.fill.fore_color.rgb = theme["accent_color"]
        #     corner_accent.line.fill.background()
        pass

    def _apply_template_5_decorations(self, slide, theme):
        """Desert Tactical: Sand Dune Effect"""
        # Add multiple horizontal layers for desert effect
        layers = [
            (Inches(0), Inches(6.8), Inches(13.33), Inches(0.2)),
            (Inches(0), Inches(7.0), Inches(13.33), Inches(0.15)),
            (Inches(0), Inches(7.15), Inches(13.33), Inches(0.1)),
        ]

        for i, (left, top, width, height) in enumerate(layers):
            layer = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, left, top, width, height
            )
            layer.fill.solid()
            # Gradient effect with different shades
            shade_adjust = 20 * i
            accent_r, accent_g, accent_b = theme["accent_color"]
            layer.fill.fore_color.rgb = RGBColor(
                max(accent_r - shade_adjust, 0),
                max(accent_g - shade_adjust, 0),
                max(accent_b - shade_adjust, 0),
            )
            layer.line.fill.background()

    def _apply_template_6_decorations(self, slide, theme):
        """Jungle Patrol: Nature-Inspired Elements"""
        # Add organic-shaped accents
        # Top accent bar with slight curve effect
        accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.33), Inches(0.15)
        )
        accent.fill.solid()
        accent.fill.fore_color.rgb = theme["accent_color"]
        accent.line.fill.background()

        # Side nature accent
        side_accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0.15), Inches(0.2), Inches(7.2)
        )
        side_accent.fill.solid()
        side_accent.fill.fore_color.rgb = theme["title_bg_color"]
        side_accent.line.fill.background()

    def _apply_template_7_decorations(self, slide, theme):
        """Midnight Professional: Subtle Modern Lines"""
        # Add subtle border
        border = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.05), Inches(0.05), Inches(13.23), Inches(7.4)
        )
        border.fill.background()
        border.line.color.rgb = RGBColor(100, 100, 100)
        border.line.width = Pt(0.5)

        # Add cyan underline accent
        accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(4), Inches(1.5), Inches(5.33), Inches(0.05)
        )
        accent.fill.solid()
        accent.fill.fore_color.rgb = theme["accent_color"]
        accent.line.fill.background()

    def _apply_template_8_decorations(self, slide, theme):
        """Charcoal Orange: Bold Modern Style"""
        # Add bottom accent stripe
        accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(7.2), Inches(13.33), Inches(0.15)
        )
        accent.fill.solid()
        accent.fill.fore_color.rgb = theme["accent_color"]
        accent.line.fill.background()

        # Add side accent
        side_accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(12.9), Inches(0), Inches(0.15), Inches(7.2)
        )
        side_accent.fill.solid()
        side_accent.fill.fore_color.rgb = theme["title_bg_color"]
        side_accent.line.fill.background()

    def _apply_template_9_decorations(self, slide, theme):
        """Royal Purple Elegance: Luxury Modern Design"""
        # Add elegant frame
        frame = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0.2), Inches(0.2), Inches(12.93), Inches(7.1)
        )
        frame.fill.background()
        frame.line.color.rgb = theme["accent_color"]
        frame.line.width = Pt(1.5)

        # Add corner decorative elements
        for corner in [(0.5, 0.5), (12.3, 0.5), (0.5, 6.5), (12.3, 6.5)]:
            decoration = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                Inches(corner[0]),
                Inches(corner[1]),
                Inches(0.15),
                Inches(0.15),
            )
            decoration.fill.solid()
            decoration.fill.fore_color.rgb = theme["accent_color"]
            decoration.line.fill.background()

        # Add bottom gradient bar
        gradient_bar = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(2), Inches(7.0), Inches(9.33), Inches(0.1)
        )
        gradient_bar.fill.solid()
        gradient_bar.fill.fore_color.rgb = theme["title_bg_color"]
        gradient_bar.line.fill.background()

    def _apply_template_10_decorations(self, slide, theme):
        """Sunset Gradient Style: Warm Modern Design"""
        # Add top gradient accent
        top_accent = slide.shapes.add_shape(
            MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.33), Inches(0.2)
        )
        top_accent.fill.solid()
        top_accent.fill.fore_color.rgb = theme["accent_color"]
        top_accent.line.fill.background()

        # Add multiple layered bottom accents for sunset effect
        bottom_layers = [
            (Inches(0), Inches(7.0), Inches(13.33), Inches(0.15)),
            (Inches(0), Inches(7.15), Inches(13.33), Inches(0.1)),
            (Inches(0), Inches(7.25), Inches(13.33), Inches(0.08)),
        ]

        colors = [theme["accent_color"], theme["title_bg_color"]]
        for i, (left, top, width, height) in enumerate(bottom_layers):
            layer = slide.shapes.add_shape(
                MSO_SHAPE.RECTANGLE, left, top, width, height
            )
            layer.fill.solid()
            layer.fill.fore_color.rgb = colors[i % len(colors)]
            layer.line.fill.background()
