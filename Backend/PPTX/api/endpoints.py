from fastapi import (
    HTTPException,
    UploadFile,
    File,
    Form,
    APIRouter,
    BackgroundTasks,
    Request,
)
from fastapi.responses import FileResponse
from typing import Optional, List
import os
import json
import base64
import tempfile
from pathlib import Path
import shutil
import httpx
import structlog
from ppt_generator.vectorstore_cache import GLOBAL_VS_CACHE

logger = structlog.get_logger()

# ---------------------------------------------------------------------------
# Logging helpers
# ---------------------------------------------------------------------------
LOGGER_URL = os.getenv("LOGGER_URL", "http://logger:9000/log")
_logger_client: Optional[httpx.AsyncClient] = None


def _get_logger_client() -> httpx.AsyncClient:
    global _logger_client
    if _logger_client is None:
        _logger_client = httpx.AsyncClient(timeout=httpx.Timeout(10.0, connect=5.0))
    return _logger_client


def _extract_user_id(request: Request) -> str:
    """Extract user_id from JWT cookie using base64 decode (no deps)."""
    token = request.cookies.get("access_token")
    if not token:
        return "anonymous"
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)  # pad
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return str(payload.get("sub", "anonymous"))
    except Exception:
        return "anonymous"


def _format_slides_text(slides) -> str:
    """Format slides as markdown for readable admin logs."""
    lines = []
    for s in slides:
        slide_num = s.get("slide", "")
        title = s.get("title", "Untitled")
        lines.append(f"### Slide {slide_num}: {title}")
        for bullet in s.get("bullets", []):
            lines.append(f"- {bullet}")
        table = s.get("table")
        if table:
            headers = table.get("headers", [])
            rows = table.get("rows", [])
            if headers:
                lines.append("| " + " | ".join(headers) + " |")
                lines.append("| " + " | ".join("---" for _ in headers) + " |")
            for row in rows:
                lines.append("| " + " | ".join(str(c) for c in row) + " |")
        lines.append("")
    return "\n".join(lines).strip()


async def log_request(user_id: str, request_data, response_data):
    try:
        await _get_logger_client().post(LOGGER_URL, json={
            "user_id": user_id,
            "service_name": "ppt_generator",
            "request": request_data,
            "response": response_data,
        })
    except Exception as e:
        logger.warning(f"Logger failed: {e}")

# Import your models and classes
from models.models import (
    LogoSettings,
    TemplateType,
    LogoPosition1,
    LogoPosition2,
)
from services.ppt import PPTXGenerator
from services.template_manager import TemplateManager

from ppt_generator.ppt_generator import PPTGenerator
from utils.logging_helper import track_service_utilization

# Create router
router = APIRouter(prefix="/api", tags=["PPT Generator API"])

# Define default logo paths
DEFAULT_LOGO1_PATH = Path(__file__).parent.parent / "logo" / "logo1.png"
DEFAULT_LOGO2_PATH = Path(__file__).parent.parent / "logo" / "logo2.jpg"

# Initialize generators
pptx_generator = PPTXGenerator(TemplateManager())
ppt_generator = PPTGenerator()


async def _save_uploaded_files(files: List[UploadFile]) -> List[str]:
    """Save uploaded files temporarily and return their paths"""
    file_paths = []

    for file in files:
        if file and file.filename:
            try:
                # Create temporary file with original extension
                suffix = Path(file.filename).suffix
                with tempfile.NamedTemporaryFile(
                    delete=False, suffix=suffix
                ) as tmp_file:
                    content = await file.read()
                    tmp_file.write(content)
                    file_paths.append(tmp_file.name)

                # Reset file pointer for potential reuse
                await file.seek(0)
            except Exception as e:
                # Clean up any files we've already saved
                for path in file_paths:
                    try:
                        os.unlink(path)
                    except:
                        pass
                raise HTTPException(
                    status_code=400,
                    detail=f"Error saving uploaded file {file.filename}: {str(e)}",
                )

    return file_paths


