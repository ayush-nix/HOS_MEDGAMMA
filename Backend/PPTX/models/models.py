# from enum import Enum
# from typing import List, Optional
# from pydantic import BaseModel
# from typing import List, Dict, Any, Optional
# from pydantic import BaseModel, Field
# from fastapi import UploadFile


# class SlideType(str, Enum):
#     BULLET_POINTS = "bullet-points"
#     TABLE = "table"
#     TITLE = "title"
#     CONTENT = "content"


# class ToneType(str, Enum):
#     PROFESSIONAL = "professional"
#     CASUAL = "casual"
#     FORMAL = "formal"
#     TECHNICAL = "technical"
#     CREATIVE = "creative"


# class TemplateType(str, Enum):
#     TEMPLATE_1 = "professional"
#     TEMPLATE_2 = "warm_corporate"
#     TEMPLATE_3 = "fresh_mint"
#     TEMPLATE_4 = "army_camouflage"
#     TEMPLATE_5 = "desert_tactical"
#     TEMPLATE_6 = "jungle_patrol"
#     TEMPLATE_7 = "midnight_professional"
#     TEMPLATE_8 = "charcoal_orange"
#     TEMPLATE_9 = "royal_purple"
#     TEMPLATE_10 = "sunset_gradient"


# class BulletPointSlide(BaseModel):
#     slide: int
#     type: SlideType = SlideType.BULLET_POINTS
#     title: str
#     bullets: List[str]


# class TableSlide(BaseModel):
#     slide: int
#     type: SlideType = SlideType.TABLE
#     title: str
#     headers: List[str]
#     rows: List[List[str]]


# class TitleSlide(BaseModel):
#     slide: int
#     type: SlideType = SlideType.TITLE
#     title: str
#     subtitle: Optional[str] = None


# class ContentSlide(BaseModel):
#     slide: int
#     type: SlideType = SlideType.CONTENT
#     title: str
#     content: str


# SlideData = BulletPointSlide | TableSlide | TitleSlide | ContentSlide


# class GeneratePPTRequest(BaseModel):
#     num_slides: int = Field(..., ge=1, le=20)
#     prompt: str = Field(..., min_length=10)
#     tone: ToneType = ToneType.PROFESSIONAL
#     file: Optional[UploadFile] = None


# class RegenerateSlideRequest(BaseModel):
#     slide_data: Dict[str, Any]
#     prompt: Optional[str] = None
#     tone: ToneType = ToneType.PROFESSIONAL


# class LogoPosition1(str, Enum):
#     TOP_LEFT = "top_left"
#     CENTER_LEFT = "top_left+center"
#     CENTER = "center"
#     mid_left = "mid_left"
#     NONE = "none"


# class LogoPosition2(str, Enum):
#     TOP_RIGHT = "top_right"
#     mid_right = "mid_right"
#     NONE = "none"


# class LogoSettings(BaseModel):
#     position_1: LogoPosition1 = LogoPosition1.NONE
#     position_2: LogoPosition2 = LogoPosition2.NONE
#     apply_to_all_slides: bool = True


# class CreatePPTXRequest(BaseModel):
#     slides: List[Dict[str, Any]]

from enum import Enum
from typing import List, Optional
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from fastapi import UploadFile


class SlideType(str, Enum):
    BULLET_POINTS = "bullet-points"
    TABLE = "table"
    TITLE = "title"
    CONTENT = "content"


class ToneType(str, Enum):
    PROFESSIONAL = "professional"
    CASUAL = "casual"
    FORMAL = "formal"
    TECHNICAL = "technical"
    CREATIVE = "creative"


class TemplateType(str, Enum):
    TEMPLATE_1 = "professional"
    TEMPLATE_2 = "warm_corporate"
    TEMPLATE_3 = "fresh_mint"
    TEMPLATE_4 = "army_camouflage"
    TEMPLATE_5 = "desert_tactical"
    TEMPLATE_6 = "jungle_patrol"
    TEMPLATE_7 = "midnight_professional"
    TEMPLATE_8 = "charcoal_orange"
    TEMPLATE_9 = "royal_purple"
    TEMPLATE_10 = "sunset_gradient"


class BulletPointSlide(BaseModel):
    slide: int
    type: SlideType = SlideType.BULLET_POINTS
    title: str
    bullets: List[str]


class TableSlide(BaseModel):
    slide: int
    type: SlideType = SlideType.TABLE
    title: str
    headers: List[str]
    rows: List[List[str]]


class TitleSlide(BaseModel):
    slide: int
    type: SlideType = SlideType.TITLE
    title: str
    subtitle: Optional[str] = None


class ContentSlide(BaseModel):
    slide: int
    type: SlideType = SlideType.CONTENT
    title: str
    content: str


SlideData = BulletPointSlide | TableSlide | TitleSlide | ContentSlide


class GeneratePPTRequest(BaseModel):
    num_slides: int = Field(..., ge=1, le=20)
    prompt: str = Field(..., min_length=10)
    tone: ToneType = ToneType.PROFESSIONAL
    file: Optional[UploadFile] = None


class RegenerateSlideRequest(BaseModel):
    slide_data: Dict[str, Any]
    prompt: Optional[str] = None
    tone: ToneType = ToneType.PROFESSIONAL


class LogoPosition1(str, Enum):
    TOP_LEFT = "top_left"
    CENTER_LEFT = "top_left+center"
    CENTER = "center"
    mid_left = "mid_left"
    NONE = "none"


class LogoPosition2(str, Enum):
    TOP_RIGHT = "top_right"
    mid_right = "mid_right"
    NONE = "none"


class LogoSettings(BaseModel):
    position_1: LogoPosition1 = LogoPosition1.NONE
    position_2: LogoPosition2 = LogoPosition2.NONE
    apply_to_all_slides: bool = True


class CreatePPTXRequest(BaseModel):
    slides: List[Dict[str, Any]]