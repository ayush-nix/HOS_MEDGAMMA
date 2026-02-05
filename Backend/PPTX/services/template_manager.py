from pptx import Presentation
from pptx.util import Inches
from models.models import TemplateType


class TemplateManager:
    def __init__(self):
        self.templates = {
            TemplateType.TEMPLATE_1: self._create_template_1,
            TemplateType.TEMPLATE_2: self._create_template_2,
            TemplateType.TEMPLATE_3: self._create_template_3,
            TemplateType.TEMPLATE_4: self._create_template_4,
            TemplateType.TEMPLATE_5: self._create_template_5,
            TemplateType.TEMPLATE_6: self._create_template_6,
            TemplateType.TEMPLATE_7: self._create_template_7,
            TemplateType.TEMPLATE_8: self._create_template_8,
            TemplateType.TEMPLATE_9: self._create_template_9,
            TemplateType.TEMPLATE_10: self._create_template_10,
        }

    def apply_template(self, prs: Presentation, template_type: TemplateType):
        """Apply template styling to presentation"""
        template_func = self.templates.get(template_type)
        if template_func:
            template_func(prs)

    def _create_template_1(self, prs: Presentation):
        """Template 1: Title with color and logo on both sides"""
        # Set slide size
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)

        # Master slide styling would go here
        # For simplicity, we'll apply styling per slide
        pass

    def _create_template_2(self, prs: Presentation):
        """Template 2: Title with color only"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_3(self, prs: Presentation):
        """Template 3: Dark theme with logo on corners"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_4(self, prs: Presentation):
        """Template 4: Light theme with logo on corners"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_5(self, prs: Presentation):
        """Template 5: Custom template"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_6(self, prs: Presentation):
        """Template 6: Custom template with specific styling"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_7(self, prs: Presentation):
        """Template 7: Custom template with specific layout"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_8(self, prs: Presentation):
        """Template 8: Custom template with unique design"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_9(self, prs: Presentation):
        """Template 9: Custom template with modern look"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass

    def _create_template_10(self, prs: Presentation):
        """Template 10: Custom template with professional style"""
        prs.slide_width = Inches(13.33)
        prs.slide_height = Inches(7.5)
        pass
