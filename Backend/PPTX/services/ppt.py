import os
from typing import List, Dict, Any, Optional
from pptx import Presentation
from fastapi import UploadFile
from models.models import TemplateType, LogoSettings, LogoPosition1, LogoPosition2
from .template_manager import TemplateManager
from .watermark_manager import WatermarkManager
from .logo_manager import LogoManager
from .slide_factory import SlideFactory
from .slidestyler import SlideStyler
from datetime import datetime, timezone, timedelta

IST = timezone(timedelta(hours=5, minutes=30))

OUTPUT_DIR = "output"
os.makedirs(OUTPUT_DIR, exist_ok=True)


class PPTXGenerator:
    """Main PPTX generation class that orchestrates all components"""

    def __init__(self, template_manager: TemplateManager):
        self.template_manager = template_manager
        self.slide_styler = SlideStyler()
        self.logo_manager = LogoManager()
        self.watermark_manager = WatermarkManager()
        self.slide_factory = SlideFactory(self.slide_styler)

    def create_presentation(
        self,
        slides_data: List[Dict[str, Any]],
        template_type: TemplateType,
        title: str = "Presentation",
        logo_1: Optional[UploadFile] = None,
        logo_2: Optional[UploadFile] = None,
        logo_settings: Optional[LogoSettings] = None,
        watermark: Optional[str] = None,
    ) -> str:
        try:
            prs = Presentation()
            self.template_manager.apply_template(prs, template_type)

            if len(prs.slides) > 0:
                prs.slides._sldIdLst.remove(prs.slides._sldIdLst[0])

            for i, slide_data in enumerate(slides_data):
                slide = self.slide_factory.create_slide(prs, slide_data, template_type)

                # First / last slide flags
                first_slide = i == 0
                last_slide = i == len(slides_data) - 1

                # Add logo 1 (position_1)
                if (
                    logo_1
                    and logo_settings
                    and logo_settings.position_1 != LogoPosition1.NONE
                    and self.logo_manager.should_apply_logo_to_slide(
                        i + 1, logo_settings
                    )
                ):
                    self.logo_manager.add_logo_to_slide(
                        slide,
                        logo_1,
                        logo_settings.position_1,
                        first_slide=first_slide,
                        last_slide=last_slide,
                    )

                # Add logo 2 (position_2)
                if (
                    logo_2
                    and logo_settings
                    and logo_settings.position_2 != LogoPosition2.NONE
                    and self.logo_manager.should_apply_logo_to_slide(
                        i + 1, logo_settings
                    )
                ):
                    self.logo_manager.add_logo2_to_slide(
                        slide,
                        logo_2,
                        logo_settings.position_2,
                        first_slide=first_slide,
                        last_slide=last_slide,
                    )

                # Watermark
                if watermark:
                    self.watermark_manager.add_watermark_to_slide(slide, watermark)
            now = datetime.now(IST)
            timestamp_str = now.strftime("%d-%B-%y-%H:%M:%S")
            filepath = os.path.join(
                OUTPUT_DIR,
                f"{timestamp_str.replace(' ', '_')}_{template_type}.pptx",
            )
            prs.save(filepath)
            return filepath

        except Exception as e:
            print(f"Error creating presentation: {e}")
            raise e