def _cleanup_temp_files(file_paths: List[str]):
    """Clean up temporary files"""
    for file_path in file_paths:
        try:
            if os.path.exists(file_path):
                os.unlink(file_path)
        except:
            pass


@router.post("/generate-content")
async def generate_content_form(
    request: Request,
    background_tasks: BackgroundTasks,
    topic: str = Form(..., min_length=2, description="Presentation topic"),
    num_slides: int = Form(10, ge=1, le=20, description="Number of slides"),
    files: List[UploadFile] = File(
        default=[], description="Optional document files (PDF, DOCX, TXT)"
    ),
    tone: str = Form(
        "comprehensive",
        description="Tone: concise (25-60 chars) or comprehensive (60-110 chars)",
    ),
    user_prompt: Optional[str] = Form(None, description="User prompt"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """
    Generate presentation content using PPTGenerator with optional document files

    - **topic**: The main topic for the presentation
    - **num_slides**: Number of slides to generate (1-20)
    - **files**: Optional document files to extract content from
    - **tone**: Writing style - 'concise' for brief bullets or 'comprehensive' for detailed bullets
    - **user_prompt**: Optional user customization request for initial generation mode
    Returns generated slides with metadata about the generation process.
    """
    temp_file_paths = []
    clear_cache()
    try:
        # Save uploaded files temporarily
        if files and any(f.filename for f in files):
            temp_file_paths = await _save_uploaded_files(
                [f for f in files if f.filename]
            )

        # Generate presentation using PPTGenerator
        async with track_service_utilization(
            service_name="pptx_generation",
            user_id="pptx_user",
            request_data={"topic": topic, "num_slides": num_slides},
            background_tasks=background_tasks
        ) as tracker:
            result = ppt_generator.generate_presentation(
                topic=topic,
                file_paths=temp_file_paths if temp_file_paths else None,
                num_slides=num_slides,
                model_role="primary",
                tone=tone,
                user_prompt=user_prompt,
            )
            tracker.set_response({"success": result.get("success"), "total_slides": result.get("total_slides")})

        if not result["success"]:
            raise HTTPException(
                status_code=500,
                detail=f"Content generation failed: {result.get('error', 'Unknown error')}",
            )

        response_payload = {
            "success": True,
            "slides": result["slides"],
            "total_slides": result["total_slides"],
            "approach": result["approach"],
            "topic": result["topic"],
            "context_length": result.get("context_length", 0),
            "model_used": result.get("model_used", "unknown"),
            "model_role": result.get("model_role", "primary"),
        }

        req_text = f"**Topic:** {topic}  \n**Slides:** {num_slides}  \n**Tone:** {tone}"
        if user_prompt:
            req_text += f"  \n**Prompt:** {user_prompt}"
        if files:
            req_text += f"  \n**Files uploaded:** {len(files)}"

        background_tasks.add_task(
            log_request,
            user_id=_extract_user_id(request),
            request_data=req_text,
            response_data=_format_slides_text(result["slides"]),
        )

        return response_payload

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=500, detail=f"Content generation failed: {str(e)}"
        )
    finally:
        # Clean up temporary files
        _cleanup_temp_files(temp_file_paths)


@router.post("/regenerate-slide")
async def regenerate_slide_form(
    request: Request,
    background_tasks: BackgroundTasks,
    slide_number: int = Form(..., ge=1, description="Slide number to regenerate"),
    slide_title: str = Form(..., min_length=2, description="Current slide title"),
    topic: str = Form(..., min_length=2, description="Presentation topic"),
    files: List[UploadFile] = File(default=[], description="Optional document files"),
    current_slide: Optional[str] = Form(
        None, description="JSON string of current slide content"
    ),
    user_prompt: Optional[str] = Form(None, description="User customization request"),
    tone: str = Form(
        "concise",
        description="Tone: concise (25-60 chars) or comprehensive (60-110 chars)",
    ),
    num_bullets: Optional[int] = Form(
        None,
        ge=1,
        le=8,
    ),
):
    """
    Regenerate a specific slide using PPTGenerator

    - **slide_number**: The slide number to regenerate (1-based index)
    - **slide_title**: Current title of the slide to regenerate
    - **topic**: Main presentation topic for context
    - **files**: Optional document files for content extraction
    - **tone**: Writing style - 'concise' for brief bullets or 'comprehensive' for detailed bullets

    Returns the regenerated slide with metadata.
    """
    temp_file_paths = []

    try:
        # Save uploaded files temporarily
        if files and any(f.filename for f in files):
            temp_file_paths = await _save_uploaded_files(
                [f for f in files if f.filename]
            )

        # Parse current slide if provided
        current_slide_content = None
        if current_slide:
            try:
                current_slide_content = json.loads(current_slide)
            except:
                pass

        # Regenerate single slide with Phase 1 user prompt support
        result = ppt_generator.regenerate_single_slide(
            slide_number=slide_number,
            slide_title=slide_title,
            topic=topic,
            file_paths=temp_file_paths if temp_file_paths else None,
            model_role="regeneration",
            current_slide_content=current_slide_content,
            user_prompt=user_prompt,
            tone=tone,
            bullet_count=num_bullets,
        )

        if not result["success"]:
            raise HTTPException(
                status_code=500,
                detail=f"Slide regeneration failed: {result.get('error', 'Unknown error')}",
            )

        response_payload = {
            "success": True,
            "slide": result["slide"],
            "approach": result["approach"],
            "context_length": result.get("context_length", 0),
            "model_used": result.get("model_used", "unknown"),
            "model_role": result.get("model_role", "regeneration"),
        }

        req_text = f"**Topic:** {topic}  \n**Regenerate Slide {slide_number}:** {slide_title}  \n**Tone:** {tone}"
        if user_prompt:
            req_text += f"  \n**Prompt:** {user_prompt}"

        background_tasks.add_task(
            log_request,
            user_id=_extract_user_id(request),
            request_data=req_text,
            response_data=_format_slides_text([result["slide"]]),
        )

        return response_payload

    except HTTPException:
        raise
    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500, detail=f"Slide regeneration failed: {str(e)}"
        )
    finally:
        # Clean up temporary files
        _cleanup_temp_files(temp_file_paths)


async def _get_logo_file(
    logo: Optional[UploadFile], default_path: Path
) -> Optional[UploadFile]:
    """Helper function to get logo file, either from upload or default"""
    if logo and logo.filename:
        return logo
    elif default_path.exists():
        # Create a temporary file and copy the default logo
        temp_file = tempfile.NamedTemporaryFile(
            delete=False, suffix=default_path.suffix
        )
        shutil.copy2(default_path, temp_file.name)

        # Open the file in binary mode
        file_obj = open(temp_file.name, "rb")

        # Create SpooledTemporaryFile with the content
        spooled_file = tempfile.SpooledTemporaryFile()
        shutil.copyfileobj(file_obj, spooled_file)
        file_obj.close()

        # Reset the file pointer to the beginning
        spooled_file.seek(0)

        # Create a new UploadFile instance
        return UploadFile(
            file=spooled_file,
            filename=default_path.name,
            headers={"content-type": f"image/{default_path.suffix[1:]}"},
        )
    return None


@router.post("/create-pptx")
async def create_pptx(
    heading: str = Form(..., min_length=2, description="Presentation heading"),
    subheading: Optional[str] = Form(None, description="Optional subheading"),
    slides: str = Form(..., description="JSON string of slides data"),
    template: TemplateType = Form(
        TemplateType.TEMPLATE_1, description="Presentation template"
    ),
    logo_1: UploadFile = File(None, description="First logo file (default: logo1.jpg)"),
    logo1_position: Optional[LogoPosition1] = Form(
        None, description="First logo position"
    ),
    logo_2: UploadFile = File(
        None, description="Second logo file (default: logo2.png)"
    ),
    logo2_position: Optional[LogoPosition2] = Form(
        None, description="Second logo position"
    ),
    watermark: Optional[str] = Form(None, description="Watermark text"),
    background_tasks: BackgroundTasks = BackgroundTasks(),
):
    """

    - **slides**: JSON string containing slide data
    - **template**: Template type to use for the presentation
    - **logo_1**: Optional first logo file
    - **logo1_position**: Position for the first logo
    - **logo_2**: Optional second logo file
    - **logo2_position**: Position for the second logo
    - **watermark**: Optional watermark text

    Returns the generated PPTX file for download.
    """
    try:
        slides_data = json.loads(slides)

        if not slides_data:
            raise HTTPException(status_code=400, detail="No slides data provided")
        else:
            # heading and subheading into top of list
            slides_data.insert(
                0,
                {
                    "slide": 0,
                    "type": "title",
                    "title": heading,
                    "subtitle": subheading if subheading else "",
                },
            )
            # thank-you in last slide
            slides_data.append(
                {
                    "slide": len(slides_data),
                    "type": "title",
                    "title": "Jai Hind",
                    "subtitle": "",
                }
            )
        
        logo1_position = logo1_position or LogoPosition1.NONE
        logo2_position = logo2_position or LogoPosition2.NONE

        logo_1_file = None
        logo_2_file = None

        if logo1_position != LogoPosition1.NONE:
            logo_1_file = await _get_logo_file(logo_1, DEFAULT_LOGO1_PATH)

        if logo2_position != LogoPosition2.NONE:
            logo_2_file = await _get_logo_file(logo_2, DEFAULT_LOGO2_PATH)

        logo_settings = None

        if (
            logo_1_file and logo1_position != LogoPosition1.NONE
        ) or (
            logo_2_file and logo2_position != LogoPosition2.NONE
        ):
            logo_settings = LogoSettings(
                position_1=logo1_position,
                position_2=logo2_position,
                apply_to_all_slides=True,
            )

        temp_files_to_clean = []
        async with track_service_utilization(
            service_name="pptx_file_creation",
            user_id="pptx_user",
            request_data={"heading": heading, "template": template},
            background_tasks=background_tasks
        ) as tracker:
            try:
                filepath = pptx_generator.create_presentation(
                    slides_data=slides_data,
                    template_type=template,
                    logo_1=logo_1_file,
                    logo_2=logo_2_file,
                    logo_settings=logo_settings,
                    watermark=watermark,
                )
                tracker.set_response({"file": os.path.basename(filepath) if filepath else None})
            finally:
                # Clean up temporary logo files if created
                if logo_1_file and logo_1_file != logo_1:
                    logo_1_file.file.close()
                    if hasattr(logo_1_file.file, "name"):
                        temp_files_to_clean.append(logo_1_file.file.name)
                if logo_2_file and logo_2_file != logo_2:
                    logo_2_file.file.close()
                    if hasattr(logo_2_file.file, "name"):
                        temp_files_to_clean.append(logo_2_file.file.name)

                # Clean up any temporary files
                for temp_file in temp_files_to_clean:
                    try:
                        if os.path.exists(temp_file):
                            os.unlink(temp_file)
                    except Exception as cleanup_error:
                        logger.warning(
                            f"Failed to clean up temporary file {temp_file}: {cleanup_error}"
                        )

        if not os.path.exists(filepath):
            raise HTTPException(
                status_code=500, detail="PPTX file was not created successfully"
            )

        # Schedule cleanup of all files after response is sent
        files_to_cleanup = [filepath]
        files_to_cleanup.extend(temp_files_to_clean)
        background_tasks.add_task(lambda: _cleanup_temp_files(files_to_cleanup))
        clear_cache()

        # Return the file response
        response = FileResponse(
            path=filepath,
            filename=os.path.basename(filepath),
            media_type="application/vnd.openxmlformats-officedocument.presentationml.presentation",
        )

        return response
    except json.JSONDecodeError:
        raise HTTPException(
            status_code=400, detail="Invalid JSON format in slides data"
        )
    except HTTPException:
        raise
    except Exception as e:
        import traceback

        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PPTX creation failed: {str(e)}")


def clear_cache():
    """Clear the global vectorstore cache"""
    GLOBAL_VS_CACHE.clear()
    return {"message": "Cache cleared successfully"}