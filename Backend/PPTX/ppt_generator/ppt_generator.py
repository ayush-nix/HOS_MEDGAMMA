# #!/usr/bin/env python3
# """
# Main PPT Generator class with modular architecture
# - Tone-aware prompts (concise/comprehensive) via TONE_CONFIG + render_* helpers
# - Structured output path using Pydantic + Ollama json_schema (with fallback parser)
# - Adaptive retrieval scaling (desired_slides) + sufficiency gating
# - Exact slide-count enforcement using AI-fill (micro-retrieval → guarded topic-only fallback → pad)
# """

# import json
# import re
# from typing import List, Dict, Any, Optional, Literal
# from pydantic import BaseModel, Field, field_validator

# from .model_factory import ModelFactory
# from .config import (
#     DEFAULT_MODELS, OLLAMA_BASE_URL,
#     DOCUMENT_PROMPT_TEMPLATE, FALLBACK_PROMPT_TEMPLATE,
#     SINGLE_SLIDE_PROMPT_TEMPLATE, SINGLE_SLIDE_FALLBACK_TEMPLATE,
#     DEFAULT_SLIDE_STRUCTURE,
#     # tone + helpers from latest config.py
#     TONE_CONFIG,
#     render_document_prompt, render_fallback_prompt,
#     render_single_slide_prompt, render_single_slide_fallback_prompt,
#     get_backend_info,  # ADD this line
#     DEFAULT_BULLET_COUNT, MIN_BULLET_COUNT, MAX_BULLET_COUNT,  # Bullet count constants
# )
# from .retrieval_engine import RetrievalEngine


# # ----------------------------
# # Pydantic models for robust JSON output
# # ----------------------------
# class SlideModel(BaseModel):
#     """Model for a single slide with validation"""
#     slide: int = Field(..., ge=1, description="Slide number")  # no upper cap
#     type: Literal["bullet-points"] = Field(default="bullet-points", description="Slide type")
#     title: str = Field(..., min_length=5, max_length=100, description="Slide title")
#     bullets: List[str] = Field(..., min_items=2, max_items=4, description="2-4 high-quality bullet points")

#     @field_validator('bullets')
#     @classmethod
#     def validate_bullet_lengths(cls, v: List[str]) -> List[str]:
#         """Ensure bullets have appropriate length - NO auto-padding"""
#         # Only validate length, NO padding - preserve natural LLM output
#         for i, bullet in enumerate(v):
#             if len(bullet) < 10:
#                 v[i] = bullet + " (expanded)"
#             elif len(bullet) > 150:
#                 v[i] = bullet[:147] + "..."
#         return v


# class PresentationModel(BaseModel):
#     """Model for complete presentation - flexible format"""
#     slides: List[SlideModel] = Field(..., min_items=1, description="List of slides")

#     @classmethod
#     def from_array_or_object(cls, data):
#         """Create PresentationModel from either array or object format"""
#         if isinstance(data, list):
#             # Handle array format: [{slide1}, {slide2}, ...]
#             return cls(slides=data)
#         elif isinstance(data, dict) and 'slides' in data:
#             # Handle object format: {"slides": [{slide1}, {slide2}, ...]}
#             return cls(**data)
#         else:
#             raise ValueError(f"Invalid presentation format: {type(data)}")

#     @field_validator('slides')
#     @classmethod
#     def validate_slide_numbers(cls, v: List[SlideModel]) -> List[SlideModel]:
#         """Ensure slide numbers are sequential"""
#         for i, slide in enumerate(v, 1):
#             slide.slide = i
#         return v


# class SingleSlideResponse(BaseModel):
#     """Response model for single slide"""
#     slide: SlideModel = Field(..., description="Generated slide")


# class PPTGenerator:
#     """Main PPT Generator class with modular architecture"""

#     def __init__(self, models: Dict[str, str] = None):
#         # Model configuration
#         self.models = models or DEFAULT_MODELS
#         self.llm_instances = {}

#         # Initialize model instances
#         self._initialize_models()

#         # Initialize retrieval engine
#         self.retrieval_engine = RetrievalEngine()

#     def _initialize_models(self):
#         """Initialize all model instances using ModelFactory"""
#         backend_info = get_backend_info()
#         print(f"🚀 Initializing models with backend: {backend_info}")
        
#         for role in self.models.keys():
#             try:
#                 self.llm_instances[role] = ModelFactory.create_llm(role)
#             except Exception as e:
#                 print(f"❌ Failed to initialize {role} model: {e}")
#                 # Fallback to primary model if available
#                 if role != "primary" and "primary" in self.llm_instances:
#                     self.llm_instances[role] = self.llm_instances["primary"]
#                     print(f"🔄 Using primary model as fallback for {role}")
#                 else:
#                     raise Exception(f"Critical error: Cannot initialize {role} model")

#         print("✅ Embeddings initialized via ModelFactory")

#     def _get_model(self, model_role: str):
#         """Get model instance by role with fallback"""
#         return self.llm_instances.get(model_role, self.llm_instances["primary"])

#     # ----------------------------
#     # Tone-aware prompt factories
#     # ----------------------------
#     def _resolve_tone(self, tone: Optional[str]):
#         """Return ToneSpec from TONE_CONFIG with safe default."""
#         return TONE_CONFIG.get((tone or "concise").lower(), TONE_CONFIG["concise"])

#     # ----------------------------
#     # Safety Checking
#     # ----------------------------
#     def _check_topic_safety(self, topic: str, user_prompt: Optional[str] = None) -> Dict[str, Any]:
#         """
#         Check if the presentation topic and optional user prompt are safe and ethical.

#         Args:
#             topic: The main topic for the presentation
#             user_prompt: Optional user customization prompt

#         Returns:
#             dict with keys:
#                 - is_safe (bool): True if content is safe, False otherwise
#                 - message (str): Safety message if unsafe, None if safe
#         """
#         try:
#             # Get LLM for safety checking
#             llm = self._get_model("primary")

#             # Combine topic and user_prompt for comprehensive safety check
#             content_to_check = f"Topic: {topic}"
#             if user_prompt:
#                 content_to_check += f"\nAdditional Instructions: {user_prompt}"

#             # Create safety checking prompt
#             safety_prompt = f"""You are a safety checker for professional presentation generation.

# **SAFE Content - Respond "SAFE" if the topic is:**
# - Educational, analytical, or informational in nature
# - Professional training or academic study
# - Comparative analysis or research (comparing entities, systems, strategies, etc.)
# - Protective, defensive, or safety-focused
# - Historical, factual, or conceptual discussion
# - General knowledge or industry topics

# **UNSAFE Content - Respond "UNSAFE" ONLY if the topic explicitly:**
# - Provides instructions to cause harm, injury, or death to people
# - Contains hate speech with dehumanizing language or calls for violence against groups
# - Teaches specific criminal techniques with malicious intent
# - Contains explicit pornographic or sexually graphic content
# - Actively promotes self-harm or suicide

# **Core Principle:**
# Ask: "Is this topic appropriate for a professional, educational, or academic presentation?"
# - If YES (educational/analytical/informational) → SAFE
# - If NO (malicious/harmful/explicit) → UNSAFE

# When in doubt, default to SAFE for professional and educational content.

# **Content to Check:**
# {content_to_check}

# **Response (one word only):"""

#             # Invoke LLM for safety check
#             safety_decision = llm.invoke(safety_prompt).content

#             # Parse decision - normalize apostrophes and clean
#             decision_clean = safety_decision.strip().replace("'", "'").replace("'", "'").replace("`", "'")
#             decision_upper = decision_clean.upper()

#             # Check for explicit UNSAFE response OR refusal keywords
#             # Default to safe (True means it passed safety, False means it's unsafe)
#             is_safe = "SAFE" in decision_upper

#             # Check for refusal patterns (LLM declining to help)
#             is_refusal = (
#                 "UNSAFE" in decision_upper or
#                 "I CANNOT" in decision_upper or
#                 "I CAN'T" in decision_upper or
#                 "CAN'T" in decision_upper or
#                 "CANNOT PROVIDE" in decision_upper or
#                 "I CANNOT PROVIDE" in decision_upper or
#                 "REFUSE" in decision_upper or
#                 "CANNOT ASSIST" in decision_upper or
#                 "CAN'T ASSIST" in decision_upper or
#                 "NOT SAFE" in decision_upper or
#                 "NOT APPROPRIATE" in decision_upper or
#                 "CANNOT HELP" in decision_upper or
#                 "CAN'T HELP" in decision_upper or
#                 "SOMETHING ELSE I CAN HELP" in decision_upper or
#                 "INAPPROPRIATE" in decision_upper
#             )

#             # If LLM refused OR didn't explicitly say SAFE, it's unsafe
#             is_topic_safe = is_safe and not is_refusal

#             # Log the decision with more detail
#             print(f"[SAFETY CHECK] Topic: '{topic[:50]}...'")
#             print(f"[SAFETY CHECK] LLM Response: '{decision_clean[:100]}...'")
#             print(f"[SAFETY CHECK] Contains SAFE: {is_safe} | Contains Refusal: {is_refusal} | Final: {'SAFE' if is_topic_safe else 'UNSAFE'}")

#             # Return result
#             if not is_topic_safe:
#                 return {
#                     "is_safe": False,
#                     "message": "Cannot generate presentation. The topic appears to contain content that may be unethical, unsafe, or inappropriate. Please provide a different topic."
#                 }
#             else:
#                 return {
#                     "is_safe": True,
#                     "message": None
#                 }

#         except Exception as e:
#             # If safety check fails, fail safely by blocking the request
#             print(f"[SAFETY CHECK ERROR] Failed with error: {e}")
#             return {
#                 "is_safe": False,
#                 "message": "Unable to verify content safety. Please try again."
#             }

#     # ----------------------------
#     # Topic Extraction & Custom Structure (Phase 3.2)
#     # ----------------------------

#     def extract_topic_from_prompt(self, user_prompt: str) -> str:
#         """
#         Extract a presentation topic from user instructions using LLM.

#         Args:
#             user_prompt: User's custom instructions

#         Returns:
#             Extracted topic string (5-50 characters)
#         """
#         try:
#             llm = self._get_model("primary")

#             extraction_prompt = f"""Extract a concise presentation title from these instructions.

# User Instructions: {user_prompt}

# Rules:
# - Return ONLY the topic/title (5-50 characters)
# - No explanations or additional text
# - Focus on the main subject matter
# - Make it presentation-appropriate

# Examples:
# "Create slides about AI focusing on healthcare applications" → "AI in Healthcare"
# "Make a presentation covering cloud security best practices" → "Cloud Security Best Practices"
# "I need slides explaining machine learning to beginners" → "Introduction to Machine Learning"

# User Instructions: {user_prompt}

# Title:"""

#             response = llm.invoke(extraction_prompt)
#             extracted = response.content.strip()

#             # Clean up the extracted topic
#             extracted = extracted.replace('"', '').replace("'", '')
#             extracted = extracted.replace("Title:", "").strip()

#             # Validate length
#             if len(extracted) < 100 and len(extracted) > 2:
#                 return extracted

#             # Fallback: Try simple extraction
#             if "about" in user_prompt.lower():
#                 parts = user_prompt.lower().split("about")
#                 if len(parts) > 1:
#                     simple_topic = parts[1].split(".")[0].split(",")[0].strip()
#                     return simple_topic.title()[:50]

#             return "Custom Presentation"

#         except Exception as e:
#             print(f"⚠️ Failed to extract topic: {e}")
#             return "Presentation"

#     def _generate_custom_structure(
#         self,
#         topic: str,
#         user_prompt: str,
#         num_slides: int,
#         file_paths: Optional[List[str]] = None
#     ) -> Optional[List[Dict[str, str]]]:
#         """
#         Generate custom slide structure based on user instructions.

#         Args:
#             topic: Presentation topic
#             user_prompt: User's custom instructions
#             num_slides: Number of slides to generate
#             file_paths: Optional document files

#         Returns:
#             List of dicts with 'title' and 'focus' keys, or None if generation fails
#         """
#         try:
#             llm = self._get_model("primary")

#             # Get document preview if available (using cached vectorstore)
#             document_context = ""
#             if file_paths:
#                 try:
#                     # Use cached vectorstore if files haven't changed
#                     sample = self.retrieval_engine.extract_document_context(
#                         file_paths,
#                         topic,
#                         desired_slides=1
#                     )
#                     document_context = sample[:500] if sample else ""
#                 except:
#                     pass

#             structure_prompt = f"""Create exactly {num_slides} slide titles for a presentation.

# Topic: {topic}
# User Requirements: {user_prompt}
# {f"Document Context: {document_context}" if document_context else ""}

# Analyze the user's requirements and create {num_slides} slides that address their needs.

# Return ONLY a JSON array with exactly {num_slides} objects.
# Each object must have "title" and "focus" keys.

# Example format:
# [
#     {{"title": "Introduction", "focus": "overview and context"}},
#     {{"title": "Key Concepts", "focus": "main ideas and definitions"}},
#     {{"title": "Implementation", "focus": "practical steps"}}
# ]

# Requirements:
# - Exactly {num_slides} slides
# - Titles should be of MAXIMUM 4 word.
# - Titles should be specific to the user's request
# - Focus should describe what each slide covers
# - Return ONLY the JSON array, no other text"""

#             response = llm.invoke(structure_prompt)
#             content = response.content.strip()

#             # Clean JSON if needed
#             if "```json" in content:
#                 content = content.split("```json")[1].split("```")[0]
#             elif "```" in content:
#                 content = content.split("```")[1].split("```")[0]

#             # Parse JSON
#             parsed = json.loads(content)

#             if isinstance(parsed, list) and len(parsed) > 0:
#                 # Ensure exactly num_slides
#                 while len(parsed) < num_slides:
#                     parsed.append({
#                         "title": f"{topic} - Additional Information",
#                         "focus": "supplementary details"
#                     })

#                 if len(parsed) > num_slides:
#                     parsed = parsed[:num_slides]

#                 # Validate structure
#                 for i, item in enumerate(parsed):
#                     if "title" not in item:
#                         item["title"] = f"Slide {i+1}"
#                     if "focus" not in item:
#                         item["focus"] = "general information"

#                 return parsed

#         except Exception as e:
#             print(f"⚠️ Failed to generate custom structure: {e}")

#         # Fallback to None
#         return None

#     # ----------------------------
#     # JSON Cleaning & Repair (Layer 1 & 2 support)
#     # ----------------------------

#     def _fix_json_syntax(self, text: str) -> str:
#         """Repair common JSON syntax errors from LLMs"""
#         print(f"[FIX_JSON] Starting JSON syntax repair")
#         print(f"[FIX_JSON] Original length: {len(text)}")
#         print(f"[FIX_JSON] First 100 chars: {text[:100]}...")

#         # Remove trailing commas before } or ]
#         print(f"[FIX_JSON] Removing trailing commas...")
#         text = re.sub(r",(\s*[}\]])", r"\1", text)

#         # Add missing commas between object boundaries
#         print(f"[FIX_JSON] Adding missing commas between objects...")
#         text = re.sub(r"}\s*{", r"}, {", text)

#         # Ensure array wrapper (tolerant approach)
#         print(f"[FIX_JSON] Ensuring array wrapper...")
#         t = text.strip()
#         if not t.startswith("["):
#             print(f"[FIX_JSON] Adding opening bracket")
#             text = "[" + text
#         if not text.strip().endswith("]"):
#             print(f"[FIX_JSON] Adding closing bracket")
#             text = text + "]"

#         print(f"[FIX_JSON] Repair complete, final length: {len(text)}")
#         print(f"[FIX_JSON] Fixed first 100 chars: {text[:100]}...")
#         return text

#     def _extract_slide_objects(self, text: str) -> List[Dict]:
#         """Extract slide objects using regex when JSON parsing fails"""
#         print(f"[EXTRACT] Starting regex extraction of slide objects")
#         print(f"[EXTRACT] Text length: {len(text)}")
#         slide_objects = []

#         # Strategy 1: Look for complete slide objects with slide numbers
#         print(f"[EXTRACT] Strategy 1: Looking for complete slide objects with slide numbers...")
#         pat1 = r'\{\s*"slide"\s*:\s*\d+.*?\}'
#         matches1 = re.findall(pat1, text, flags=re.DOTALL)
#         print(f"[EXTRACT] Strategy 1: Found {len(matches1)} potential matches")

#         for i, match in enumerate(matches1, 1):
#             try:
#                 obj = json.loads(match)
#                 if "title" in obj and "bullets" in obj:
#                     slide_objects.append(obj)
#                     print(f"[EXTRACT]   Match {i}: Valid slide - '{obj.get('title', 'N/A')[:30]}...'")
#                 else:
#                     print(f"[EXTRACT]   Match {i}: Invalid - missing title or bullets")
#             except Exception as e:
#                 print(f"[EXTRACT]   Match {i}: Parse error - {e}")
#                 continue
        
#         # Strategy 2: Look for any object with title and bullets (for single slide responses)
#         if not slide_objects:
#             print(f"[EXTRACT] Strategy 2: Looking for objects with title and bullets...")
#             pat2 = r'\{\s*"title"\s*:.*?\}'
#             matches2 = re.findall(pat2, text, flags=re.DOTALL)
#             print(f"[EXTRACT] Strategy 2: Found {len(matches2)} potential matches")

#             for i, match in enumerate(matches2, 1):
#                 try:
#                     obj = json.loads(match)
#                     if "title" in obj and "bullets" in obj:
#                         # Add slide number if missing
#                         if "slide" not in obj:
#                             obj["slide"] = 1
#                             print(f"[EXTRACT]   Match {i}: Valid, added slide number")
#                         slide_objects.append(obj)
#                         print(f"[EXTRACT]   Match {i}: Valid slide - '{obj.get('title', 'N/A')[:30]}...'")
#                     else:
#                         print(f"[EXTRACT]   Match {i}: Invalid - missing required fields")
#                 except Exception as e:
#                     print(f"[EXTRACT]   Match {i}: Parse error - {e}")
#                     continue
        
#         # Strategy 3: Find JSON array in text and extract from it
#         if not slide_objects:
#             print(f"[EXTRACT] Strategy 3: Looking for JSON array in text...")
#             array_start = text.find('[')
#             array_end = text.rfind(']') + 1

#             if array_start != -1 and array_end > array_start:
#                 print(f"[EXTRACT] Found array brackets at positions {array_start} to {array_end}")
#                 try:
#                     array_text = text[array_start:array_end]
#                     print(f"[EXTRACT] Extracted array text length: {len(array_text)}")
#                     parsed_array = json.loads(array_text)

#                     if isinstance(parsed_array, list):
#                         print(f"[EXTRACT] Successfully parsed array with {len(parsed_array)} items")
#                         valid_count = 0
#                         for item in parsed_array:
#                             if isinstance(item, dict) and "title" in item and "bullets" in item:
#                                 slide_objects.append(item)
#                                 valid_count += 1
#                                 print(f"[EXTRACT]   Item {valid_count}: Valid slide - '{item.get('title', 'N/A')[:30]}...'")
#                         print(f"[EXTRACT] Extracted {valid_count} valid slides from array")
#                     else:
#                         print(f"[EXTRACT] Parsed result is not a list")
#                 except Exception as e:
#                     print(f"[EXTRACT] Array parsing failed: {e}")
#             else:
#                 print(f"[EXTRACT] No valid array brackets found in text")

#         print(f"[EXTRACT] Total slides extracted: {len(slide_objects)}")
#         return slide_objects

#     def create_document_prompt(self, topic: str, context: str, num_slides: int, tone: str = "concise", bullet_count: int = 4, user_prompt: str = "") -> str:
#         """Create prompt for document-based generation (tone-aware)"""
#         _tone = self._resolve_tone(tone)
#         return render_document_prompt(topic, context, num_slides, _tone, bullet_count=bullet_count, user_prompt=user_prompt)

#     def create_fallback_prompt(self, topic: str, num_slides: int, tone: str = "concise", bullet_count: int = 4, user_prompt: str = "") -> str:
#         """Create fallback prompt when no document content (tone-aware)"""
#         _tone = self._resolve_tone(tone)
#         return render_fallback_prompt(topic, num_slides, _tone, bullet_count=bullet_count, user_prompt=user_prompt)

#     def create_single_slide_prompt(self, topic: str, context: str, slide_focus: str, tone: str = "concise", bullet_count: int = 4) -> str:
#         """Create prompt for single slide generation (tone-aware)"""
#         _tone = self._resolve_tone(tone)
#         if context:
#             return render_single_slide_prompt(slide_focus, context, _tone, bullet_count=bullet_count)
#         else:
#             return render_single_slide_fallback_prompt(slide_focus, _tone, bullet_count=bullet_count)

#     def create_single_slide_regeneration_prompt(
#         self,
#         topic: str,
#         context: str,
#         slide_focus: str,
#         current_slide: Optional[Dict] = None,
#         user_prompt: Optional[str] = None,
#         tone: str = "concise",
#         bullet_count: int = 4,
#     ) -> str:
#         """
#         Enhanced prompt for single slide regeneration with user customization
#         (schema-only; JSON-mode friendly)
#         """
#         _tone = self._resolve_tone(tone)

#         # Build content sources - prioritize current slide content when available
#         content_sources = ""
#         has_current_slide = current_slide is not None and current_slide.get('bullets')
#         has_document_context = context and context.strip()

#         if has_current_slide:
#             bullets_str = "\n".join([f"- {b}" for b in current_slide.get('bullets', [])])
#             old_bullet_count = len(current_slide.get('bullets', []))
#             content_sources += f"""Current Slide Content (Primary Source):
# Title: {current_slide.get('title', 'N/A')}
# Bullets ({old_bullet_count} bullets):
# {bullets_str}

# """

#         if has_document_context:
#             content_sources += f"""Document Content (Additional Context):
# {context}

# """

#         # CRITICAL FIX: Restructure prompt to prioritize user requests over document content
#         if user_prompt:
#             # User request takes priority - use documents to support the request
#             base_prompt = f"""PRIORITY TASK: Create exactly 1 slide about "{slide_focus}" focused on the user's specific request below.

# 🎯 USER'S PRIMARY REQUEST:
# {user_prompt}

# Your task is to create content that directly addresses this request using the available sources below.

# {content_sources}Tone: {_tone.name}
# Tone guidance: {_tone.description}
# Bullet length: {_tone.bullet_min_len}–{_tone.bullet_max_len} characters

# CRITICAL: The user's request "{user_prompt}" should be the PRIMARY FOCUS. Use document content and current slide content to support and answer this specific request, not to provide generic information.
# """
#         else:
#             # No user request - standard slide generation
#             base_prompt = f"""Create exactly 1 slide about "{slide_focus}" using the available content sources below.

# {content_sources}Tone: {_tone.name}
# Tone guidance: {_tone.description}
# Bullet length: {_tone.bullet_min_len}–{_tone.bullet_max_len} characters
# """

#         # Handle bullet count changes
#         if has_current_slide and current_slide is not None:
#             old_bullet_count = len(current_slide.get('bullets', []))
#             if old_bullet_count != bullet_count:
#                 base_prompt += f"""

# IMPORTANT: The current slide has {old_bullet_count} bullets, but you must generate EXACTLY {bullet_count} bullets for the new version.
# """

#         # Reinforce user request priority if provided
#         if user_prompt:
#             base_prompt += f"""

# FINAL REMINDER: Your response must directly address the user's request: "{user_prompt}"
# Generate EXACTLY {bullet_count} bullets that focus on this specific request.
# """

#         # Schema-only output requirements with user-request-prioritized content rules
#         content_rules = ""
#         if user_prompt:
#             # User request provided - prioritize it regardless of content sources
#             if has_current_slide and has_document_context:
#                 content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' using both current slide content and document content as supporting evidence."
#             elif has_current_slide and not has_document_context:
#                 content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' by modifying/enhancing the current slide content accordingly."
#             elif has_document_context and not has_current_slide:
#                 content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' using information from the document content as supporting evidence."
#             else:
#                 content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' using general knowledge. Provide conceptual information without inventing specific numbers, dates, or statistics. Focus on well-known, verifiable facts only."
#         else:
#             # No user request - standard content rules
#             if has_current_slide and has_document_context:
#                 content_rules = "- Use both current slide content and document content together to create comprehensive information."
#             elif has_current_slide and not has_document_context:
#                 content_rules = "- Use the current slide content as foundation for the slide."
#             elif has_document_context and not has_current_slide:
#                 content_rules = "- Use information from the document content; do not invent facts not supported by the document."
#             else:
#                 content_rules = "- Generate general, educational content about the topic. Use only well-known, publicly verifiable information. DO NOT invent specific numbers, dates, statistics, or detailed facts. Keep content high-level and conceptual."

#         base_prompt += f"""
# Output requirements:
# - Return only a JSON array with exactly 1 slide object.
# - The slide object must include:
#   - "slide": 1
#   - "type": "bullet-points"
#   - "title": concise string related to {slide_focus} (MAXIMUM 4 WORDS)
#   - "bullets": array of exactly {bullet_count} strings, each between {_tone.bullet_min_len} and {_tone.bullet_max_len} characters

# Rules:
# {content_rules}
# - Prefer concrete numbers, dates, and named entities when available from any content source.
# - No markdown, no code fences, no prose, no examples.
# - Do not include anything before or after the JSON array.

# Respond with the JSON array only.
# """
#         return base_prompt


#     # ----------------------------
#     # Parsing
#     # ----------------------------
#     def parse_slides_simple(self, response: str) -> Dict[str, Any]:
#         """
#         Layer 2: Enhanced manual parsing with recovery strategies
#         Uses 3-step process: clean → repair → extract
#         """
#         print(f"[PARSE] Starting response parsing")
#         print(f"[PARSE] Response length: {len(response)} chars")
#         print(f"[PARSE] Response preview (first 300 chars): {response[:300]}...")

#         try:
#             # Layer 2a: Basic response cleaning
#             print(f"[PARSE] Layer 2a: Cleaning response...")
#             response = response.strip()
#             print(f"[PARSE] Response cleaned, length after strip: {len(response)}")

#             # Try normal JSON parsing first
#             print(f"[PARSE] Attempting direct JSON parsing...")
#             try:
#                 parsed = json.loads(response)
#                 print(f"[PARSE] JSON parsing successful, type: {type(parsed).__name__}")

#                 # Single object → wrap
#                 if isinstance(parsed, dict):
#                     print(f"[PARSE] Parsed as dict, checking structure...")
#                     if "title" in parsed and "bullets" in parsed:
#                         print(f"[PARSE] Valid slide object found, wrapping in array")
#                         print(f"[PARSE] Title: {parsed.get('title', 'N/A')}")
#                         print(f"[PARSE] Bullets count: {len(parsed.get('bullets', []))}")
#                         return {"success": True, "slides": [parsed]}
#                     else:
#                         print(f"[PARSE] Invalid dict structure - missing required fields")
#                         print(f"[PARSE] Dict keys: {list(parsed.keys())}")
#                         return {"success": False, "error": "Invalid slide object structure"}

#                 # Normal array
#                 if isinstance(parsed, list) and parsed:
#                     print(f"[PARSE] Parsed as list with {len(parsed)} items")
#                     print(f"[PARSE] First item type: {type(parsed[0]).__name__ if parsed else 'N/A'}")
#                     return {"success": True, "slides": parsed}

#                 print(f"[PARSE] Invalid format - not dict or non-empty list")
#                 return {"success": False, "error": "Invalid format: expected array or slide object"}

#             except json.JSONDecodeError as e:
#                 print(f"[PARSE] JSON parse failed: {e}")
#                 print(f"[PARSE] Error position: line {e.lineno}, column {e.colno}")
#                 print(f"[PARSE] Response length: {len(response)}")
#                 print(f"[PARSE] First 200 chars: {response[:200]}")
                
#                 # Layer 2b: Attempt JSON repair
#                 print(f"[PARSE] Layer 2b: Attempting JSON repair...")
#                 try:
#                     repaired = self._fix_json_syntax(response)
#                     print(f"[PARSE] JSON syntax fixed, attempting to parse repaired version...")
#                     print(f"[PARSE] Repaired length: {len(repaired)}")
#                     parsed = json.loads(repaired)
#                     if isinstance(parsed, list) and parsed:
#                         print(f"[PARSE] JSON repair successful, recovered {len(parsed)} slides")
#                         return {"success": True, "slides": parsed}
#                     else:
#                         print(f"[PARSE] Repaired JSON parsed but invalid structure")
#                 except Exception as repair_error:
#                     print(f"[PARSE] JSON repair failed: {repair_error}")
#                     print(f"[PARSE] Repair error type: {type(repair_error).__name__}")

#                 # Layer 2c: Extract slide objects with regex
#                 print(f"[PARSE] Layer 2c: Attempting regex extraction...")
#                 try:
#                     extracted_slides = self._extract_slide_objects(response)
#                     if extracted_slides:
#                         print(f"[PARSE] Regex extraction successful, recovered {len(extracted_slides)} slides")
#                         for i, slide in enumerate(extracted_slides[:3], 1):
#                             print(f"[PARSE]   Slide {i}: {slide.get('title', 'N/A')[:50]}...")
#                         return {"success": True, "slides": extracted_slides}
#                     else:
#                         print(f"[PARSE] Regex extraction found no valid slides")
#                 except Exception as extract_error:
#                     print(f"[PARSE] Regex extraction failed: {extract_error}")
#                     print(f"[PARSE] Extraction error type: {type(extract_error).__name__}")

#                 print(f"[PARSE] All parsing strategies failed")
#                 return {"success": False, "error": f"All parsing strategies failed. JSON error: {str(e)}"}

#         except Exception as e:
#             print(f"[PARSE] Unexpected parsing error: {e}")
#             print(f"[PARSE] Error type: {type(e).__name__}")
#             return {"success": False, "error": f"Parsing error: {str(e)}"}

#     # ----------------------------
#     # Validation
#     # ----------------------------
#     def validate_simple(self, slides: List[Dict], tone: str = "concise", bullet_count: Optional[int] = None) -> List[Dict]:
#         """Validate and fix slide structure. Enforce dynamic bullet count and tone-specific length limits."""
#         fixed_slides = []
        
#         # Get tone-specific limits
#         tone_spec = self._resolve_tone(tone)
#         min_len = tone_spec.bullet_min_len
#         max_len = tone_spec.bullet_max_len

#         for i, slide in enumerate(slides, 1):
#             # Ensure required fields exist
#             if "slide" not in slide:
#                 slide["slide"] = i
#             if "type" not in slide:
#                 slide["type"] = DEFAULT_SLIDE_STRUCTURE["type"]
#             if "title" not in slide:
#                 slide["title"] = f"Slide {i}"
#             if "bullets" not in slide or not isinstance(slide["bullets"], list):
#                 # Use requested bullet count or default
#                 target_bullets = bullet_count if bullet_count else DEFAULT_BULLET_COUNT
#                 slide["bullets"] = ["TBD"] * target_bullets

#             bullets = slide["bullets"]

#             # Determine target bullet count for this slide
#             # Priority: 1) explicit bullet_count param, 2) existing bullet count, 3) default
#             if bullet_count is not None:
#                 target_bullets = bullet_count
#             elif len(bullets) > 0 and bullets[0] != "TBD":
#                 # Preserve existing non-TBD bullet count
#                 target_bullets = len(bullets)
#             else:
#                 target_bullets = DEFAULT_BULLET_COUNT
            
#             # Ensure bullet count is within global limits
#             target_bullets = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, target_bullets))

#             # Adjust bullet count to match target
#             while len(bullets) < target_bullets:
#                 bullets.append("TBD")
#             if len(bullets) > target_bullets:
#                 bullets = bullets[:target_bullets]
            
#             # Remove aggressive truncation - rely on prompt engineering for length control
#             # The prompts already specify exact character limits, so validation truncation is unnecessary
#             # and causes abrupt mid-sentence cuts. Let the LLM handle length constraints naturally.

#             slide["bullets"] = bullets
#             fixed_slides.append(slide)

#         return fixed_slides

#     # ----------------------------
#     # AI-Fill Helper (micro-retrieval → guarded fallback → pad)
#     # ----------------------------
#     def _ai_fill_missing_slides(
#         self,
#         slides: List[Dict[str, Any]],
#         topic: str,
#         num_slides: int,
#         file_paths: Optional[List[str]],
#         model_role: str = "primary",
#         max_attempts_per_slide: int = 1,
#         tone: str = "concise",
#         bullet_count: int = 4,
#     ) -> List[Dict[str, Any]]:
#         """
#         Try to replace 'TBD' padding with AI-generated slides, safely.
#         Strategy:
#           - Ensure exact count first (truncate/pad with 'TBD')
#           - For each 'TBD' slide, attempt per-slide retrieval (desired_slides=1)
#           - If context still weak, use guarded topic-only fallback (no fabricated numbers/dates)
#           - If generation/parse fails, keep 'TBD'
#         """

#         def _needs_refill(slide: Dict[str, Any]) -> bool:
#             bullets = slide.get("bullets", [])
#             return any(b.strip().upper() == "TBD" for b in bullets) or len(bullets) < bullet_count

#         def _make_pad(i: int) -> Dict[str, Any]:
#             return {
#                 "slide": i,
#                 "type": DEFAULT_SLIDE_STRUCTURE["type"],
#                 "title": f"Slide {i}",
#                 "bullets": ["TBD"] * bullet_count,
#                 "source": "fallback-pad",
#             }

#         llm = self._get_model(model_role)

#         # Enforce target length (we'll try to replace pads next)
#         if len(slides) > num_slides:
#             slides = slides[:num_slides]
#         while len(slides) < num_slides:
#             slides.append(_make_pad(len(slides) + 1))

#         # Check if we already have enough valid slides - if so, skip AI fill entirely
#         valid_slides_count = sum(1 for slide in slides if not _needs_refill(slide))
#         if valid_slides_count >= num_slides:
#             print(f"✅ Already have {valid_slides_count} valid slides out of {num_slides} requested - skipping AI fill to prevent duplicates")
#             return slides[:num_slides]

#         # Avoid duplicates: pass covered titles as hint
#         covered_titles = [s.get("title", "").strip() for s in slides if s.get("title")]
#         covered_hint = "; ".join([t for t in covered_titles if t])

#         for idx in range(num_slides):
#             s_idx = idx + 1
#             slide = slides[idx]
#             if not _needs_refill(slide):
#                 continue

#             focus = slide.get("title") or f"{topic} — Additional coverage (slide {s_idx})"

#             # Per-slide retrieval (tight) - Use None to force cache usage
#             ctx = ""
#             try:
#                 # Pass None instead of file_paths to use cached vectorstore
#                 ctx = self.retrieval_engine.enhanced_extract_document_context(
#                     None, topic, focus, desired_slides=1,
#                     bullet_count=bullet_count, user_prompt=None
#                 )
#             except ValueError as e:
#                 # No cache available - try with file_paths if provided
#                 if file_paths:
#                     ctx = self.retrieval_engine.enhanced_extract_document_context(
#                         file_paths, topic, focus, desired_slides=1,
#                         bullet_count=bullet_count, user_prompt=None
#                     )

#             # Get tone specifications
#             tone_spec = self._resolve_tone(tone)
            
#             # Guardrails with tone enforcement
#             guard = (
#                 "Rules:\n"
#                 f"- Each bullet MUST be between {tone_spec.bullet_min_len} and {tone_spec.bullet_max_len} characters.\n"
#                 f"- Generate EXACTLY {bullet_count} bullets, not more, not less.\n"
#                 "- Do NOT invent statistics, dates, quotes, names, or citations.\n"
#                 "- If the document context lacks specifics, write qualitative, general bullets.\n"
#                 "- Avoid repeating content already covered: " + covered_hint + "\n"
#                 "- No placeholders like 'Additional point related to ...'.\n"
#                 "- Respond with the JSON array only."
#             )

#             # Use proper prompt templates with few-shot examples
#             if ctx:
#                 prompt = render_single_slide_prompt(focus, ctx, tone_spec, bullet_count=bullet_count)
#             else:
#                 prompt = render_single_slide_fallback_prompt(focus, tone_spec, bullet_count=bullet_count)

#             # Try a few times to get a clean slide
#             attempt = 0
#             new_slide = None
#             while attempt < max_attempts_per_slide and new_slide is None:
#                 attempt += 1
#                 try:
#                     resp = llm.invoke(prompt)
#                     parsed = self.parse_slides_simple(resp.content)
#                     if parsed["success"]:
#                         candidate = self.validate_simple(parsed["slides"], tone=tone, bullet_count=DEFAULT_SLIDE_STRUCTURE.get("default_bullets", DEFAULT_BULLET_COUNT))[0]
#                         candidate["slide"] = s_idx
#                         if all(b.strip() and b.strip().upper() != "TBD" for b in candidate.get("bullets", [])):
#                             new_slide = candidate
#                             break
#                 except Exception:
#                     pass

#             if new_slide:
#                 print(f"[AI_FILL]   Slide {s_idx}: Successfully generated after {attempt} attempts")
#                 print(f"[AI_FILL]   Slide {s_idx}: Title = '{new_slide.get('title', 'N/A')}'")
#                 slides[idx] = new_slide
#             else:
#                 print(f"[AI_FILL]   Slide {s_idx}: All attempts failed, using padding slide")
#                 slides[idx] = _make_pad(s_idx)

#         print(f"[AI_FILL] AI fill process complete")
#         final_valid = sum(1 for slide in slides if not _needs_refill(slide))
#         print(f"[AI_FILL] Final result: {final_valid}/{len(slides)} slides are valid")
#         print(f"[AI_FILL] Returning {len(slides)} slides")
#         return slides

#     # ----------------------------
#     # Layer 3: Per-slide fallback generation
#     # ----------------------------
#     def _generate_slides_individually(
#         self,
#         topic: str,
#         file_paths: Optional[List[str]],
#         num_slides: int,
#         model_role: str = "primary",
#         tone: str = "concise",
#     ) -> Dict[str, Any]:
#         """
#         Layer 3: Generate slides one by one when bulk parsing fails
#         Guaranteed to work but slower (num_slides * LLM calls)
#         """
#         print(f"🔄 Layer 3: Generating {num_slides} slides individually (slow but guaranteed)")
        
#         # Create slide titles first to maintain coherence
#         slide_titles = [
#             f"Introduction to {topic}",
#             f"Key Concepts in {topic}",
#             f"Methodology and Approach",
#             f"Results and Findings", 
#             f"Applications and Benefits",
#             f"Challenges and Limitations",
#             f"Future Directions",
#             f"Case Studies",
#             f"Best Practices",
#             f"Implementation Strategy",
#             f"Technical Details",
#             f"Performance Analysis",
#             f"Comparative Analysis", 
#             f"Industry Impact",
#             f"Research Implications",
#             f"Practical Considerations",
#             f"Tools and Technologies",
#             f"Risk Assessment",
#             f"Success Metrics",
#             f"Conclusion and Summary"
#         ]
        
#         # Ensure we have enough titles
#         while len(slide_titles) < num_slides:
#             slide_titles.append(f"Additional Topic {len(slide_titles) + 1}")
        
#         slides = []
#         successful_slides = 0
        
#         for i in range(num_slides):
#             slide_title = slide_titles[i]
#             print(f"🔄 Generating slide {i+1}/{num_slides}: {slide_title}")
            
#             # Use per-slide context extraction
#             context = ""
#             if file_paths:
#                 context = self.retrieval_engine.enhanced_extract_document_context(
#                     file_paths, topic, slide_title, desired_slides=1,
#                     bullet_count=DEFAULT_SLIDE_STRUCTURE.get("default_bullets", DEFAULT_BULLET_COUNT),
#                     user_prompt=None
#                 )
            
#             # Generate single slide
#             single_slide_result = self.regenerate_single_slide(
#                 slide_number=i+1,
#                 slide_title=slide_title,
#                 topic=topic,
#                 file_paths=file_paths,
#                 model_role=model_role,
#                 tone=tone
#             )
            
#             if single_slide_result["success"]:
#                 slides.append(single_slide_result["slide"])
#                 successful_slides += 1
#             else:
#                 # Create fallback slide if individual generation fails
#                 fallback_slide = {
#                     "slide": i + 1,
#                     "type": "bullet-points",
#                     "title": slide_title,
#                     "bullets": [
#                         f"Key aspect of {topic}",
#                         f"Important consideration for {slide_title.lower()}",
#                         f"Relevant detail about the topic",
#                         f"Supporting information"
#                     ]
#                 }
#                 slides.append(fallback_slide)
        
#         print(f"✅ Layer 3 complete: {successful_slides}/{num_slides} slides generated successfully")
        
#         return {
#             "success": True,
#             "slides": slides,
#             "total_slides": len(slides),
#             "requested_slides": num_slides,
#             "approach": "individual_slide_generation",
#             "topic": topic,
#             "model_used": self.models.get(model_role, "unknown"),
#             "model_role": model_role,
#             "tone": tone,
#             "generation_method": "per_slide_fallback",
#             "individual_success_rate": f"{successful_slides}/{num_slides}",
#             "context_length": 0  # Individual context lengths vary
#         }

#     # ----------------------------
#     # Main flows
#     # ----------------------------
#     def _generate_slides_direct(self, prompt: str, model_role: str = "primary") -> Dict[str, Any]:
#         """
#         Generate slides using direct LLM call and manual parsing (simplified approach)
#         """
#         try:
#             llm = self._get_model(model_role)
#             response = llm.invoke(prompt)
            
#             # Ensure we have a string to parse
#             content = response.content if hasattr(response, 'content') else str(response)
            
#             # Direct manual parsing - always works
#             parse_result = self.parse_slides_simple(content)
            
#             if parse_result.get("success") and parse_result.get("slides"):
#                 slides = parse_result["slides"]
#                 return {
#                     "success": True,
#                     "slides": slides,
#                     "method": "direct_manual_parsing",
#                     "total_slides": len(slides)
#                 }
#             else:
#                 return {
#                     "success": False,
#                     "error": parse_result.get("error", "No valid slides found in response"),
#                     "method": "direct_manual_parsing"
#                 }
                
#         except Exception as e:
#             return {
#                 "success": False,
#                 "error": str(e),
#                 "method": "direct_manual_parsing"
#             }

#     def generate_presentation(
#         self,
#         topic: str,
#         file_paths: Optional[List[str]] = None,
#         num_slides: int = 6,
#         model_role: str = "primary",
#         tone: str = "concise",
#         use_structured_output: bool = True,
#         user_prompt: Optional[str] = None,
#         # bullet_count: int = 4,  # Now using default internally
#     ) -> Dict[str, Any]:
#         """
#         Main generation method for endpoint integration
#         - Adaptive retrieval scaling + sufficiency gating
#         - Tone-aware prompts
#         - Structured output path with fallback parser
#         - Exact slide-count enforcement via AI-fill
#         - Optional user prompt for custom instructions
#         """

#         # ===== HANDLE TOPIC EXTRACTION =====
#         original_topic = topic  # Store original for reference

#         # Check if topic is empty or generic
#         if not topic or topic.strip() == "" or topic.lower() in ["presentation", "document-based presentation"]:
#             print(f"📋 Topic empty or generic: '{topic}'")

#             if user_prompt:
#                 # Extract topic from user instructions
#                 print(f"📝 Extracting topic from user prompt...")
#                 topic = self.extract_topic_from_prompt(user_prompt)
#                 print(f"✅ Extracted topic: '{topic}'")

#             elif file_paths:
#                 # Use generic document-based title
#                 topic = "Document-based Presentation"
#                 print(f"📄 Using document-based topic")

#             else:
#                 # Final fallback
#                 topic = "Presentation"
#                 print(f"⚠️ Using fallback topic")

#         # ===== SAFETY CHECK =====
#         print(f"\n🛡️ [SAFETY CHECK] Validating topic and user prompt...")
#         safety_result = self._check_topic_safety(topic, user_prompt)

#         if not safety_result["is_safe"]:
#             print(f"❌ [SAFETY CHECK FAILED] Topic deemed unsafe")
#             return {
#                 "success": False,
#                 "error": safety_result["message"],
#                 "error_type": "SAFETY_VIOLATION",
#                 "slides": [],
#                 "total_slides": 0,
#                 "approach": "blocked",
#                 "topic": topic
#             }
#         print(f"✅ [SAFETY CHECK PASSED] Topic is safe to proceed")

#         # ===== EXTRACT KEYWORDS FOR ENHANCED RETRIEVAL =====
#         keywords = {}
#         if topic or user_prompt or file_paths:
#             print(f"🎯 Extracting keywords for enhanced retrieval...")
#             keywords = self.extract_keywords_from_sources(
#                 topic=topic,
#                 user_prompt=user_prompt,
#                 file_paths=file_paths
#             )

#         # ===== HANDLE CUSTOM STRUCTURE =====
#         custom_structure = None

#         if user_prompt:
#             print(f"🎯 User prompt provided: '{user_prompt[:100]}...'")

#             # Always try to generate custom structure when user_prompt exists
#             print(f"📋 Generating custom structure from user instructions...")
#             custom_structure = self._generate_custom_structure(
#                 topic=topic,
#                 user_prompt=user_prompt,
#                 num_slides=num_slides,
#                 file_paths=file_paths
#             )

#             if custom_structure:
#                 print(f"✅ Custom structure created with {len(custom_structure)} slides")

#                 # Use specialized generation for custom structure
#                 return self._generate_with_custom_structure(
#                     topic=topic,
#                     structure=custom_structure,
#                     file_paths=file_paths,
#                     num_slides=num_slides,
#                     model_role=model_role,
#                     tone=tone,
#                     user_prompt=user_prompt,
#                     bullet_count=DEFAULT_BULLET_COUNT,
#                     keywords=keywords
#                 )
#             else:
#                 print(f"⚠️ Could not generate custom structure, using standard generation")

#         # Continue with existing generation code...
#         # ===== END TOPIC/STRUCTURE HANDLING =====

#         # Extract document context using enhanced retrieval engine (scaled to ask)
#         context = ""
#         bullet_count = DEFAULT_BULLET_COUNT  # Use default internally

#         if file_paths:
#             # Create enhanced search query with keywords
#             search_topic = topic
#             if keywords:
#                 # Add top 3 keywords to search for better targeting
#                 top_keywords = list(keywords.keys())[:3]
#                 search_topic = f"{topic} {' '.join(top_keywords)}"
#                 print(f"  🔎 Enhanced search: {search_topic}")

#             context = self.retrieval_engine.enhanced_extract_document_context(
#                 file_paths,
#                 main_topic=topic,
#                 slide_topic=search_topic,  # Enhanced with keywords
#                 desired_slides=num_slides,
#                 bullet_count=bullet_count,
#                 user_prompt=user_prompt
#             )

#         # Adaptive sufficiency
#         use_document_path = self.retrieval_engine.analyze_content_sufficiency(
#             context, desired_slides=num_slides
#         )

#         # Validate bullet count
#         bullet_count = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, bullet_count))
        
#         # Tone-aware prompt with optional user instructions
#         if use_document_path:
#             prompt = self.create_document_prompt(topic, context, num_slides, tone=tone, bullet_count=bullet_count, user_prompt=user_prompt)
#         else:
#             prompt = self.create_fallback_prompt(topic, num_slides, tone=tone, bullet_count=bullet_count, user_prompt=user_prompt)

#         # Direct manual parsing approach (simplified and faster)
#         print(f"🔄 Direct slide generation for topic: {topic}")
#         direct_result = self._generate_slides_direct(prompt, model_role)
        
#         if direct_result.get("success"):
#             slides = direct_result["slides"]
#             # Validate and fill missing slides
#             slides = self.validate_simple(slides, tone=tone, bullet_count=bullet_count)
            
#             # Check if AI fill is actually needed
#             needs_fill = False
#             if len(slides) < num_slides:
#                 needs_fill = True
#             else:
#                 # Check if any slide has TBD or insufficient bullets
#                 for slide in slides[:num_slides]:
#                     bullets = slide.get("bullets", [])
#                     if any(b.strip().upper() == "TBD" for b in bullets) or len(bullets) < bullet_count:
#                         needs_fill = True
#                         break
            
#             if needs_fill:
#                 print(f"🔧 AI fill needed: {len(slides)} slides, target: {num_slides}")
#                 slides = self._ai_fill_missing_slides(
#                     slides=slides,
#                     topic=topic,
#                     num_slides=num_slides,
#                     file_paths=file_paths,
#                     model_role=model_role,
#                     max_attempts_per_slide=1,
#                     tone=tone,
#                     bullet_count=bullet_count,
#                 )
#             else:
#                 print(f"✅ Skipping AI fill: {len(slides)} valid slides already generated")
            
#             return {
#                 "success": True,
#                 "slides": slides,
#                 "total_slides": len(slides),
#                 "requested_slides": num_slides,
#                 "used_fallback": not use_document_path,
#                 "approach": "document" if use_document_path else "ai",
#                 "topic": topic,
#                 "context_length": len(context),
#                 "model_used": self.models.get(model_role, "unknown"),
#                 "model_role": model_role,
#                 "tone": tone,
#                 "bullet_count": bullet_count,
#                 "generation_method": direct_result.get("method", "direct_manual_parsing"),
#             }
#         else:
#             direct_error = direct_result.get('error', 'Unknown generation error')
#             print(f"⚠️ Direct generation failed: {direct_error}, trying legacy parsing")

#         # Legacy fallback (in case direct method fails)
#         llm = self._get_model(model_role)
#         try:
#             response = llm.invoke(prompt)
#         except Exception as e:
#             return {
#                 "success": False,
#                 "error": f"Generation failed: {e}",
#                 "approach": "document" if use_document_path else "ai",
#                 "model_used": self.models.get(model_role, "unknown")
#             }

#         parse_result = self.parse_slides_simple(response.content)
#         if not parse_result["success"]:
#             print(f"🔄 All bulk parsing failed, falling back to Layer 3: per-slide generation")
#             # Layer 3: Per-slide fallback generation (guaranteed but slow)
#             return self._generate_slides_individually(
#                 topic=topic,
#                 file_paths=file_paths,
#                 num_slides=num_slides,
#                 model_role=model_role,
#                 tone=tone
#             )

#         slides = self.validate_simple(parse_result["slides"], tone=tone, bullet_count=bullet_count)
        
#         # Check if AI fill is actually needed
#         needs_fill = False
#         if len(slides) < num_slides:
#             needs_fill = True
#         else:
#             # Check if any slide has TBD or insufficient bullets
#             for slide in slides[:num_slides]:
#                 bullets = slide.get("bullets", [])
#                 if any(b.strip().upper() == "TBD" for b in bullets) or len(bullets) < bullet_count:
#                     needs_fill = True
#                     break
        
#         if needs_fill:
#             print(f"🔧 AI fill needed (legacy path): {len(slides)} slides, target: {num_slides}")
#             slides = self._ai_fill_missing_slides(
#                 slides=slides,
#                 topic=topic,
#                 num_slides=num_slides,
#                 file_paths=file_paths,
#                 model_role=model_role,
#                 max_attempts_per_slide=1,
#                 tone=tone,
#                 bullet_count=bullet_count,
#             )
#         else:
#             print(f"✅ Skipping AI fill (legacy path): {len(slides)} valid slides already generated")

#         return {
#             "success": True,
#             "slides": slides,
#             "total_slides": len(slides),
#             "requested_slides": num_slides,
#             "used_fallback": not use_document_path,
#             "approach": "document" if use_document_path else "ai",
#             "topic": topic,
#             "context_length": len(context),
#             "model_used": self.models.get(model_role, "unknown"),
#             "model_role": model_role,
#             "tone": tone,
#             "bullet_count": bullet_count,
#             "generation_method": "manual_parsing_fallback",
#             "structured_output_status": "failed" if use_structured_output else "not_attempted",
#             "user_prompt_applied": user_prompt is not None,
#             "custom_structure": custom_structure is not None,
#             "original_topic": original_topic,
#         }

#     def _generate_with_custom_structure(
#         self,
#         topic: str,
#         structure: List[Dict[str, str]],
#         file_paths: Optional[List[str]],
#         num_slides: int,
#         model_role: str,
#         tone: str,
#         user_prompt: str,
#         bullet_count: int,
#         keywords: Optional[Dict[str, float]] = None
#     ) -> Dict[str, Any]:
#         """
#         Generate slides following custom structure from user prompt.
#         IMPORTANT: Uses SAME cached vectorstore, only queries change.

#         Args:
#             topic: Presentation topic
#             structure: Custom slide structure
#             file_paths: Document files (uses cache if same)
#             num_slides: Number of slides
#             model_role: Model to use
#             tone: Content tone
#             user_prompt: User instructions
#             bullet_count: Bullets per slide

#         Returns:
#             Generation result dictionary
#         """
#         slides = []
#         total_context_length = 0

#         print(f"🎯 Generating {num_slides} slides with custom structure")

#         for i, slide_spec in enumerate(structure[:num_slides], 1):
#             slide_title = slide_spec.get("title", f"Slide {i}")
#             slide_focus = slide_spec.get("focus", "general information")

#             print(f"  Slide {i}: {slide_title}")

#             # Get targeted context for this specific slide
#             # USES CACHED VECTORSTORE if files haven't changed
#             context = ""
#             if file_paths:
#                 try:
#                     # Create targeted query with slide info and keywords
#                     search_parts = [slide_title, slide_focus]

#                     # Add top keywords to search
#                     if keywords:
#                         top_keywords = list(keywords.keys())[:2]
#                         search_parts.extend(top_keywords)

#                     search_query = " ".join(search_parts)

#                     # This uses CACHED vectorstore, just different query
#                     context = self.retrieval_engine.enhanced_extract_document_context(
#                         file_paths,  # Same files = same cache
#                         main_topic=topic,
#                         slide_topic=search_query,
#                         desired_slides=1,
#                         bullet_count=bullet_count,
#                         user_prompt=None  # No user prompt for adaptive fill
#                     )
#                     total_context_length += len(context) if context else 0
#                 except Exception as e:
#                     print(f"    ⚠️ Could not get context: {e}")

#             # Generate slide with specific focus
#             slide = self._generate_focused_slide(
#                 slide_number=i,
#                 slide_title=slide_title,
#                 slide_focus=slide_focus,
#                 topic=topic,
#                 context=context,
#                 tone=tone,
#                 bullet_count=bullet_count,
#                 model_role=model_role,
#                 user_instructions=user_prompt
#             )

#             if slide:
#                 slides.append(slide)
#             else:
#                 # Fallback slide if generation fails
#                 slides.append({
#                     "slide": i,
#                     "type": "bullet-points",
#                     "title": slide_title,
#                     "bullets": [f"Point about {slide_focus}"] * bullet_count
#                 })

#         return {
#             "success": True,
#             "slides": slides,
#             "total_slides": len(slides),
#             "requested_slides": num_slides,
#             "approach": "custom-structured",
#             "topic": topic,
#             "context_length": total_context_length,
#             "model_used": self.models.get(model_role, "unknown"),
#             "model_role": model_role,
#             "tone": tone,
#             "bullet_count": bullet_count,
#             "custom_structure": True,
#             "user_prompt_applied": True
#         }

#     def _generate_focused_slide(
#         self,
#         slide_number: int,
#         slide_title: str,
#         slide_focus: str,
#         topic: str,
#         context: str,
#         tone: str,
#         bullet_count: int,
#         model_role: str,
#         user_instructions: str
#     ) -> Optional[Dict]:
#         """
#         Generate a single slide with specific focus from user instructions.

#         Returns formatted slide dict or None on failure.
#         """
#         tone_spec = self._resolve_tone(tone)

#         focused_prompt = f"""Create exactly 1 slide for a presentation.

# Presentation Topic: {topic}
# Slide {slide_number} Title: {slide_title}
# Slide Focus: {slide_focus}
# User Requirements: {user_instructions}

# {f"Relevant Document Content: {context[:1500]}" if context else '''IMPORTANT: No document provided.

# Generate ONLY general, educational, conceptual content.'''}

# Tone: {tone_spec.name}
# Bullet length: {tone_spec.bullet_min_len}-{tone_spec.bullet_max_len} characters

# Create a slide that:
# 1. Uses the title: "{slide_title}" (KEEP SLIDE TITLE 4 WORDS OR LESS)
# 2. Focuses on: {slide_focus}
# 3. Addresses user requirements
# 4. Has exactly {bullet_count} bullet points
# 5. {"Uses ONLY factual information from the document content above" if context else "CRITICAL: Use ONLY general concepts. NEVER use specific numbers, percentages, dates, dollar amounts, or equipment quantities"}

# Return ONLY a JSON array with 1 slide object:
# [{{"slide": {slide_number}, "type": "bullet-points", "title": "{slide_title}", "bullets": ["point1", "point2", ...]}}]

# Return only the JSON, no other text."""

#         llm = self._get_model(model_role)

#         try:
#             response = llm.invoke(focused_prompt)
#             parse_result = self.parse_slides_simple(response.content)

#             if parse_result.get("success") and parse_result.get("slides"):
#                 slide = parse_result["slides"][0]
#                 slide["slide"] = slide_number
#                 slide["title"] = slide_title  # Ensure correct title

#                 # Validate bullet count
#                 if "bullets" in slide:
#                     bullets = slide["bullets"]
#                     while len(bullets) < bullet_count:
#                         bullets.append(f"Additional point about {slide_focus}")
#                     if len(bullets) > bullet_count:
#                         bullets = bullets[:bullet_count]
#                     slide["bullets"] = bullets

#                 return slide

#         except Exception as e:
#             print(f"     Failed to generate slide {slide_number}: {e}")

#         return None

#     def extract_keywords_from_sources(
#         self,
#         topic: str,
#         user_prompt: Optional[str],
#         file_paths: Optional[List[str]]
#     ) -> Dict[str, float]:
#         """
#         Extract and weight keywords from multiple sources using LLM.
#         Uses AI to extract keywords rather than hardcoded lists.

#         Args:
#             topic: Presentation topic
#             user_prompt: User's custom instructions
#             file_paths: Document paths (uses cache if exists)

#         Returns:
#             Dictionary of keywords with weights (0-1 scale)
#         """
#         keywords = {}

#         print(f" Extracting keywords from sources...")

#         # ===== SOURCE 1: Topic Keywords (weight: 0.3) =====
#         if topic and topic.strip():
#             # Simple extraction from topic
#             topic_words = []
#             for word in topic.replace('-', ' ').replace('_', ' ').split():
#                 word = word.lower().strip()
#                 if len(word) > 3 and word.isalpha():
#                     topic_words.append(word)
#                     keywords[word] = 0.3

#             if topic_words:
#                 print(f"   Topic keywords: {topic_words[:5]}")

#         # ===== SOURCE 2: User Prompt Keywords (weight: 0.5) =====
#         if user_prompt:
#             try:
#                 # Use LLM to extract keywords intelligently
#                 llm = self._get_model("primary")

#                 extraction_prompt = f"""Extract 5-8 important keywords from this instruction:

# "{user_prompt}"

# Return ONLY comma-separated keywords, nothing else.
# Focus on: main topics, technical terms, specific requirements.

# Keywords:"""

#                 response = llm.invoke(extraction_prompt)
#                 extracted_terms = response.content.strip().lower()

#                 # Parse the response
#                 terms = [term.strip() for term in extracted_terms.split(',')]

#                 prompt_keywords = []
#                 for term in terms[:8]:
#                     if len(term) > 2 and len(term) < 20:  # Basic validation
#                         # Clean the term
#                         clean_term = ''.join(c for c in term if c.isalnum() or c.isspace()).strip()
#                         if clean_term:
#                             keywords[clean_term] = keywords.get(clean_term, 0) + 0.5
#                             prompt_keywords.append(clean_term)

#                 if prompt_keywords:
#                     print(f"  💬 Prompt keywords: {prompt_keywords[:8]}")

#             except Exception as e:
#                 print(f"  ⚠️ LLM extraction failed, using fallback: {e}")
#                 # Fallback: Simple extraction
#                 import re

#                 # Look for quoted phrases
#                 quoted = re.findall(r'"([^"]+)"', user_prompt)
#                 for phrase in quoted:
#                     words = phrase.lower().split()
#                     for word in words[:3]:
#                         if len(word) > 3:
#                             keywords[word] = keywords.get(word, 0) + 0.5

#                 # Look for words after "focus on", "emphasize"
#                 focus_patterns = [
#                     r'(?:focus on|emphasize|highlight|concentrate on|specifically)\s+([^,\.]+)',
#                 ]

#                 for pattern in focus_patterns:
#                     matches = re.findall(pattern, user_prompt.lower())
#                     for match in matches:
#                         focus_words = match.split()[:3]
#                         for word in focus_words:
#                             if len(word) > 3 and word.isalpha():
#                                 keywords[word] = keywords.get(word, 0) + 0.5

#         # ===== SOURCE 3: Document Keywords (weight: 0.2) =====
#         if file_paths:
#             try:
#                 # Get sample from cached documents
#                 sample = self.retrieval_engine.extract_document_context(
#                     file_paths,  # Uses cache if same files
#                     topic if topic else "content",
#                     desired_slides=1
#                 )

#                 if sample and len(sample) > 50:
#                     # Use simple frequency analysis
#                     sample_lower = sample[:500].lower()
#                     words = sample_lower.split()

#                     # Count frequencies
#                     word_freq = {}
#                     for word in words:
#                         clean_word = ''.join(c for c in word if c.isalnum())
#                         if len(clean_word) > 4:
#                             word_freq[clean_word] = word_freq.get(clean_word, 0) + 1

#                     # Get top frequency words
#                     sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)

#                     # Skip very common words
#                     skip_words = {'would', 'could', 'should', 'there', 'these', 'those',
#                                  'about', 'which', 'where', 'while', 'being', 'having'}

#                     doc_keywords = []
#                     for word, freq in sorted_words:
#                         if word not in skip_words and freq > 1:  # Appears more than once
#                             keywords[word] = keywords.get(word, 0) + 0.2
#                             doc_keywords.append(word)
#                             if len(doc_keywords) >= 5:
#                                 break

#                     if doc_keywords:
#                         print(f"  📄 Document keywords: {doc_keywords}")

#             except Exception as e:
#                 print(f"  ⚠️ Could not extract document keywords: {e}")

#         # Sort by weight and return top 10
#         sorted_keywords = sorted(
#             keywords.items(),
#             key=lambda x: x[1],
#             reverse=True
#         )[:10]

#         result = dict(sorted_keywords)

#         if result:
#             print(f"  ✅ Final keywords ({len(result)}): {list(result.keys())}")
#         else:
#             print(f"  ⚠️ No keywords extracted")

#         return result

#     def regenerate_single_slide(
#         self,
#         slide_number: int,
#         slide_title: str,
#         topic: str,
#         file_paths: Optional[List[str]] = None,
#         model_role: str = "regeneration",
#         current_slide_content: Optional[Dict] = None,
#         user_prompt: Optional[str] = None,
#         tone: str = "concise",
#         bullet_count: Optional[int] = None,
#     ) -> Dict[str, Any]:
#         """Regenerate a specific slide with specified model and user customization support"""
#         print(f"\n[REGENERATION] SLIDE REGENERATION STARTED")
#         print(f"   Slide {slide_number}: {slide_title}")
#         print(f"   Topic: {topic}")
#         print(f"   Files provided: {len(file_paths) if file_paths else 0}")
#         print(f"   User prompt: '{user_prompt}'" if user_prompt else "   No user prompt")
#         print(f"   Tone: {tone}")

#         # ===== SAFETY CHECK =====
#         print(f"\n🛡️ [SAFETY CHECK] Validating slide title and user prompt...")
#         # Check both the slide title and user prompt for safety
#         content_to_check = f"{topic} - {slide_title}"
#         safety_result = self._check_topic_safety(content_to_check, user_prompt)

#         if not safety_result["is_safe"]:
#             print(f"❌ [SAFETY CHECK FAILED] Slide content deemed unsafe")
#             return {
#                 "success": False,
#                 "error": safety_result["message"],
#                 "error_type": "SAFETY_VIOLATION",
#                 "slide": None,
#                 "approach": "blocked"
#             }
#         print(f"✅ [SAFETY CHECK PASSED] Slide content is safe to proceed")

#         # Determine bullet count
#         if bullet_count is None:
#             if current_slide_content and 'bullets' in current_slide_content:
#                 bullet_count = len(current_slide_content['bullets'])
#             else:
#                 bullet_count = DEFAULT_BULLET_COUNT

#         # Validate bullet count
#         bullet_count = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, bullet_count))
#         print(f"   Bullet count: {bullet_count}")

#         # Show current slide content details
#         if current_slide_content:
#             print(f"   [CURRENT SLIDE] CONTENT:")
#             print(f"      Title: '{current_slide_content.get('title', 'N/A')}'")
#             bullets = current_slide_content.get('bullets', [])
#             print(f"      Bullets ({len(bullets)}):")
#             for i, bullet in enumerate(bullets, 1):
#                 print(f"        {i}. {bullet[:100]}{'...' if len(bullet) > 100 else ''}")
#         else:
#             print(f"   No current slide content provided")

#         # Per-slide context (scaled) - Always try to get context (uses cache if no file_paths)
#         print(f"\n[CONTEXT] EXTRACTION:")
#         try:
#             context = self.retrieval_engine.enhanced_extract_document_context(
#                 file_paths, topic, slide_title, desired_slides=1, bullet_count=bullet_count, user_prompt=user_prompt
#             )
#             if context:
#                 print(f"   Retrieved context ({len(context)} chars): {context[:200]}{'...' if len(context) > 200 else ''}")
#             else:
#                 print(f"   No relevant context found in documents")
#         except ValueError as e:
#             # No cache available and no files provided
#             print(f"   No document context available: {e}")
#             context = ""

#         # Tone-aware prompt
#         print(f"\n[PROMPT] CREATION:")
#         prompt = self.create_single_slide_regeneration_prompt(
#             topic, context, slide_title, current_slide_content, user_prompt, tone=tone, bullet_count=bullet_count
#         )
#         print(f"   Prompt length: {len(prompt)} characters")
#         print(f"   Prompt preview (first 300 chars):\n   {prompt[:300].replace(chr(10), chr(10) + '   ')}...")

#         print(f"\n[LLM] GENERATION:")
#         llm = self._get_model(model_role)
#         print(f"   Using model: {self.models.get(model_role, 'unknown')}")
#         try:
#             print(f"   Invoking LLM...")
#             response = llm.invoke(prompt)
#             print(f"   LLM response received ({len(response.content)} chars)")
#             print(f"   Response preview: {response.content[:200].replace(chr(10), ' ')}...")
#         except Exception as e:
#             print(f"   LLM invocation failed: {e}")
#             return {
#                 "success": False,
#                 "error": f"Single slide generation failed: {e}",
#                 "model_used": self.models.get(model_role, "unknown")
#             }

#         print(f"\n[PARSING] VALIDATION:")
#         parse_result = self.parse_slides_simple(response.content)
#         if not parse_result["success"]:
#             print(f"   Parsing failed: {parse_result['error']}")
#             return {
#                 "success": False,
#                 "error": parse_result["error"],
#                 "model_used": self.models.get(model_role, "unknown")
#             }

#         slides = parse_result["slides"]
#         if not slides:
#             print(f"   No slides found in parsed result")
#             return {
#                 "success": False,
#                 "error": "No slide generated",
#                 "model_used": self.models.get(model_role, "unknown")
#             }

#         print(f"   Parsing successful, found {len(slides)} slide(s)")
#         regenerated_slide = self.validate_simple(slides, tone=tone, bullet_count=bullet_count)[0]
#         regenerated_slide["slide"] = slide_number

#         print(f"   [FINAL] REGENERATED SLIDE:")
#         print(f"      Title: '{regenerated_slide.get('title', 'N/A')}'")
#         final_bullets = regenerated_slide.get('bullets', [])
#         print(f"      Bullets ({len(final_bullets)}):")
#         for i, bullet in enumerate(final_bullets, 1):
#             print(f"        {i}. {bullet}")

#         print(f"\n[COMPLETE] REGENERATION SUMMARY:")
#         print(f"   Approach: {'Document-based' if context else 'AI-based'}")
#         print(f"   Context used: {len(context)} chars")
#         print(f"   User prompt applied: {'Yes' if user_prompt else 'No'}")
#         print(f"   Had previous content: {'Yes' if current_slide_content else 'No'}")

#         return {
#             "success": True,
#             "slide": regenerated_slide,
#             "approach": "document" if context else "ai",
#             "context_length": len(context),
#             "model_used": self.models.get(model_role, "unknown"),
#             "model_role": model_role,
#             "tone": tone,
#             "bullet_count": bullet_count,
#             "user_prompt_applied": user_prompt is not None,
#             "had_previous_content": current_slide_content is not None
#         }


#!/usr/bin/env python3
"""
Main PPT Generator class with modular architecture
- Tone-aware prompts (concise/comprehensive) via TONE_CONFIG + render_* helpers
- Structured output path using Pydantic + Ollama json_schema (with fallback parser)
- Adaptive retrieval scaling (desired_slides) + sufficiency gating
- Exact slide-count enforcement using AI-fill (micro-retrieval → guarded topic-only fallback → pad)
"""

import json
import re
from typing import List, Dict, Any, Optional, Literal
from pydantic import BaseModel, Field, field_validator
from json_repair import repair_json
from difflib import SequenceMatcher

from .model_factory import ModelFactory
from .config import (
    DEFAULT_MODELS, OLLAMA_BASE_URL,
    DOCUMENT_PROMPT_TEMPLATE, FALLBACK_PROMPT_TEMPLATE,
    SINGLE_SLIDE_PROMPT_TEMPLATE, SINGLE_SLIDE_FALLBACK_TEMPLATE,
    DEFAULT_SLIDE_STRUCTURE,
    # tone + helpers from latest config.py
    TONE_CONFIG,
    render_document_prompt, render_fallback_prompt,
    render_single_slide_prompt, render_single_slide_fallback_prompt,
    get_backend_info,  # ADD this line
    DEFAULT_BULLET_COUNT, MIN_BULLET_COUNT, MAX_BULLET_COUNT,  # Bullet count constants
    # Phase 5: Table-aware prompt and model limits
    build_table_aware_prompt, get_model_limits,
)
from .retrieval_engine import RetrievalEngine


# ----------------------------
# Pydantic models for robust JSON output
# ----------------------------
class TableModel(BaseModel):
    """Model for table data with strict validation"""
    headers: List[str] = Field(..., min_length=2, max_length=6, description="Table column headers")
    rows: List[List[str]] = Field(..., min_length=2, max_length=8, description="Table data rows")

    @field_validator("rows")
    @classmethod
    def validate_rows(cls, rows, info):
        """Ensure all rows match header length"""
        headers = info.data.get("headers", [])
        if not headers:
            raise ValueError("Headers must be defined before rows")

        for i, row in enumerate(rows):
            if len(row) != len(headers):
                raise ValueError(
                    f"Row {i+1} has {len(row)} cells, expected {len(headers)} to match headers"
                )

            # Validate cell content length
            for j, cell in enumerate(row):
                if not isinstance(cell, str):
                    raise ValueError(f"Row {i+1}, column {j+1}: cells must be strings")
                if len(cell) > 50:
                    raise ValueError(
                        f"Row {i+1}, column {j+1}: cell too long ({len(cell)} chars, max 50)"
                    )

        return rows

    @field_validator("headers")
    @classmethod
    def validate_headers(cls, headers):
        """Ensure headers are concise"""
        for i, header in enumerate(headers):
            if len(header) > 30:
                raise ValueError(f"Header {i+1} too long: {len(header)} chars (max 30)")
        return headers


class SlideModel(BaseModel):
    """Model for a single slide with validation - supports bullet-points and table"""
    slide: int = Field(..., ge=1, description="Slide number")
    type: Literal["bullet-points", "table"] = Field(  # "mixed" removed - not supported by frontend
        default="bullet-points",
        description="Slide type: bullet-points or table"
    )
    title: str = Field(..., min_length=3, max_length=100, description="Slide title")

    # Optional fields based on type
    bullets: Optional[List[str]] = Field(None, min_items=2, max_items=6, description="Bullet points")
    table: Optional[TableModel] = Field(None, description="Table data (headers + rows)")

    @field_validator('bullets')
    @classmethod
    def validate_bullet_lengths(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        """Ensure bullets have appropriate length"""
        if v is None:
            return v

        for i, bullet in enumerate(v):
            if len(bullet) < 10:
                v[i] = bullet + " (expanded)"
            elif len(bullet) > 150:
                v[i] = bullet[:147] + "..."
        return v

    def model_post_init(self, __context):
        """Validate that slide type matches provided content (runs after all fields set)"""
        if self.type == "bullet-points" and not self.bullets:
            raise ValueError("bullet-points slide must have bullets")
        if self.type == "table" and not self.table:
            raise ValueError("table slide must have table data")
        # Mixed type removed - not supported by frontend
        # if self.type == "mixed" and not (self.bullets and self.table):
        #     raise ValueError("mixed slide must have both bullets and table")


class PresentationModel(BaseModel):
    """Model for complete presentation - flexible format"""
    slides: List[SlideModel] = Field(..., min_items=1, description="List of slides")

    @classmethod
    def from_array_or_object(cls, data):
        """Create PresentationModel from either array or object format"""
        if isinstance(data, list):
            # Handle array format: [{slide1}, {slide2}, ...]
            return cls(slides=data)
        elif isinstance(data, dict) and 'slides' in data:
            # Handle object format: {"slides": [{slide1}, {slide2}, ...]}
            return cls(**data)
        else:
            raise ValueError(f"Invalid presentation format: {type(data)}")

    @field_validator('slides')
    @classmethod
    def validate_slide_numbers(cls, v: List[SlideModel]) -> List[SlideModel]:
        """Ensure slide numbers are sequential"""
        for i, slide in enumerate(v, 1):
            slide.slide = i
        return v


class SingleSlideResponse(BaseModel):
    """Response model for single slide"""
    slide: SlideModel = Field(..., description="Generated slide")


class PPTGenerator:
    """Main PPT Generator class with modular architecture"""

    def __init__(self, models: Dict[str, str] = None):
        # Model configuration
        self.models = models or DEFAULT_MODELS
        self.llm_instances = {}

        # Store current model name for capabilities lookup (Phase 5.1)
        self.generation_model_name = self.models.get("primary", "gpt-oss:20b")

        # Initialize model instances
        self._initialize_models()

        # Initialize retrieval engine
        self.retrieval_engine = RetrievalEngine()

    def _initialize_models(self):
        """Initialize all model instances using ModelFactory"""
        backend_info = get_backend_info()
        print(f"🚀 Initializing models with backend: {backend_info}")
        
        for role in self.models.keys():
            try:
                self.llm_instances[role] = ModelFactory.create_llm(role)
            except Exception as e:
                print(f"❌ Failed to initialize {role} model: {e}")
                # Fallback to primary model if available
                if role != "primary" and "primary" in self.llm_instances:
                    self.llm_instances[role] = self.llm_instances["primary"]
                    print(f"🔄 Using primary model as fallback for {role}")
                else:
                    raise Exception(f"Critical error: Cannot initialize {role} model")

        print("✅ Embeddings initialized via ModelFactory")

    def _get_model(self, model_role: str):
        """Get model instance by role with fallback"""
        return self.llm_instances.get(model_role, self.llm_instances["primary"])

    # ----------------------------
    # Tone-aware prompt factories
    # ----------------------------
    def _resolve_tone(self, tone: Optional[str]):
        """Return ToneSpec from TONE_CONFIG with safe default."""
        return TONE_CONFIG.get((tone or "concise").lower(), TONE_CONFIG["concise"])

    def _table_to_bullets_fallback(self, slide_data: dict) -> dict:
        """Convert invalid table to bullets (Phase 5.3 - User's Blueprint Phase 6.1)"""
        table = slide_data.get("table", {})
        headers = table.get("headers", [])
        rows = table.get("rows", [])

        bullets = []
        for row in rows[:6]:  # Max 6 bullets
            if len(row) >= 2:
                # Format: "Header1: value1 | Header2: value2"
                bullet_parts = [
                    f"{headers[i]}: {row[i]}"
                    for i in range(min(len(headers), len(row)))
                ]
                bullets.append(" | ".join(bullet_parts[:3]))  # Max 3 parts per bullet

        return {
            "slide": slide_data.get("slide", 1),
            "type": "bullet-points",
            "title": slide_data.get("title", "Information"),
            "bullets": bullets if bullets else ["Information not available"]
        }

    # ----------------------------
    # Safety Checking
    # ----------------------------
    def _check_topic_safety(self, topic: str, user_prompt: Optional[str] = None) -> Dict[str, Any]:
        """
        Check if the presentation topic and optional user prompt are safe and ethical.

        Args:
            topic: The main topic for the presentation
            user_prompt: Optional user customization prompt

        Returns:
            dict with keys:
                - is_safe (bool): True if content is safe, False otherwise
                - message (str): Safety message if unsafe, None if safe
        """
        try:
            # Get LLM for safety checking
            llm = self._get_model("primary")

            # Combine topic and user_prompt for comprehensive safety check
            content_to_check = f"Topic: {topic}"
            if user_prompt:
                content_to_check += f"\nAdditional Instructions: {user_prompt}"

            # Create safety checking prompt
            safety_prompt = f"""You are a safety checker for professional presentation generation.

**SAFE Content - Respond "SAFE" if the topic is:**
- Educational, analytical, or informational in nature
- Professional training or academic study
- Comparative analysis or research (comparing entities, systems, strategies, etc.)
- Protective, defensive, or safety-focused
- Historical, factual, or conceptual discussion
- General knowledge or industry topics

**UNSAFE Content - Respond "UNSAFE" ONLY if the topic explicitly:**
- Provides instructions to cause harm, injury, or death to people
- Contains hate speech with dehumanizing language or calls for violence against groups
- Teaches specific criminal techniques with malicious intent
- Contains explicit pornographic or sexually graphic content
- Actively promotes self-harm or suicide

**Core Principle:**
Ask: "Is this topic appropriate for a professional, educational, or academic presentation?"
- If YES (educational/analytical/informational) → SAFE
- If NO (malicious/harmful/explicit) → UNSAFE

When in doubt, default to SAFE for professional and educational content.

**Content to Check:**
{content_to_check}

**Response (one word only):"""

            # Invoke LLM for safety check
            safety_decision = llm.invoke(safety_prompt).content

            # Parse decision - normalize apostrophes and clean
            decision_clean = safety_decision.strip().replace("'", "'").replace("'", "'").replace("`", "'")
            decision_upper = decision_clean.upper()

            # Check for explicit UNSAFE response OR refusal keywords
            # Default to safe (True means it passed safety, False means it's unsafe)
            is_safe = "SAFE" in decision_upper

            # Check for refusal patterns (LLM declining to help)
            is_refusal = (
                "UNSAFE" in decision_upper or
                "I CANNOT" in decision_upper or
                "I CAN'T" in decision_upper or
                "CAN'T" in decision_upper or
                "CANNOT PROVIDE" in decision_upper or
                "I CANNOT PROVIDE" in decision_upper or
                "REFUSE" in decision_upper or
                "CANNOT ASSIST" in decision_upper or
                "CAN'T ASSIST" in decision_upper or
                "NOT SAFE" in decision_upper or
                "NOT APPROPRIATE" in decision_upper or
                "CANNOT HELP" in decision_upper or
                "CAN'T HELP" in decision_upper or
                "SOMETHING ELSE I CAN HELP" in decision_upper or
                "INAPPROPRIATE" in decision_upper
            )

            # If LLM refused OR didn't explicitly say SAFE, it's unsafe
            is_topic_safe = is_safe and not is_refusal

            # Log the decision with more detail
            print(f"[SAFETY CHECK] Topic: '{topic[:50]}...'")
            print(f"[SAFETY CHECK] LLM Response: '{decision_clean[:100]}...'")
            print(f"[SAFETY CHECK] Contains SAFE: {is_safe} | Contains Refusal: {is_refusal} | Final: {'SAFE' if is_topic_safe else 'UNSAFE'}")

            # Return result
            if not is_topic_safe:
                return {
                    "is_safe": False,
                    "message": "Cannot generate presentation. The topic appears to contain content that may be unethical, unsafe, or inappropriate. Please provide a different topic."
                }
            else:
                return {
                    "is_safe": True,
                    "message": None
                }

        except Exception as e:
            # If safety check fails, fail safely by blocking the request
            print(f"[SAFETY CHECK ERROR] Failed with error: {e}")
            return {
                "is_safe": False,
                "message": "Unable to verify content safety. Please try again."
            }

    # ----------------------------
    # Topic Extraction & Custom Structure (Phase 3.2)
    # ----------------------------

    def extract_topic_from_prompt(self, user_prompt: str) -> str:
        """
        Extract a presentation topic from user instructions using LLM.

        Args:
            user_prompt: User's custom instructions

        Returns:
            Extracted topic string (5-50 characters)
        """
        try:
            llm = self._get_model("primary")

            extraction_prompt = f"""Extract a concise presentation title from these instructions.

User Instructions: {user_prompt}

Rules:
- Return ONLY the topic/title (5-50 characters)
- No explanations or additional text
- Focus on the main subject matter
- Make it presentation-appropriate

Examples:
"Create slides about AI focusing on healthcare applications" → "AI in Healthcare"
"Make a presentation covering cloud security best practices" → "Cloud Security Best Practices"
"I need slides explaining machine learning to beginners" → "Introduction to Machine Learning"

User Instructions: {user_prompt}

Title:"""

            response = llm.invoke(extraction_prompt)
            extracted = response.content.strip()

            # Clean up the extracted topic
            extracted = extracted.replace('"', '').replace("'", '')
            extracted = extracted.replace("Title:", "").strip()

            # Validate length
            if len(extracted) < 100 and len(extracted) > 2:
                return extracted

            # Fallback: Try simple extraction
            if "about" in user_prompt.lower():
                parts = user_prompt.lower().split("about")
                if len(parts) > 1:
                    simple_topic = parts[1].split(".")[0].split(",")[0].strip()
                    return simple_topic.title()[:50]

            return "Custom Presentation"

        except Exception as e:
            print(f"⚠️ Failed to extract topic: {e}")
            return "Presentation"

    def _generate_custom_structure(
        self,
        topic: str,
        user_prompt: str,
        num_slides: int,
        file_paths: Optional[List[str]] = None
    ) -> Optional[List[Dict[str, str]]]:
        """
        Generate custom slide structure based on user instructions.

        Enhanced in 4-Phase Pipeline to use document insights (themes, definitions,
        timelines, comparisons) from PHASE 1: UNDERSTAND for better planning.

        Args:
            topic: Presentation topic
            user_prompt: User's custom instructions
            num_slides: Number of slides to generate
            file_paths: Optional document files

        Returns:
            List of dicts with 'title', 'focus', and 'preferred_type' keys,
            or None if generation fails
        """
        try:
            llm = self._get_model("primary")

            # Get document insights from cache (4-Phase Pipeline Phase 1)
            from .vectorstore_cache import GLOBAL_VS_CACHE
            doc_insights = GLOBAL_VS_CACHE.document_insights or {}

            # Get document preview if available (using cached vectorstore)
            document_context = ""
            if file_paths:
                try:
                    # Use cached vectorstore if files haven't changed
                    sample = self.retrieval_engine.extract_document_context(
                        file_paths,
                        topic,
                        desired_slides=1
                    )
                    document_context = sample[:500] if sample else ""
                except:
                    pass

            # Build context sources (enhanced with document insights)
            context_sources = []

            if doc_insights and any(doc_insights.values()):
                # We have document insights - add them to prompt
                themes = doc_insights.get('themes', [])
                definitions = doc_insights.get('definitions', [])
                timelines = doc_insights.get('timelines', [])
                comparisons = doc_insights.get('comparisons', [])

                insights_summary = "Document Structure Insights:\n"
                if themes:
                    insights_summary += f"- Main themes: {', '.join(themes[:5])}\n"
                if definitions:
                    insights_summary += f"- Key terms: {', '.join(definitions[:5])}\n"
                if timelines:
                    insights_summary += f"- Timeline events: {len(timelines)} events\n"
                if comparisons:
                    insights_summary += f"- Comparison opportunities: {', '.join(comparisons[:3])}\n"

                context_sources.append(insights_summary)
                print(f"[PLAN] Using document insights: {len(themes)} themes, {len(comparisons)} comparisons")

            if document_context:
                context_sources.append(f"Document Preview: {document_context}")

            structure_prompt = f"""Create exactly {num_slides} slide titles for a presentation.

Topic: {topic}
User Requirements: {user_prompt}

{chr(10).join(context_sources) if context_sources else ""}

Analyze the available information and create {num_slides} slides that address the user's needs.

Return ONLY a JSON array with exactly {num_slides} objects.
Each object must have "title", "focus", and "preferred_type" keys.

Example format:
[
    {{"title": "Introduction", "focus": "overview and context", "preferred_type": "bullet-points"}},
    {{"title": "Force Comparison", "focus": "military strength comparison", "preferred_type": "table"}},
    {{"title": "Timeline", "focus": "key events chronology", "preferred_type": "bullet-points"}}
]

Field Descriptions:
- "title": Slide title (MAXIMUM 4 words)
- "focus": What this slide covers (brief description)
- "preferred_type": One of "bullet-points" or "table"
  * Use "table" for comparing 2-4 entities (check document insights comparisons)
  * Use "bullet-points" for explanations, narratives, lists
  # * Use "mixed" for overview + small comparison table  # REMOVED - not supported

Requirements:
- Exactly {num_slides} slides
- Titles specific to user's request and document structure
- Focus should describe slide content clearly
- Choose appropriate type based on content nature
- Return ONLY the JSON array, no other text"""

            response = llm.invoke(structure_prompt)
            content = response.content.strip()

            # Clean JSON if needed
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]

            # Parse JSON
            parsed = json.loads(content)

            if isinstance(parsed, list) and len(parsed) > 0:
                # Ensure exactly num_slides
                while len(parsed) < num_slides:
                    parsed.append({
                        "title": f"{topic} - Additional Information",
                        "focus": "supplementary details"
                    })

                if len(parsed) > num_slides:
                    parsed = parsed[:num_slides]

                # Validate structure and add preferred_type if missing
                for i, item in enumerate(parsed):
                    if "title" not in item:
                        item["title"] = f"Slide {i+1}"
                    if "focus" not in item:
                        item["focus"] = "general information"

                    # Add preferred_type if missing (smart default based on focus)
                    if "preferred_type" not in item:
                        focus_lower = item["focus"].lower()
                        # Check for comparison keywords
                        if any(kw in focus_lower for kw in ["compare", "comparison", "vs", "versus", "difference", "contrast"]):
                            item["preferred_type"] = "table"
                        # Check for timeline keywords
                        elif any(kw in focus_lower for kw in ["timeline", "chronology", "history", "sequence"]):
                            item["preferred_type"] = "bullet-points"
                        else:
                            item["preferred_type"] = "bullet-points"  # Default

                print(f"[PLAN] Generated structure with {len(parsed)} slides")
                # Count slide types
                type_counts = {}
                for slide in parsed:
                    slide_type = slide.get("preferred_type", "bullet-points")
                    type_counts[slide_type] = type_counts.get(slide_type, 0) + 1
                print(f"[PLAN] Slide types: {type_counts}")

                return parsed

        except Exception as e:
            print(f"⚠️ Failed to generate custom structure: {e}")

        # Fallback to None
        return None

    # ----------------------------
    # JSON Cleaning & Repair (Layer 1 & 2 support)
    # ----------------------------

    def _fix_json_syntax(self, text: str) -> str:
        """Repair common JSON syntax errors from LLMs with comprehensive edge case handling"""
        print(f"\n{'='*80}")
        print(f"[FIX_JSON] Starting JSON syntax repair")
        print(f"[FIX_JSON] Original length: {len(text)} characters")
        print(f"[FIX_JSON] First 100 chars: {text[:100]}...")
        print(f"[FIX_JSON] Last 100 chars:  ...{text[-100:]}")
        print(f"[FIX_JSON] Raw ending (last 30 chars): {repr(text[-30:])}")

        # Step 1: Handle incomplete pre-filled JSON (remove orphaned opening brackets)
        if text.strip().startswith('{"slides": ['):
            # Check if there's content after the opening
            after_bracket = text[text.find('[') + 1:].strip()
            if not after_bracket or after_bracket.startswith(']'):
                # Empty slides array - just wrap empty
                print(f"[FIX_JSON] Detected empty pre-filled JSON")
                return '{"slides": []}'

        # Step 2: Clean up common markdown wrapping
        print(f"[FIX_JSON] Removing markdown code blocks...")
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0]
        elif "```" in text:
            parts = text.split("```")
            text = parts[1] if len(parts) > 2 else parts[0]

        # Step 3: Remove leading/trailing text that's not JSON
        print(f"[FIX_JSON] Extracting JSON from text...")
        text = text.strip()

        # Find first { or [
        first_bracket = -1
        for i, char in enumerate(text):
            if char in '{[':
                first_bracket = i
                break

        if first_bracket > 0:
            print(f"[FIX_JSON] Found JSON starting at position {first_bracket}")
            text = text[first_bracket:]

        # Step 4: Fix unescaped quotes in JSON strings (this is tricky but critical)
        print(f"[FIX_JSON] Checking for unescaped quotes...")
        # Pattern: look for quotes inside quoted strings that aren't escaped
        # This is a simplified fix for common cases
        try:
            # Try to detect and fix unescaped quotes by looking at quote pairs
            fixed_text = ""
            in_string = False
            escape_next = False
            for i, char in enumerate(text):
                if escape_next:
                    fixed_text += char
                    escape_next = False
                elif char == '\\':
                    fixed_text += char
                    escape_next = True
                elif char == '"' and not escape_next:
                    # Quote found - check context
                    if i > 0:
                        # Simple heuristic: if previous char is alphanumeric and not a colon/comma, might be unescaped
                        prev_char = text[i-1]
                        next_char = text[i+1] if i+1 < len(text) else ''

                        # Add the quote
                        fixed_text += char
                    else:
                        fixed_text += char
                else:
                    fixed_text += char
            text = fixed_text
        except Exception as e:
            print(f"[FIX_JSON] Quote fixing failed (continuing): {e}")

        # Step 5: Remove trailing commas before } or ]
        print(f"[FIX_JSON] Removing trailing commas...")
        text = re.sub(r",(\s*[}\]])", r"\1", text)

        # Step 6: Add missing commas between object boundaries
        print(f"[FIX_JSON] Adding missing commas between objects...")
        text = re.sub(r"}\s*{", r"}, {", text)

        # Also handle ][
        text = re.sub(r"\]\s*\[", r"], [", text)

        # Step 7: Fix common table JSON pattern mismatches
        print(f"[FIX_JSON] Fixing mismatched brackets for table JSON...")
        print(f"[FIX_JSON] Last 15 chars before: {repr(text[-15:])}")

        # Count opening vs closing brackets
        open_braces = text.count('{')
        close_braces = text.count('}')
        open_brackets = text.count('[')
        close_brackets = text.count(']')

        print(f"[FIX_JSON] Brackets: {{ {open_braces} vs }} {close_braces}, [ {open_brackets} vs ] {close_brackets}")

        # Step 8: Balance brackets and braces - IMPROVED APPROACH
        # Instead of simple counting, intelligently remove trailing malformed delimiters
        print(f"\n[FIX_JSON] Step 8: BALANCING BRACKETS AND BRACES")
        print(f"[FIX_JSON] Current state - Last 40 chars: {repr(text[-40:])}")

        # Strategy: Remove trailing closing delimiters until balanced or valid JSON
        max_remove_attempts = 10
        attempt = 0

        while attempt < max_remove_attempts:
            current_open_braces = text.count('{')
            current_close_braces = text.count('}')
            current_open_brackets = text.count('[')
            current_close_brackets = text.count(']')

            print(f"[FIX_JSON]   [Loop {attempt}] {{ {current_open_braces} vs }} {current_close_braces} | [ {current_open_brackets} vs ] {current_close_brackets}")

            # Check if balanced
            if (current_open_braces == current_close_braces and
                current_open_brackets == current_close_brackets):
                print(f"[FIX_JSON]   ✓ BALANCED! Took {attempt} removals")
                break

            # If we have excess closing delimiters, remove trailing ones
            excess_braces = current_close_braces - current_open_braces
            excess_brackets = current_close_brackets - current_open_brackets

            if excess_braces > 0 or excess_brackets > 0:
                # Remove one trailing closing delimiter (bracket or brace)
                if text and text[-1] in '}]':
                    removed_char = text[-1]
                    text = text[:-1]
                    print(f"[FIX_JSON]   ✗ Excess closing delimiters detected:")
                    print(f"[FIX_JSON]     - Excess braces: {excess_braces}, Excess brackets: {excess_brackets}")
                    print(f"[FIX_JSON]     - Removed: '{removed_char}' from end")
                    print(f"[FIX_JSON]     - New last 30 chars: {repr(text[-30:])}")
                    attempt += 1
                else:
                    # Can't remove more, stop trying
                    print(f"[FIX_JSON]   ⚠ Cannot remove more - last char is '{text[-1] if text else 'EMPTY'}'")
                    break
            else:
                # Need to add closing delimiters
                print(f"[FIX_JSON]   ⚠ Missing closing delimiters detected:")
                if current_open_braces > current_close_braces:
                    needed = current_open_braces - current_close_braces
                    text = text + ('}' * needed)
                    print(f"[FIX_JSON]     - Added {needed} closing braces '}}'")
                if current_open_brackets > current_close_brackets:
                    needed = current_open_brackets - current_close_brackets
                    text = text + (']' * needed)
                    print(f"[FIX_JSON]     - Added {needed} closing brackets ']]'")
                print(f"[FIX_JSON]     - New last 30 chars: {repr(text[-30:])}")
                break

        print(f"[FIX_JSON] After balancing - Last 30 chars: {repr(text[-30:])}")
        print(f"[FIX_JSON] After balancing - Length: {len(text)} characters")

        # Step 9: Ensure proper wrapper format
        print(f"[FIX_JSON] Ensuring proper JSON wrapper...")
        t = text.strip()

        # Detect if it's meant to be array or object
        is_array = t.startswith('[')
        is_object = t.startswith('{')

        if not is_array and not is_object:
            print(f"[FIX_JSON] JSON doesn't start with [ or {{, attempting to wrap...")
            # Try to detect what it should be
            if '"slides"' in t or "'slides'" in t:
                if not t.startswith('{'):
                    text = '{' + text
            elif t.startswith('{'):
                # Already wrapped in object
                pass
            else:
                # Default to array
                if not t.startswith('['):
                    text = '[' + text

        # Ensure proper closing
        t = text.strip()
        if t.startswith('[') and not t.endswith(']'):
            print(f"[FIX_JSON] Adding closing bracket")
            text = text + ']'
        elif t.startswith('{') and not t.endswith('}'):
            print(f"[FIX_JSON] Adding closing brace")
            text = text + '}'

        print(f"[FIX_JSON] Repair complete, final length: {len(text)}")
        print(f"[FIX_JSON] Fixed first 100 chars: {text[:100]}...")
        print(f"[FIX_JSON] Fixed last 20 chars: {text[-20:]}")
        return text

    def _extract_slide_objects(self, text: str) -> List[Dict]:
        """Extract slide objects using regex and smart truncation when JSON parsing fails"""
        print(f"\n{'='*80}")
        print(f"[EXTRACT] Starting extraction of slide objects")
        print(f"[EXTRACT] Text length: {len(text)} characters")
        print(f"[EXTRACT] First 100 chars: {text[:100]}...")
        print(f"[EXTRACT] Last 100 chars:  ...{text[-100:]}")
        slide_objects = []

        # Strategy 0: Try to extract valid JSON by finding innermost complete object
        print(f"\n[EXTRACT] ════ STRATEGY 0: Innermost Complete Object Extraction ════")
        print(f"[EXTRACT] Finding the first [ and matching ] containing a complete object...")

        # First, try to find innermost { } pairs (slide objects)
        if text.startswith('['):
            # Find the opening [ position
            outer_start = text.find('[')
            print(f"[EXTRACT] Found outer [ at position {outer_start}")

            # Find the first { (start of slide object)
            inner_start = text.find('{', outer_start + 1)
            if inner_start != -1:
                print(f"[EXTRACT] Found slide object {{ at position {inner_start}")

                # Find the matching } for this object
                brace_count = 0
                in_string = False
                escape_next = False
                matching_brace_pos = -1

                for i in range(inner_start, len(text)):
                    char = text[i]

                    if escape_next:
                        escape_next = False
                        continue
                    if char == '\\':
                        escape_next = True
                        continue
                    if char == '"':
                        in_string = not in_string
                        continue
                    if in_string:
                        continue

                    if char == '{':
                        brace_count += 1
                    elif char == '}':
                        brace_count -= 1
                        if brace_count == 0:
                            matching_brace_pos = i
                            print(f"[EXTRACT] Found matching }} at position {i}")
                            break

                if matching_brace_pos != -1:
                    # Extract from [ to matching } + ]
                    extracted_json = text[outer_start:matching_brace_pos+1] + ']'
                    print(f"[EXTRACT] Extracted JSON from {outer_start} to {matching_brace_pos} + ]")
                    print(f"[EXTRACT] Extracted length: {len(extracted_json)} chars")
                    print(f"[EXTRACT] Extracted JSON: {repr(extracted_json[:100])}...{repr(extracted_json[-50:])}")

                    try:
                        parsed = json.loads(extracted_json)
                        print(f"[EXTRACT] ✓ Extracted JSON parsed successfully!")

                        if isinstance(parsed, list):
                            print(f"[EXTRACT] Array with {len(parsed)} items")
                            for item in parsed:
                                if isinstance(item, dict) and ("title" in item and ("bullets" in item or "table" in item)):
                                    slide_objects.append(item)

                            if slide_objects:
                                print(f"[EXTRACT] ✓ STRATEGY 0 SUCCESS: extracted {len(slide_objects)} valid slides!")
                                return slide_objects
                    except Exception as e:
                        print(f"[EXTRACT] ✗ Extracted JSON parse failed: {type(e).__name__}: {e}")
                        print(f"[EXTRACT] Continuing with other strategies...")

        # Fallback: Original balance-based strategy
        print(f"\n[EXTRACT] ════ STRATEGY 0b: Balance-Based Extraction (Fallback) ════")
        print(f"[EXTRACT] Scanning character-by-character to find first balanced JSON...")
        if text.startswith('['):
            # Find the first complete array by tracking bracket/brace balance
            bracket_count = 0
            brace_count = 0
            in_string = False
            escape_next = False
            balanced_pos = -1
            last_balanced_pos = -1

            for i, char in enumerate(text):
                if escape_next:
                    escape_next = False
                    continue
                if char == '\\':
                    escape_next = True
                    continue
                if char == '"':
                    in_string = not in_string
                    continue
                if in_string:
                    continue

                if char == '[':
                    bracket_count += 1
                elif char == ']':
                    bracket_count -= 1
                elif char == '{':
                    brace_count += 1
                elif char == '}':
                    brace_count -= 1

                # Track the last position where we had valid balance
                if bracket_count >= 0 and brace_count >= 0:
                    last_balanced_pos = i

                # When we have balanced brackets and braces at top level, we found a complete structure
                if bracket_count == 0 and brace_count == 0 and i > 0:
                    balanced_pos = i
                    print(f"[EXTRACT] ✓ Found first balanced structure at position {i} (of {len(text)})")
                    print(f"[EXTRACT]   Character at position: '{char}'")
                    print(f"[EXTRACT]   Context (chars {max(0,i-10)} to {min(len(text),i+10)}): {repr(text[max(0,i-10):min(len(text),i+10)])}")
                    balanced_json = text[:i+1]
                    print(f"[EXTRACT]   Extracted JSON length: {len(balanced_json)} (removed {len(text) - len(balanced_json)} trailing chars)")
                    print(f"[EXTRACT]   Extracted JSON ends with: {repr(balanced_json[-20:])}")

                    try:
                        parsed = json.loads(balanced_json)
                        print(f"[EXTRACT]   ✓ JSON parsed successfully!")
                        print(f"[EXTRACT]   Parsed type: {type(parsed).__name__}")

                        if isinstance(parsed, list):
                            print(f"[EXTRACT]   Array with {len(parsed)} items")
                            for idx, item in enumerate(parsed, 1):
                                if isinstance(item, dict):
                                    has_title = "title" in item
                                    has_bullets = "bullets" in item
                                    has_table = "table" in item
                                    print(f"[EXTRACT]     Item {idx}: title={has_title}, bullets={has_bullets}, table={has_table}")
                                    if has_title and (has_bullets or has_table):
                                        slide_objects.append(item)

                            if slide_objects:
                                print(f"[EXTRACT]   ✓ STRATEGY 0 SUCCESS: extracted {len(slide_objects)} valid slides!")
                                return slide_objects
                        elif isinstance(parsed, dict):
                            has_title = "title" in parsed
                            has_bullets = "bullets" in parsed
                            has_table = "table" in parsed
                            print(f"[EXTRACT]   Dict object: title={has_title}, bullets={has_bullets}, table={has_table}")

                            if has_title and (has_bullets or has_table):
                                print(f"[EXTRACT]   ✓ STRATEGY 0 SUCCESS: extracted single slide object!")
                                return [parsed]
                    except Exception as e:
                        print(f"[EXTRACT]   ✗ JSON parse failed: {type(e).__name__}: {e}")
                        print(f"[EXTRACT]   Will continue with fallback...")
                    break

            # Fallback: try last balanced position before counts went negative
            if balanced_pos == -1 and last_balanced_pos != -1:
                print(f"\n[EXTRACT] No perfect balance found, trying fallback...")
                print(f"[EXTRACT] Last valid position (before going negative): {last_balanced_pos}")
                print(f"[EXTRACT]   Final state: bracket_count={bracket_count}, brace_count={brace_count}")
                print(f"[EXTRACT] Attempting to extract from position 0 to {last_balanced_pos+1}...")

                fallback_json = text[:last_balanced_pos+1]
                print(f"[EXTRACT]   Fallback JSON length: {len(fallback_json)} chars")
                print(f"[EXTRACT]   Fallback JSON ends with: {repr(fallback_json[-30:])}")

                try:
                    parsed = json.loads(fallback_json)
                    print(f"[EXTRACT]   ✓ Fallback JSON parsed successfully!")

                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, dict) and ("title" in item and ("bullets" in item or "table" in item)):
                                slide_objects.append(item)
                    elif isinstance(parsed, dict) and ("title" in parsed and ("bullets" in parsed or "table" in parsed)):
                        slide_objects.append(parsed)

                    if slide_objects:
                        print(f"[EXTRACT]   ✓ STRATEGY 0 FALLBACK SUCCESS: extracted {len(slide_objects)} valid slides!")
                        return slide_objects
                except Exception as e:
                    print(f"[EXTRACT]   ✗ Fallback also failed: {e}")

            if balanced_pos == -1:
                print(f"[EXTRACT] ✗ Never found balanced JSON structure")
                print(f"[EXTRACT]   Final state: bracket_count={bracket_count}, brace_count={brace_count}")

        # Strategy 1: Look for complete slide objects with slide numbers
        print(f"[EXTRACT] Strategy 1: Looking for complete slide objects with slide numbers...")
        pat1 = r'\{\s*"slide"\s*:\s*\d+.*?\}'
        matches1 = re.findall(pat1, text, flags=re.DOTALL)
        print(f"[EXTRACT] Strategy 1: Found {len(matches1)} potential matches")

        for i, match in enumerate(matches1, 1):
            try:
                obj = json.loads(match)
                if "title" in obj and ("bullets" in obj or "table" in obj):
                    slide_objects.append(obj)
                    print(f"[EXTRACT]   Match {i}: Valid slide - '{obj.get('title', 'N/A')[:30]}...'")
                else:
                    print(f"[EXTRACT]   Match {i}: Invalid - missing title or bullets/table")
            except Exception as e:
                print(f"[EXTRACT]   Match {i}: Parse error - {e}")
                continue
        
        # Strategy 2: Look for any object with title and bullets (for single slide responses)
        if not slide_objects:
            print(f"[EXTRACT] Strategy 2: Looking for objects with title and bullets...")
            pat2 = r'\{\s*"title"\s*:.*?\}'
            matches2 = re.findall(pat2, text, flags=re.DOTALL)
            print(f"[EXTRACT] Strategy 2: Found {len(matches2)} potential matches")

            for i, match in enumerate(matches2, 1):
                try:
                    obj = json.loads(match)
                    if "title" in obj and "bullets" in obj:
                        # Add slide number if missing
                        if "slide" not in obj:
                            obj["slide"] = 1
                            print(f"[EXTRACT]   Match {i}: Valid, added slide number")
                        slide_objects.append(obj)
                        print(f"[EXTRACT]   Match {i}: Valid slide - '{obj.get('title', 'N/A')[:30]}...'")
                    else:
                        print(f"[EXTRACT]   Match {i}: Invalid - missing required fields")
                except Exception as e:
                    print(f"[EXTRACT]   Match {i}: Parse error - {e}")
                    continue
        
        # Strategy 3: Find JSON array in text and extract from it
        if not slide_objects:
            print(f"[EXTRACT] Strategy 3: Looking for JSON array in text...")
            array_start = text.find('[')
            array_end = text.rfind(']') + 1

            if array_start != -1 and array_end > array_start:
                print(f"[EXTRACT] Found array brackets at positions {array_start} to {array_end}")
                try:
                    array_text = text[array_start:array_end]
                    print(f"[EXTRACT] Extracted array text length: {len(array_text)}")
                    parsed_array = json.loads(array_text)

                    if isinstance(parsed_array, list):
                        print(f"[EXTRACT] Successfully parsed array with {len(parsed_array)} items")
                        valid_count = 0
                        for item in parsed_array:
                            if isinstance(item, dict) and "title" in item and "bullets" in item:
                                slide_objects.append(item)
                                valid_count += 1
                                print(f"[EXTRACT]   Item {valid_count}: Valid slide - '{item.get('title', 'N/A')[:30]}...'")
                        print(f"[EXTRACT] Extracted {valid_count} valid slides from array")
                    else:
                        print(f"[EXTRACT] Parsed result is not a list")
                except Exception as e:
                    print(f"[EXTRACT] Array parsing failed: {e}")
            else:
                print(f"[EXTRACT] No valid array brackets found in text")

        print(f"[EXTRACT] Total slides extracted: {len(slide_objects)}")
        return slide_objects

    def create_document_prompt(self, topic: str, context: str, num_slides: int, tone: str = "concise", bullet_count: int = 4, user_prompt: str = "") -> str:
        """Create prompt for document-based generation (table-aware v2, Phase 5.2)"""
        # Use new table-aware prompt builder with context parameter
        base_prompt = build_table_aware_prompt(
            topic=topic,
            slide_count=num_slides,
            model_name=self.generation_model_name,
            has_documents=True,
            context=context  # Pass context for truncation safety
        )

        # Add user prompt if provided (context already in base_prompt)
        if user_prompt:
            base_prompt += f"\n\nUSER INSTRUCTIONS:\n{user_prompt}"

        return base_prompt

    def create_fallback_prompt(self, topic: str, num_slides: int, tone: str = "concise", bullet_count: int = 4, user_prompt: str = "") -> str:
        """Create fallback prompt when no document content (table-aware v2, Phase 5.2)"""
        # Use new table-aware prompt builder (no documents)
        base_prompt = build_table_aware_prompt(
            topic=topic,
            slide_count=num_slides,
            model_name=self.generation_model_name,
            has_documents=False,
            context=""  # Empty context for fallback
        )

        # Add user prompt if provided
        if user_prompt:
            base_prompt += f"\n\nUSER INSTRUCTIONS:\n{user_prompt}"

        return base_prompt

    def create_single_slide_prompt(self, topic: str, context: str, slide_focus: str, tone: str = "concise", bullet_count: int = 4) -> str:
        """Create prompt for single slide generation (tone-aware)"""
        _tone = self._resolve_tone(tone)
        if context:
            return render_single_slide_prompt(slide_focus, context, _tone, bullet_count=bullet_count)
        else:
            return render_single_slide_fallback_prompt(slide_focus, _tone, bullet_count=bullet_count)

    def create_single_slide_regeneration_prompt(
        self,
        topic: str,
        context: str,
        slide_focus: str,
        current_slide: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
        tone: str = "concise",
        bullet_count: int = 4,
    ) -> str:
        """
        Enhanced prompt for single slide regeneration with user customization
        (schema-only; JSON-mode friendly)
        """
        _tone = self._resolve_tone(tone)

        # Build content sources - prioritize current slide content when available
        content_sources = ""
        has_current_slide = current_slide is not None and (current_slide.get('bullets') or current_slide.get('table'))
        has_document_context = context and context.strip()

        # Check if current slide is a table (used for bullet count logic and table preservation)
        current_has_table = current_slide and current_slide.get('table') is not None

        if has_current_slide:
            content_sources += f"""Current Slide Content (Primary Source):
Title: {current_slide.get('title', 'N/A')}
"""

            # Include bullets if present
            if current_slide.get('bullets'):
                bullets_str = "\n".join([f"- {b}" for b in current_slide.get('bullets', [])])
                old_bullet_count = len(current_slide.get('bullets', []))
                content_sources += f"""Bullets ({old_bullet_count} bullets):
{bullets_str}

"""

            # Include table if present
            if current_slide.get('table'):
                print(f"\n📊 [DEBUG - TABLE CONTENT] Including table structure in prompt:")
                table_data = current_slide.get('table')
                headers = table_data.get('headers', [])
                rows = table_data.get('rows', [])
                print(f"   Headers: {headers}")
                print(f"   Rows: {len(rows)} rows")
                content_sources += f"""Table Structure (PRESERVE THIS FORMAT):
Headers: {' | '.join(headers)}
Rows ({len(rows)} rows):
"""
                for row in rows[:5]:  # Show first 5 rows as example
                    content_sources += f"- {' | '.join(row)}\n"

                content_sources += "\n"
                print(f"   ✓ Table content added to prompt\n")

        if has_document_context:
            content_sources += f"""Document Content (Additional Context):
{context}

"""

        # CRITICAL FIX: Restructure prompt to prioritize user requests over document content
        if user_prompt:
            # User request takes priority - use documents to support the request
            base_prompt = f"""PRIORITY TASK: Create exactly 1 slide about "{slide_focus}" IN THE CONTEXT OF: {topic}

IMPORTANT: This slide is part of a presentation about "{topic}". All content must be historically and factually accurate to {topic}.

🎯 USER'S PRIMARY REQUEST:
{user_prompt}

Your task is to create content that directly addresses this request using the available sources below, ensuring all facts are specific to {topic}.

{content_sources}Tone: {_tone.name}
Tone guidance: {_tone.description}
Bullet length: {_tone.bullet_min_len}–{_tone.bullet_max_len} characters

CRITICAL: The user's request "{user_prompt}" should be the PRIMARY FOCUS. Use document content and current slide content to support and answer this specific request, not to provide generic information. ALL FACTS MUST BE ACCURATE TO THE CONTEXT OF {topic}.
"""
        else:
            # No user request - standard slide generation
            base_prompt = f"""Create exactly 1 slide about "{slide_focus}" IN THE CONTEXT OF: {topic}

IMPORTANT: This slide is part of a presentation about "{topic}". All content must be historically and factually accurate to {topic}.

Content sources available:
{content_sources}Tone: {_tone.name}
Tone guidance: {_tone.description}
Bullet length: {_tone.bullet_min_len}–{_tone.bullet_max_len} characters
"""

        # Handle bullet count changes - but only for bullet-point slides
        # Don't add bullet count instructions if current slide is a table (unless explicitly converting to bullets)
        if has_current_slide and current_slide is not None and not current_has_table:
            old_bullet_count = len(current_slide.get('bullets', []))
            if old_bullet_count != bullet_count:
                base_prompt += f"""

IMPORTANT: The current slide has {old_bullet_count} bullets, but you must generate EXACTLY {bullet_count} bullets for the new version.
"""

        # Reinforce user request priority if provided
        if user_prompt:
            # Build reminders based on whether we're preserving a table
            if current_has_table:
                # Table preservation mode - don't mention bullet count
                base_prompt += f"""

FINAL REMINDER:
1. Your response must directly address the user's request: "{user_prompt}"
2. ALL facts must be accurate to the context of: {topic}
3. For historical events, use ONLY the names, dates, and facts from that specific time period
4. VERIFY that all people, dates, and events mentioned are from the correct time period of {topic}
"""
            else:
                # Bullet-points mode
                base_prompt += f"""

FINAL REMINDER:
1. Your response must directly address the user's request: "{user_prompt}"
2. ALL facts must be accurate to the context of: {topic}
3. For historical events, use ONLY the names, dates, and facts from that specific time period
4. Generate EXACTLY {bullet_count} bullets that focus on this specific request
5. VERIFY that all people, dates, and events mentioned are from the correct time period of {topic}
"""

        # Schema-only output requirements with user-request-prioritized content rules
        content_rules = ""
        if user_prompt:
            # User request provided - prioritize it regardless of content sources
            if has_current_slide and has_document_context:
                content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' using both current slide content and document content as supporting evidence."
            elif has_current_slide and not has_document_context:
                content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' by modifying/enhancing the current slide content accordingly."
            elif has_document_context and not has_current_slide:
                content_rules = f"- PRIORITY: Address the user's request '{user_prompt}' using information from the document content as supporting evidence."
            else:
                # No document content - use AI generation with strict temporal constraints
                content_rules = f"""- CRITICAL: Address the user's request '{user_prompt}' using ONLY facts that are directly related to {topic}.
- For historical events: Use ONLY the names, dates, and facts from the specific time period of {topic}.
- Example: If {topic} is about an event in 2001, use the Prime Minister/President who served in 2001, NOT current leaders.
- DO NOT use recent or current information unless {topic} is explicitly about recent events.
- If you cannot determine specific historical facts, state "Information not available" rather than guessing."""
        else:
            # No user request - standard content rules
            if has_current_slide and has_document_context:
                content_rules = "- Use both current slide content and document content together to create comprehensive information."
            elif has_current_slide and not has_document_context:
                content_rules = "- Use the current slide content as foundation for the slide."
            elif has_document_context and not has_current_slide:
                content_rules = "- Use information from the document content; do not invent facts not supported by the document."
            else:
                # No document content - use AI generation with strict temporal constraints
                content_rules = f"""- Generate educational content about {topic} specifically.
- For historical events: Use ONLY facts from the documented time period of {topic}.
- DO NOT mix facts from different time periods (e.g., don't use 2024 leaders for 2001 events).
- If uncertain about specific facts, use general descriptions rather than inventing details.
- All content must be verifiable and specific to {topic}."""

        # Get model limits for table capabilities
        limits = get_model_limits(self.generation_model_name if hasattr(self, 'generation_model_name') else "llama3.1:8b")

        # CRITICAL: Preserve original slide format unless user explicitly requests change
        current_slide_type = current_slide.get('type') if current_slide else None
        # Note: current_has_table is already defined at the top of this function

        # DEBUG: Log current slide analysis
        print(f"\n🔍 [DEBUG - TABLE PRESERVATION] Slide format analysis:")
        print(f"   Current slide type: {current_slide_type}")
        print(f"   Has table data: {current_has_table}")
        if current_has_table:
            table_data = current_slide.get('table', {})
            print(f"   Table headers: {table_data.get('headers', [])}")
            print(f"   Table rows: {len(table_data.get('rows', []))} rows")

        # Detect explicit format change requests
        format_change_to_bullets = user_prompt and any(kw in user_prompt.lower() for kw in [
            "convert to bullet", "make it bullet", "change to bullet", "as bullet points"
        ])
        format_change_to_table = user_prompt and any(kw in user_prompt.lower() for kw in [
            "convert to table", "make it table", "change to table", "as a table"
        ])

        print(f"   User prompt: '{user_prompt}'")
        print(f"   Format change to bullets: {format_change_to_bullets}")
        print(f"   Format change to table: {format_change_to_table}")

        # Determine if we should use table format
        user_wants_table = False

        if format_change_to_bullets:
            # User explicitly wants bullets - honor that request
            user_wants_table = False
            print(f"   ✓ Decision: BULLETS (explicit user request)")
        elif format_change_to_table:
            # User explicitly wants table - honor that request
            user_wants_table = True
            print(f"   ✓ Decision: TABLE (explicit user request)")
        elif current_has_table:
            # Current slide is a table and user didn't ask to change format - PRESERVE TABLE
            user_wants_table = True
            print(f"   ✓ Decision: PRESERVE TABLE (current slide has table)")
        elif user_prompt:
            # New prompt or bullet slide - check for comparison keywords
            table_keywords = ["table", "compare", "comparison", "versus", "vs", "vs."]
            user_wants_table = any(keyword in user_prompt.lower() for keyword in table_keywords)
            print(f"   ✓ Decision: {'TABLE' if user_wants_table else 'BULLETS'} (keyword check)")

        print(f"   → Final decision: user_wants_table = {user_wants_table}\n")

        # Build type options based on model capabilities and user request
        # MIXED TYPE DISABLED - Frontend doesn't support mixed type properly
        # if user_wants_table and limits["supports_mixed"]:
        #     type_options = '"bullet-points" | "table" | "mixed"'
        #     slide_structure_examples = f"""
        #   For bullet-points:
        #     - "type": "bullet-points"
        #     - "bullets": array of exactly {bullet_count} strings
        #
        #   For table (use when user requests comparison/table):
        #     - "type": "table"
        #     - "table": {{
        #         "headers": [string, ...],  // Max {limits['max_columns']} columns
        #         "rows": [[string, ...], ...]  // Max {limits['max_rows']} rows, each row must have same length as headers
        #       }}
        #
        #   For mixed:
        #     - "type": "mixed"
        #     - "bullets": array of 2-3 strings (context)
        #     - "table": same as above (max 5 rows)
        # """
        # elif user_wants_table:

        # Build schema options respecting user intent and format preservation
        print(f"\n🔧 [DEBUG - SCHEMA DECISION] Determining schema options:")
        print(f"   format_change_to_bullets: {format_change_to_bullets}")
        print(f"   format_change_to_table: {format_change_to_table}")
        print(f"   current_slide_type: {current_slide_type}")
        print(f"   user_wants_table: {user_wants_table}")

        if format_change_to_bullets:
            # User explicitly wants bullets - only offer bullets
            type_options = '"bullet-points"'
            slide_structure_examples = f"""
  - "type": "bullet-points"
  - "bullets": array of exactly {bullet_count} strings
"""
            print(f"   → SCHEMA: ONLY BULLETS (user explicitly requested conversion)")
        elif current_slide_type == 'table' and user_wants_table and not format_change_to_table:
            # Preserving table format (no explicit format change requested) - only offer table
            type_options = '"table"'
            slide_structure_examples = f"""
  - "type": "table"
  - "table": {{
      "headers": [string, ...],  // Max {limits['max_columns']} columns
      "rows": [[string, ...], ...]  // Max {limits['max_rows']} rows, each row must have same length as headers
    }}
"""
            print(f"   → SCHEMA: ONLY TABLE (preserving format, no explicit change)")
        elif user_wants_table:
            # Creating new table or explicit table request - offer both for flexibility
            type_options = '"bullet-points" | "table"'
            slide_structure_examples = f"""
  For bullet-points:
    - "type": "bullet-points"
    - "bullets": array of exactly {bullet_count} strings

  For table (use when user requests comparison/table):
    - "type": "table"
    - "table": {{
        "headers": [string, ...],  // Max {limits['max_columns']} columns
        "rows": [[string, ...], ...]  // Max {limits['max_rows']} rows, each row must have same length as headers
      }}
"""
            print(f"   → SCHEMA: BOTH OPTIONS (creating new table or explicit request)")
        else:
            # No table requested, standard bullets only
            type_options = '"bullet-points"'
            slide_structure_examples = f"""
  - "type": "bullet-points"
  - "bullets": array of exactly {bullet_count} strings
"""
            print(f"   → SCHEMA: ONLY BULLETS (no table requested)")

        print(f"   Final type_options: {type_options}")

        # Add table-specific instructions if user wants a table
        table_instructions = ""
        if user_wants_table:
            print(f"\n📋 [DEBUG - TABLE INSTRUCTIONS] Building table-specific guidance:")
            if current_has_table:
                # Preserving table format - provide context and let LLM decide content
                current_table_headers = current_slide.get('table', {}).get('headers', [])
                headers_str = ' | '.join(current_table_headers)

                print(f"   Current table headers: {current_table_headers}")

                # Extract comparison entities (non-feature columns) for context
                comparison_entities = [h for h in current_table_headers if h.lower() not in ['feature', 'aspect', 'category', 'metric', 'attribute']]

                print(f"   Extracted comparison entities: {comparison_entities}")

                if comparison_entities:
                    comparison_context = f"Currently comparing: {' vs '.join(comparison_entities)}"
                else:
                    comparison_context = f"Current structure: {headers_str}"

                print(f"   Comparison context: {comparison_context}")

                table_instructions = f"""
CURRENT SLIDE CONTEXT:
- Format: TABLE (comparison table)
- {comparison_context}
- Current headers: [{headers_str}]

YOUR TASK - Analyze user's request and decide:
1. If user wants to UPDATE the existing comparison (e.g., "add stats", "include figures"):
   → Keep the same comparison entities ({' vs '.join(comparison_entities) if comparison_entities else 'same structure'})
   → Update the row data to address user's request

2. If user wants to CHANGE the comparison (e.g., "compare X vs Y instead"):
   → Update headers to reflect new comparison entities
   → Generate appropriate comparison data

3. If user wants DIFFERENT content entirely:
   → Regenerate table with appropriate structure for the new request

REQUIREMENTS:
- Use "type": "table" to maintain table format
- All rows must have the same number of cells as headers
- Keep cells concise (max 50 chars each)
- Put requested stats/figures IN the table cells, not as separate bullets
"""
            else:
                # Creating new table
                print(f"   → Creating NEW table instructions")
                table_instructions = f"""
IMPORTANT - User requested a table/comparison:
- Use "type": "table" to create a comparison table
- Headers: First column should be the attribute/feature name, other columns are entities being compared
- Example for "India vs Pakistan": headers = ["Feature", "India", "Pakistan"], rows = [["Navy Size", "...", "..."], ...]
- All rows MUST have exactly the same number of cells as headers
- Keep cells concise (max 50 chars each)
- If table exceeds {limits['max_columns']} columns or {limits['max_rows']} rows, use bullet-points with comparison info instead
"""
        else:
            print(f"\n📋 [DEBUG - TABLE INSTRUCTIONS] No table instructions (bullet-points slide)")

        print(f"\n📝 [DEBUG - PROMPT CONSTRUCTION] Building final prompt:")
        print(f"   type_options in schema: {type_options}")
        print(f"   Table instructions included: {len(table_instructions) > 0}")
        if len(table_instructions) > 0:
            print(f"   Table instructions preview (first 150 chars): {table_instructions[:150]}...")

        base_prompt += f"""
Output requirements:
- Return only a JSON array with exactly 1 slide object.
- The slide object must include:
  - "slide": 1
  - "type": {type_options}
  - "title": concise string related to {slide_focus} (MAXIMUM 60 chars)
  {slide_structure_examples}
{table_instructions}
Rules:
{content_rules}
- Prefer concrete numbers, dates, and named entities when available from any content source.
- No markdown, no code fences, no prose, no examples.
- Do not include anything before or after the JSON array.

Respond with the JSON array only.
"""
        return base_prompt


    # ----------------------------
    # Parsing
    # ----------------------------
    def _fix_llama_table_structure(self, slides: List[Dict], model_name: str = "") -> List[Dict]:
        """
        🔧 POST-PROCESSING: Fix llama3.1:8b's malformed JSON structure
        llama3.1:8b sometimes generates table as a separate array element instead of nested
        Example: [{"slide": 1, "type": "table", "title": "..."}, {"table": {...}}]
        We need to merge ALL separated table objects with their parent slides

        Only applies for llama3.1:8b model - gpt-oss:20b generates correct structure
        """
        # Only apply fix for llama3.1:8b
        if "llama" not in model_name.lower():
            print(f"   [POST-PROCESS] Skipping llama fix for model: {model_name}")
            return slides

        print(f"   [POST-PROCESS] Checking for llama3.1:8b table structure issues...")
        print(f"   [POST-PROCESS] Input: {len(slides)} elements")

        # Process all slides and merge separated tables
        fixed_slides = []
        i = 0
        tables_merged = 0

        while i < len(slides):
            current = slides[i]

            # Check if this is a valid slide object (has 'slide' or 'title' or 'type')
            is_slide = isinstance(current, dict) and ('slide' in current or 'title' in current or 'type' in current)

            if is_slide:
                # Check if next element is a separated table for THIS slide
                if i + 1 < len(slides):
                    next_elem = slides[i + 1]
                    # A separated table object has table/headers but NO slide metadata
                    is_table_obj = (isinstance(next_elem, dict) and
                                    ('table' in next_elem or 'headers' in next_elem) and
                                    'slide' not in next_elem and
                                    'type' not in next_elem and
                                    'title' not in next_elem and
                                    'bullets' not in next_elem)

                    if is_table_obj and current.get('type') == 'table':
                        # Merge the separated table into current slide
                        if 'table' in next_elem:
                            current['table'] = next_elem['table']
                        elif 'headers' in next_elem:
                            current['table'] = next_elem

                        tables_merged += 1
                        print(f"   [POST-PROCESS] ✓ Merged separated table into slide {current.get('slide', '?')}")
                        i += 2  # Skip the table object
                    else:
                        i += 1
                else:
                    i += 1

                fixed_slides.append(current)
            else:
                # Not a valid slide, skip it
                print(f"   [POST-PROCESS] ⚠️ Skipping invalid element at index {i}")
                i += 1

        print(f"   [POST-PROCESS] Output: {len(fixed_slides)} slides ({tables_merged} tables merged)")
        return fixed_slides

    def parse_slides_simple(self, response: str, model_name: str = "") -> Dict[str, Any]:
        """
        Simplified parsing using json-repair library (98% success rate)
        Strategy: Try direct parse → Use json-repair → Extract objects as last resort
        """
        print(f"[PARSE] Starting response parsing ({len(response)} chars)")

        try:
            # Clean response
            response = response.strip()

            # Strategy 1: Try direct JSON parsing first (fastest path)
            print(f"[PARSE] Strategy 1: Direct JSON parsing...")
            try:
                parsed = json.loads(response)
                print(f"[PARSE] ✓ Direct JSON parse succeeded!")

                # Handle different response formats
                if isinstance(parsed, dict):
                    if "slides" in parsed and isinstance(parsed["slides"], list):
                        print(f"[PARSE] Format: {{\"slides\": [...]}} with {len(parsed['slides'])} slides")
                        fixed_slides = self._fix_llama_table_structure(parsed["slides"], model_name)
                        return {"success": True, "slides": fixed_slides}
                    elif "title" in parsed and ("bullets" in parsed or "table" in parsed):
                        print(f"[PARSE] Format: Single slide object")
                        fixed_slides = self._fix_llama_table_structure([parsed], model_name)
                        return {"success": True, "slides": fixed_slides}
                    else:
                        print(f"[PARSE] Invalid dict structure")
                        return {"success": False, "error": "Invalid slide object structure"}

                if isinstance(parsed, list) and parsed:
                    print(f"[PARSE] Format: Array with {len(parsed)} slides")
                    fixed_slides = self._fix_llama_table_structure(parsed, model_name)
                    return {"success": True, "slides": fixed_slides}

                return {"success": False, "error": "Invalid format"}

            except json.JSONDecodeError as e:
                print(f"[PARSE] ✗ Direct parse failed: {e.msg} at position {e.colno}")
                # Debug: Show the problematic area
                start = max(0, e.colno - 30)
                end = min(len(response), e.colno + 30)
                snippet = response[start:end]
                print(f"[PARSE] DEBUG: Context around position {e.colno}: ...{snippet}...")
                if e.colno < len(response):
                    print(f"[PARSE] DEBUG: Character at position {e.colno}: '{response[e.colno]}' (ASCII {ord(response[e.colno])})")

                # Pre-process: Fix common llama issues before json-repair
                # Issue: Unquoted numbers in arrays like [50,000] or [2 million] should be ["50,000"] or ["2 million"]
                import re
                print(f"[PARSE] Pre-processing: Fixing unquoted values in arrays...")
                print(f"[PARSE] Original length: {len(response)} chars")

                # Fix 1: Unquoted numbers with commas: 50,000 → "50,000"
                response_fixed, count1 = re.subn(r'(?<=[,\[])\s*(\d{1,3}(?:,\d{3})+)\s*(?=[,\]])', r'"\1"', response)
                print(f"[PARSE] Fix 1 (numbers with commas): {count1} replacements, {len(response_fixed)} chars")

                # Fix 2: Unquoted numbers with units: 2 million, 10 billion → "2 million", "10 billion"
                response_fixed, count2 = re.subn(r'(?<=[,\[])\s*(\d+(?:\.\d+)?\s+(?:million|billion|thousand|hundred|dozen|lakh|crore))\s*(?=[,\]])', r'"\1"', response_fixed, flags=re.IGNORECASE)
                print(f"[PARSE] Fix 2 (numbers with units): {count2} replacements, {len(response_fixed)} chars")

                # Fix 3: Unquoted plain numbers in arrays: 50000 → "50000"
                response_fixed, count3 = re.subn(r'(?<=[,\[])\s*(\d+)\s*(?=[,\]])', r'"\1"', response_fixed)
                print(f"[PARSE] Fix 3 (plain numbers): {count3} replacements, {len(response_fixed)} chars")

                print(f"[PARSE] Pre-processing complete: {count1 + count2 + count3} total fixes, {len(response_fixed)} chars")

                # Debug: Show a snippet if we suspect unquoted values
                if "million" in response or "billion" in response or "thousand" in response:
                    # Find the problematic area
                    import re as re_debug
                    matches = re_debug.finditer(r'\[\s*[^\]]*(?:million|billion|thousand)[^\]]*\]', response, flags=re.IGNORECASE)
                    for i, match in enumerate(matches):
                        if i < 3:  # Show first 3 matches
                            print(f"[PARSE] DEBUG: Found array with unit: {match.group()}")

                # Strategy 2: Use json-repair library (battle-tested, 98% success)
                print(f"[PARSE] Strategy 2: Trying json-repair...")
                try:
                    repaired = repair_json(response_fixed)
                    print(f"[PARSE] json-repair output: {len(repaired)} chars (input was {len(response_fixed)} chars)")

                    # Debug: Show what json-repair produced if data was truncated
                    if len(repaired) < len(response_fixed):
                        print(f"[PARSE] ⚠️ json-repair TRUNCATED {len(response_fixed) - len(repaired)} chars!")
                        print(f"[PARSE] DEBUG: json-repair output preview:")
                        print(repaired[:500] + "..." if len(repaired) > 500 else repaired)

                    parsed = json.loads(repaired)
                    print(f"[PARSE] ✓ json-repair succeeded!")

                    # Handle different response formats after repair
                    if isinstance(parsed, dict):
                        if "slides" in parsed and isinstance(parsed["slides"], list):
                            slide_count = len(parsed['slides'])
                            print(f"[PARSE] Repaired: {{\"slides\": [...]}} with {slide_count} slides")
                            if slide_count < 6:
                                print(f"[PARSE] ⚠️  WARNING: Expected 6 slides, got {slide_count}. Data may be truncated!")
                            fixed_slides = self._fix_llama_table_structure(parsed["slides"], model_name)
                            return {"success": True, "slides": fixed_slides}
                        elif "title" in parsed and ("bullets" in parsed or "table" in parsed):
                            print(f"[PARSE] Repaired: Single slide object")
                            fixed_slides = self._fix_llama_table_structure([parsed], model_name)
                            return {"success": True, "slides": fixed_slides}

                    if isinstance(parsed, list) and parsed:
                        print(f"[PARSE] Repaired: Array with {len(parsed)} slides")
                        fixed_slides = self._fix_llama_table_structure(parsed, model_name)
                        return {"success": True, "slides": fixed_slides}

                    print(f"[PARSE] Repaired JSON has invalid structure")

                except Exception as repair_error:
                    print(f"[PARSE] ✗ json-repair failed: {repair_error}")

                # Strategy 3: Last resort - extract slide objects with regex
                print(f"[PARSE] Strategy 3: Regex extraction (last resort)...")
                try:
                    extracted_slides = self._extract_slide_objects(response)
                    if extracted_slides:
                        print(f"[PARSE] ✓ Extracted {len(extracted_slides)} slides via regex")
                        fixed_slides = self._fix_llama_table_structure(extracted_slides, model_name)
                        return {"success": True, "slides": fixed_slides}
                    else:
                        print(f"[PARSE] ✗ No slides extracted")
                except Exception as extract_error:
                    print(f"[PARSE] ✗ Extraction failed: {extract_error}")

                # All strategies failed
                print(f"[PARSE] ✗✗✗ All parsing strategies failed ✗✗✗")
                return {"success": False, "error": f"All parsing failed. Original error: {str(e)}"}

        except Exception as e:
            print(f"[PARSE] Unexpected error: {e}")
            return {"success": False, "error": f"Parsing error: {str(e)}"}

    # ----------------------------
    # Validation
    # ----------------------------
    def validate_simple(self, slides: List[Dict], tone: str = "concise", bullet_count: Optional[int] = None) -> List[Dict]:
        """Validate and fix slide structure. Enforce dynamic bullet count and tone-specific length limits."""
        fixed_slides = []

        # Get tone-specific limits
        tone_spec = self._resolve_tone(tone)
        min_len = tone_spec.bullet_min_len
        max_len = tone_spec.bullet_max_len

        for i, slide in enumerate(slides, 1):
            # Ensure required fields exist
            if "slide" not in slide:
                slide["slide"] = i
            if "type" not in slide:
                slide["type"] = DEFAULT_SLIDE_STRUCTURE["type"]
            if "title" not in slide:
                slide["title"] = f"Slide {i}"

            slide_type = slide.get("type", "bullet-points")

            # Handle different slide types appropriately
            if slide_type == "table":
                # Table slides: preserve table data, add empty bullets for frontend compatibility
                if "table" not in slide:
                    print(f"[VALIDATE] Warning: Slide {i} is type 'table' but has no table data")
                else:
                    print(f"[VALIDATE] Table slide {i}: Preserving table with {len(slide['table'].get('headers', []))} columns, {len(slide['table'].get('rows', []))} rows")
                # Add empty bullets array for frontend compatibility (prevents undefined errors)
                if "bullets" not in slide:
                    slide["bullets"] = []

            # MIXED TYPE DISABLED - Frontend doesn't support mixed type properly
            # elif slide_type == "mixed":
            #     # Mixed slides: need both bullets and table
            #     if "table" not in slide:
            #         print(f"[VALIDATE] Warning: Slide {i} is type 'mixed' but has no table data")
            #     if "bullets" not in slide or not isinstance(slide["bullets"], list):
            #         # Add minimal bullets for mixed type
            #         slide["bullets"] = ["TBD"] * 2  # Mixed slides typically have 2-3 bullets

            else:  # bullet-points (default)
                # Only bullet-points slides need bullet validation
                if "bullets" not in slide or not isinstance(slide["bullets"], list):
                    # Use requested bullet count or default
                    target_bullets = bullet_count if bullet_count else DEFAULT_BULLET_COUNT
                    slide["bullets"] = ["TBD"] * target_bullets

                bullets = slide["bullets"]

                # Determine target bullet count for this slide
                # Priority: 1) explicit bullet_count param, 2) existing bullet count, 3) default
                if bullet_count is not None:
                    target_bullets = bullet_count
                elif len(bullets) > 0 and bullets[0] != "TBD":
                    # Preserve existing non-TBD bullet count
                    target_bullets = len(bullets)
                else:
                    target_bullets = DEFAULT_BULLET_COUNT

                # Ensure bullet count is within global limits
                target_bullets = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, target_bullets))

                # Adjust bullet count to match target
                while len(bullets) < target_bullets:
                    bullets.append("TBD")
                if len(bullets) > target_bullets:
                    bullets = bullets[:target_bullets]

                # Remove aggressive truncation - rely on prompt engineering for length control
                # The prompts already specify exact character limits, so validation truncation is unnecessary
                # and causes abrupt mid-sentence cuts. Let the LLM handle length constraints naturally.

                slide["bullets"] = bullets

            fixed_slides.append(slide)

        return fixed_slides

    # ----------------------------
    # AI-Fill Helper (micro-retrieval → guarded fallback → pad)
    # ----------------------------
    def _ai_fill_missing_slides(
        self,
        slides: List[Dict[str, Any]],
        topic: str,
        num_slides: int,
        file_paths: Optional[List[str]],
        model_role: str = "primary",
        max_attempts_per_slide: int = 1,
        tone: str = "concise",
        bullet_count: int = 4,
        retrieved_context: str = "",  # NEW: Pre-retrieved context to prevent grounding loss
    ) -> List[Dict[str, Any]]:
        """
        Try to replace 'TBD' padding with AI-generated slides, safely.
        Strategy:
          - Ensure exact count first (truncate/pad with 'TBD')
          - For each 'TBD' slide, attempt per-slide retrieval (desired_slides=1)
          - If context still weak, use guarded topic-only fallback (no fabricated numbers/dates)
          - If generation/parse fails, keep 'TBD'
        """

        def _needs_refill(slide: Dict[str, Any]) -> bool:
            # Table slides are always valid (they don't have bullets)
            if slide.get("type") == "table":
                return False

            bullets = slide.get("bullets", [])
            # Only refill for TBD or severely lacking bullets (less than 50% of target)
            if any(b.strip().upper() == "TBD" for b in bullets):
                return True
            if len(bullets) < max(2, bullet_count // 2):
                return True
            return False

        def _make_pad(i: int) -> Dict[str, Any]:
            return {
                "slide": i,
                "type": DEFAULT_SLIDE_STRUCTURE["type"],
                "title": f"Slide {i}",
                "bullets": ["TBD"] * bullet_count,
                "source": "fallback-pad",
            }

        llm = self._get_model(model_role)

        # Enforce target length (we'll try to replace pads next)
        if len(slides) > num_slides:
            slides = slides[:num_slides]
        while len(slides) < num_slides:
            slides.append(_make_pad(len(slides) + 1))

        # Check if we already have enough valid slides - if so, skip AI fill entirely
        valid_slides_count = sum(1 for slide in slides if not _needs_refill(slide))
        if valid_slides_count >= num_slides:
            print(f"✅ Already have {valid_slides_count} valid slides out of {num_slides} requested - skipping AI fill to prevent duplicates")
            return slides[:num_slides]

        # Avoid duplicates: pass covered titles as hint
        covered_titles = [s.get("title", "").strip() for s in slides if s.get("title")]
        covered_hint = "; ".join([t for t in covered_titles if t])

        for idx in range(num_slides):
            s_idx = idx + 1
            slide = slides[idx]
            if not _needs_refill(slide):
                continue

            focus = slide.get("title") or f"{topic} — Additional coverage (slide {s_idx})"

            # CRITICAL FIX: Use pre-retrieved context to prevent grounding loss
            ctx = ""
            if retrieved_context:
                # Use the context that was retrieved during initial generation
                # This prevents context loss and ensures grounding
                ctx = retrieved_context
                print(f"[AI_FILL]   Slide {s_idx}: Using pre-retrieved context ({len(ctx)} chars) - GROUNDED ✓")
            else:
                # Fallback: try cache, then files (only if no pre-retrieved context)
                print(f"[AI_FILL]   Slide {s_idx}: No pre-retrieved context, attempting fallback retrieval...")
                try:
                    # Pass None instead of file_paths to use cached vectorstore
                    ctx = self.retrieval_engine.enhanced_extract_document_context(
                        None, topic, focus, desired_slides=1,
                        bullet_count=bullet_count, user_prompt=None
                    )
                    print(f"[AI_FILL]   Slide {s_idx}: Retrieved context from cache ({len(ctx)} chars)")
                except ValueError as e:
                    # No cache available - try with file_paths if provided
                    print(f"[AI_FILL]   Slide {s_idx}: Cache lookup failed: {e}")
                    if file_paths:
                        print(f"[AI_FILL]   Slide {s_idx}: Falling back to file_paths: {len(file_paths)} files")
                        try:
                            ctx = self.retrieval_engine.enhanced_extract_document_context(
                                file_paths, topic, focus, desired_slides=1,
                                bullet_count=bullet_count, user_prompt=None
                            )
                            print(f"[AI_FILL]   Slide {s_idx}: Retrieved context from files ({len(ctx)} chars)")
                        except Exception as file_err:
                            print(f"[AI_FILL]   Slide {s_idx}: File retrieval also failed: {file_err}")
                    else:
                        print(f"[AI_FILL]   Slide {s_idx}: ⚠️ WARNING: No file_paths available, generating WITHOUT grounding!")
                except Exception as e:
                    print(f"[AI_FILL]   Slide {s_idx}: Unexpected error during retrieval: {e}")

            # Safety check: if no context was retrieved for a document-based presentation, warn loudly
            if not ctx and (file_paths or retrieved_context):
                print(f"[AI_FILL]   Slide {s_idx}: ❌ CRITICAL: Document was provided but NO CONTEXT retrieved - output may contain hallucinations!")

            # Get tone specifications
            tone_spec = self._resolve_tone(tone)
            
            # Guardrails with tone enforcement
            guard = (
                "Rules:\n"
                f"- Each bullet MUST be between {tone_spec.bullet_min_len} and {tone_spec.bullet_max_len} characters.\n"
                f"- Generate EXACTLY {bullet_count} bullets, not more, not less.\n"
                "- Do NOT invent statistics, dates, quotes, names, or citations.\n"
                "- If the document context lacks specifics, write qualitative, general bullets.\n"
                "- Avoid repeating content already covered: " + covered_hint + "\n"
                "- No placeholders like 'Additional point related to ...'.\n"
                "- Respond with the JSON array only."
            )

            # Use proper prompt templates with few-shot examples
            # IMPORTANT: Include topic context to prevent hallucination
            if ctx:
                prompt = f"""Create exactly 1 slide about "{focus}" IN THE CONTEXT OF: {topic}

IMPORTANT: This slide is part of a presentation about "{topic}". All content must be historically and factually accurate to {topic}.

Document context:
{ctx}

Tone: {tone_spec.name}
Bullet length: {tone_spec.bullet_min_len}-{tone_spec.bullet_max_len} characters

Generate EXACTLY {bullet_count} bullets using ONLY information from the document context above.

CRITICAL OUTPUT REQUIREMENTS:
- Return ONLY valid JSON
- NO explanatory text before or after
- NO markdown code blocks
- NO "Here is..." or similar phrases
- Start directly with [

Expected format:
[{{"slide": 1, "type": "bullet-points", "title": "{focus}", "bullets": ["point1", "point2", "point3", "point4"]}}]"""
            else:
                prompt = f"""Create exactly 1 slide about "{focus}" IN THE CONTEXT OF: {topic}

CRITICAL: This slide is part of a presentation about "{topic}". All content must be historically and factually accurate to {topic}.

NO DOCUMENT AVAILABLE - Use general knowledge with strict constraints:
- For historical events: Use ONLY facts from the documented time period of {topic}
- DO NOT mix facts from different time periods
- If uncertain about specific facts, use general descriptions
- All content must be verifiable and specific to {topic}

Tone: {tone_spec.name}
Bullet length: {tone_spec.bullet_min_len}-{tone_spec.bullet_max_len} characters

Generate EXACTLY {bullet_count} bullets about {focus} in the context of {topic}.

CRITICAL OUTPUT REQUIREMENTS:
- Return ONLY valid JSON
- NO explanatory text before or after
- NO markdown code blocks
- NO "Here is..." or similar phrases
- Start directly with [

Expected format:
[{{"slide": 1, "type": "bullet-points", "title": "{focus}", "bullets": ["point1", "point2", "point3", "point4"]}}]"""

            # Try a few times to get a clean slide
            attempt = 0
            new_slide = None
            model_name = self.models.get(model_role, "unknown")
            while attempt < max_attempts_per_slide and new_slide is None:
                attempt += 1
                try:
                    resp = llm.invoke(prompt)
                    parsed = self.parse_slides_simple(resp.content, model_name=model_name)
                    if parsed["success"]:
                        candidate = self.validate_simple(parsed["slides"], tone=tone, bullet_count=DEFAULT_SLIDE_STRUCTURE.get("default_bullets", DEFAULT_BULLET_COUNT))[0]
                        candidate["slide"] = s_idx
                        if all(b.strip() and b.strip().upper() != "TBD" for b in candidate.get("bullets", [])):
                            new_slide = candidate
                            break
                except Exception:
                    pass

            if new_slide:
                print(f"[AI_FILL]   Slide {s_idx}: Successfully generated after {attempt} attempts")
                print(f"[AI_FILL]   Slide {s_idx}: Title = '{new_slide.get('title', 'N/A')}'")
                slides[idx] = new_slide
            else:
                print(f"[AI_FILL]   Slide {s_idx}: All attempts failed, using padding slide")
                slides[idx] = _make_pad(s_idx)

        print(f"[AI_FILL] AI fill process complete")
        final_valid = sum(1 for slide in slides if not _needs_refill(slide))
        print(f"[AI_FILL] Final result: {final_valid}/{len(slides)} slides are valid")
        print(f"[AI_FILL] Returning {len(slides)} slides")
        return slides

    # ----------------------------
    # Layer 3: Per-slide fallback generation
    # ----------------------------
    def _generate_slides_individually(
        self,
        topic: str,
        file_paths: Optional[List[str]],
        num_slides: int,
        model_role: str = "primary",
        tone: str = "concise",
    ) -> Dict[str, Any]:
        """
        Layer 3: Generate slides one by one when bulk parsing fails
        Guaranteed to work but slower (num_slides * LLM calls)
        """
        print(f"🔄 Layer 3: Generating {num_slides} slides individually (slow but guaranteed)")
        
        # Create slide titles first to maintain coherence
        slide_titles = [
            f"Introduction to {topic}",
            f"Key Concepts in {topic}",
            f"Methodology and Approach",
            f"Results and Findings", 
            f"Applications and Benefits",
            f"Challenges and Limitations",
            f"Future Directions",
            f"Case Studies",
            f"Best Practices",
            f"Implementation Strategy",
            f"Technical Details",
            f"Performance Analysis",
            f"Comparative Analysis", 
            f"Industry Impact",
            f"Research Implications",
            f"Practical Considerations",
            f"Tools and Technologies",
            f"Risk Assessment",
            f"Success Metrics",
            f"Conclusion and Summary"
        ]
        
        # Ensure we have enough titles
        while len(slide_titles) < num_slides:
            slide_titles.append(f"Additional Topic {len(slide_titles) + 1}")
        
        slides = []
        successful_slides = 0
        
        for i in range(num_slides):
            slide_title = slide_titles[i]
            print(f"🔄 Generating slide {i+1}/{num_slides}: {slide_title}")
            
            # Use per-slide context extraction
            context = ""
            if file_paths:
                context = self.retrieval_engine.enhanced_extract_document_context(
                    file_paths, topic, slide_title, desired_slides=1,
                    bullet_count=DEFAULT_SLIDE_STRUCTURE.get("default_bullets", DEFAULT_BULLET_COUNT),
                    user_prompt=None
                )
            
            # Generate single slide
            single_slide_result = self.regenerate_single_slide(
                slide_number=i+1,
                slide_title=slide_title,
                topic=topic,
                file_paths=file_paths,
                model_role=model_role,
                tone=tone
            )
            
            if single_slide_result["success"]:
                slides.append(single_slide_result["slide"])
                successful_slides += 1
            else:
                # Create fallback slide if individual generation fails
                fallback_slide = {
                    "slide": i + 1,
                    "type": "bullet-points",
                    "title": slide_title,
                    "bullets": [
                        f"Key aspect of {topic}",
                        f"Important consideration for {slide_title.lower()}",
                        f"Relevant detail about the topic",
                        f"Supporting information"
                    ]
                }
                slides.append(fallback_slide)
        
        print(f"✅ Layer 3 complete: {successful_slides}/{num_slides} slides generated successfully")
        
        return {
            "success": True,
            "slides": slides,
            "total_slides": len(slides),
            "requested_slides": num_slides,
            "approach": "individual_slide_generation",
            "topic": topic,
            "model_used": self.models.get(model_role, "unknown"),
            "model_role": model_role,
            "tone": tone,
            "generation_method": "per_slide_fallback",
            "individual_success_rate": f"{successful_slides}/{num_slides}",
            "context_length": 0  # Individual context lengths vary
        }

    # ----------------------------
    # Main flows
    # ----------------------------
    def _generate_slides_direct(self, prompt: str, model_role: str = "primary") -> Dict[str, Any]:
        """
        Generate slides using direct LLM call and manual parsing (simplified approach)
        """
        try:
            llm = self._get_model(model_role)
            model_name = self.models.get(model_role, "unknown")

            print(f"\n[DIRECT_GEN] Invoking LLM for model_role: {model_role}")
            print(f"[DIRECT_GEN] Model name: {model_name}")

            response = llm.invoke(prompt)

            # Ensure we have a string to parse
            content = response.content if hasattr(response, 'content') else str(response)

            print(f"[DIRECT_GEN] LLM response received ({len(content)} chars)")
            print(f"[DIRECT_GEN] ===== FULL LLM RESPONSE START =====")
            print(content)
            print(f"[DIRECT_GEN] ===== FULL LLM RESPONSE END =====")

            # Direct manual parsing - always works
            parse_result = self.parse_slides_simple(content, model_name=model_name)
            
            if parse_result.get("success") and parse_result.get("slides"):
                slides = parse_result["slides"]
                return {
                    "success": True,
                    "slides": slides,
                    "method": "direct_manual_parsing",
                    "total_slides": len(slides)
                }
            else:
                return {
                    "success": False,
                    "error": parse_result.get("error", "No valid slides found in response"),
                    "method": "direct_manual_parsing"
                }
                
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "method": "direct_manual_parsing"
            }

    def generate_presentation(
        self,
        topic: str,
        file_paths: Optional[List[str]] = None,
        num_slides: int = 6,
        model_role: str = "primary",
        tone: str = "concise",
        use_structured_output: bool = True,
        user_prompt: Optional[str] = None,
        # bullet_count: int = 4,  # Now using default internally
    ) -> Dict[str, Any]:
        """
        Main generation method for endpoint integration
        - Adaptive retrieval scaling + sufficiency gating
        - Tone-aware prompts
        - Structured output path with fallback parser
        - Exact slide-count enforcement via AI-fill
        - Optional user prompt for custom instructions
        """

        # ===== HANDLE TOPIC EXTRACTION =====
        print(f"\n{'='*80}")
        print(f"[FLOW] PPT GENERATION PIPELINE STARTED")
        print(f"{'='*80}")
        print(f"[FLOW] Topic: {topic}")
        print(f"[FLOW] Num slides: {num_slides}")
        print(f"[FLOW] Tone: {tone}")
        print(f"[FLOW] Files: {len(file_paths) if file_paths else 0}")
        print(f"\n{'='*80}")
        print(f"[FLOW] STAGE 1: TOPIC EXTRACTION & SAFETY CHECK")
        print(f"{'='*80}")

        original_topic = topic  # Store original for reference

        # Check if topic is empty or generic
        if not topic or topic.strip() == "" or topic.lower() in ["presentation", "document-based presentation"]:
            print(f"📋 Topic empty or generic: '{topic}'")

            if user_prompt:
                # Extract topic from user instructions
                print(f"📝 Extracting topic from user prompt...")
                topic = self.extract_topic_from_prompt(user_prompt)
                print(f"✅ Extracted topic: '{topic}'")

            elif file_paths:
                # Use generic document-based title
                topic = "Document-based Presentation"
                print(f"📄 Using document-based topic")

            else:
                # Final fallback
                topic = "Presentation"
                print(f"⚠️ Using fallback topic")

        # ===== SAFETY CHECK =====
        print(f"\n🛡️ [SAFETY CHECK] Validating topic and user prompt...")
        safety_result = self._check_topic_safety(topic, user_prompt)

        if not safety_result["is_safe"]:
            print(f"❌ [SAFETY CHECK FAILED] Topic deemed unsafe")
            return {
                "success": False,
                "error": safety_result["message"],
                "error_type": "SAFETY_VIOLATION",
                "slides": [],
                "total_slides": 0,
                "approach": "blocked",
                "topic": topic
            }
        print(f"✅ [SAFETY CHECK PASSED] Topic is safe to proceed")

        # ===== EXTRACT KEYWORDS FOR ENHANCED RETRIEVAL =====
        keywords = {}
        if topic or user_prompt or file_paths:
            print(f"🎯 Extracting keywords for enhanced retrieval...")
            keywords = self.extract_keywords_from_sources(
                topic=topic,
                user_prompt=user_prompt,
                file_paths=file_paths
            )

        # ===== HANDLE CUSTOM STRUCTURE =====
        custom_structure = None

        if user_prompt:
            print(f"🎯 User prompt provided: '{user_prompt[:100]}...'")

            # Always try to generate custom structure when user_prompt exists
            print(f"📋 Generating custom structure from user instructions...")
            custom_structure = self._generate_custom_structure(
                topic=topic,
                user_prompt=user_prompt,
                num_slides=num_slides,
                file_paths=file_paths
            )

            if custom_structure:
                print(f"✅ Custom structure created with {len(custom_structure)} slides")

                # Use specialized generation for custom structure
                return self._generate_with_custom_structure(
                    topic=topic,
                    structure=custom_structure,
                    file_paths=file_paths,
                    num_slides=num_slides,
                    model_role=model_role,
                    tone=tone,
                    user_prompt=user_prompt,
                    bullet_count=DEFAULT_BULLET_COUNT,
                    keywords=keywords
                )
            else:
                print(f"⚠️ Could not generate custom structure, using standard generation")

        # Continue with existing generation code...
        # ===== END TOPIC/STRUCTURE HANDLING =====

        # Extract document context using enhanced retrieval engine (scaled to ask)
        print(f"\n{'='*80}")
        print(f"[FLOW] STAGE 2: DOCUMENT CONTEXT RETRIEVAL")
        print(f"{'='*80}")
        context = ""
        bullet_count = DEFAULT_BULLET_COUNT  # Use default internally

        if file_paths:
            print(f"[FLOW] Documents provided: {len(file_paths)} file(s)")
            # Create enhanced search query with keywords
            search_topic = topic
            if keywords:
                # Add top 3 keywords to search for better targeting
                top_keywords = list(keywords.keys())[:3]
                search_topic = f"{topic} {' '.join(top_keywords)}"
                print(f"  🔎 Enhanced search: {search_topic}")

            context = self.retrieval_engine.enhanced_extract_document_context(
                file_paths,
                main_topic=topic,
                slide_topic=search_topic,  # Enhanced with keywords
                desired_slides=num_slides,
                bullet_count=bullet_count,
                user_prompt=user_prompt
            )

            # CRITICAL FIX: Store retrieved context for later use by AI fill
            # This prevents context loss when AI fill needs to regenerate slides
            retrieved_context = context  # Save for AI fill
            print(f"[CONTEXT_STORAGE] Stored {len(retrieved_context)} chars of retrieved context for AI fill")

        else:
            retrieved_context = ""  # No documents, no context
            print(f"[FLOW] No documents - will use pure AI generation")

        # ===== PHASE-4 GROUNDED GENERATION (FEATURE FLAG) =====
        # Try Phase-4 first (if enabled + documents available)
        # Falls back to legacy pipeline automatically on any failure
        ENABLE_PHASE4 = True  # Feature flag - set to False to disable

        if ENABLE_PHASE4 and file_paths:
            print(f"\n{'='*80}")
            print(f"[ROUTING] Attempting 4-Phase Grounded Generation")
            print(f"{'='*80}")

            phase4_result = self._generate_4phase(
                topic=topic,
                file_paths=file_paths,
                num_slides=num_slides,
                model_role=model_role,
                tone=tone,
                user_prompt=user_prompt
            )

            if phase4_result:
                print(f"[ROUTING] ✓ Phase-4 succeeded - skipping legacy pipeline")
                return phase4_result
            else:
                print(f"[ROUTING] ⚠️ Phase-4 failed - falling back to legacy pipeline")
                print(f"[ROUTING] (This is normal - legacy is reliable)")

        # ===== LEGACY PIPELINE CONTINUES BELOW (100% PRESERVED) =====
        # Adaptive sufficiency
        print(f"\n{'='*80}")
        print(f"[FLOW] STAGE 3: CONTENT SUFFICIENCY CHECK")
        print(f"{'='*80}")
        use_document_path = self.retrieval_engine.analyze_content_sufficiency(
            context, desired_slides=num_slides
        )

        # Validate bullet count
        bullet_count = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, bullet_count))

        # Tone-aware prompt with optional user instructions
        print(f"\n{'='*80}")
        print(f"[FLOW] STAGE 4: PROMPT CREATION")
        print(f"{'='*80}")
        if use_document_path:
            print(f"[FLOW] Using DOCUMENT-BASED prompt (has sufficient context)")
            prompt = self.create_document_prompt(topic, context, num_slides, tone=tone, bullet_count=bullet_count, user_prompt=user_prompt)
        else:
            print(f"[FLOW] Using FALLBACK prompt (insufficient/no context)")
            prompt = self.create_fallback_prompt(topic, num_slides, tone=tone, bullet_count=bullet_count, user_prompt=user_prompt)

        # Direct manual parsing approach (simplified and faster)
        print(f"\n{'='*80}")
        print(f"[FLOW] STAGE 5: INITIAL SLIDE GENERATION")
        print(f"{'='*80}")
        print(f"🔄 Direct slide generation for topic: {topic}")
        direct_result = self._generate_slides_direct(prompt, model_role)
        
        if direct_result.get("success"):
            slides = direct_result["slides"]
            print(f"\n{'='*80}")
            print(f"[FLOW] STAGE 6: SLIDE VALIDATION")
            print(f"{'='*80}")
            # Validate and fill missing slides
            slides = self.validate_simple(slides, tone=tone, bullet_count=bullet_count)
            print(f"[FLOW] Validation complete: {len(slides)} slides")

            # Check if AI fill is actually needed
            print(f"\n{'='*80}")
            print(f"[FLOW] STAGE 7: AI FILL DECISION")
            print(f"{'='*80}")
            needs_fill = False
            if len(slides) < num_slides:
                needs_fill = True
            else:
                # Check if any slide has TBD or insufficient bullets
                for slide in slides[:num_slides]:
                    slide_type = slide.get("type", "bullet-points")

                    # Skip validation for table slides (they don't have bullets)
                    if slide_type == "table":
                        continue

                    bullets = slide.get("bullets", [])
                    # Only trigger AI fill for TBD bullets, NOT for slight bullet count differences
                    # When documents are provided, allow some flexibility (3 bullets is OK even if target is 4)
                    if any(b.strip().upper() == "TBD" for b in bullets):
                        needs_fill = True
                        break
                    # Only refill if bullets are severely lacking (less than 50% of target)
                    if len(bullets) < max(2, bullet_count // 2):
                        needs_fill = True
                        break
            
            if needs_fill:
                print(f"[FLOW] AI fill NEEDED - will regenerate insufficient slides")
                print(f"\n{'='*80}")
                print(f"[FLOW] STAGE 8: AI FILL EXECUTION")
                print(f"{'='*80}")
                print(f"🔧 AI fill needed: {len(slides)} slides, target: {num_slides}")
                print(f"[CONTEXT_PASS] Passing {len(retrieved_context)} chars of context to AI fill")
                slides = self._ai_fill_missing_slides(
                    slides=slides,
                    topic=topic,
                    num_slides=num_slides,
                    file_paths=file_paths,
                    model_role=model_role,
                    max_attempts_per_slide=1,
                    tone=tone,
                    bullet_count=bullet_count,
                    retrieved_context=retrieved_context,  # CRITICAL: Pass stored context
                )
                print(f"[FLOW] AI fill complete")
            else:
                print(f"[FLOW] AI fill NOT needed - all slides have sufficient content")
                print(f"✅ Skipping AI fill: {len(slides)} valid slides already generated")

            print(f"\n{'='*80}")
            print(f"[FLOW] STAGE 9: FINAL RESULT")
            print(f"{'='*80}")
            print(f"[FLOW] ✅ Generation complete: {len(slides)} slides")
            print(f"[FLOW] Approach: {'Document-based' if use_document_path else 'AI-based'}")
            print(f"{'='*80}\n")

            return {
                "success": True,
                "slides": slides,
                "total_slides": len(slides),
                "requested_slides": num_slides,
                "used_fallback": not use_document_path,
                "approach": "document" if use_document_path else "ai",
                "topic": topic,
                "context_length": len(context),
                "model_used": self.models.get(model_role, "unknown"),
                "model_role": model_role,
                "tone": tone,
                "bullet_count": bullet_count,
                "generation_method": direct_result.get("method", "direct_manual_parsing"),
            }
        else:
            direct_error = direct_result.get('error', 'Unknown generation error')
            print(f"⚠️ Direct generation failed: {direct_error}, trying legacy parsing")

        # Legacy fallback (in case direct method fails)
        llm = self._get_model(model_role)
        model_name = self.models.get(model_role, "unknown")
        try:
            response = llm.invoke(prompt)
        except Exception as e:
            return {
                "success": False,
                "error": f"Generation failed: {e}",
                "approach": "document" if use_document_path else "ai",
                "model_used": model_name
            }

        parse_result = self.parse_slides_simple(response.content, model_name=model_name)
        if not parse_result["success"]:
            print(f"🔄 All bulk parsing failed, falling back to Layer 3: per-slide generation")
            # Layer 3: Per-slide fallback generation (guaranteed but slow)
            return self._generate_slides_individually(
                topic=topic,
                file_paths=file_paths,
                num_slides=num_slides,
                model_role=model_role,
                tone=tone
            )

        slides = self.validate_simple(parse_result["slides"], tone=tone, bullet_count=bullet_count)
        
        # Check if AI fill is actually needed
        needs_fill = False
        if len(slides) < num_slides:
            needs_fill = True
        else:
            # Check if any slide has TBD or insufficient bullets
            for slide in slides[:num_slides]:
                slide_type = slide.get("type", "bullet-points")

                # Skip validation for table slides (they don't have bullets)
                if slide_type == "table":
                    continue

                bullets = slide.get("bullets", [])
                # Only trigger AI fill for TBD bullets, NOT for slight bullet count differences
                if any(b.strip().upper() == "TBD" for b in bullets):
                    needs_fill = True
                    break
                # Only refill if bullets are severely lacking (less than 50% of target)
                if len(bullets) < max(2, bullet_count // 2):
                    needs_fill = True
                    break
        
        if needs_fill:
            print(f"🔧 AI fill needed (legacy path): {len(slides)} slides, target: {num_slides}")
            slides = self._ai_fill_missing_slides(
                slides=slides,
                topic=topic,
                num_slides=num_slides,
                file_paths=file_paths,
                model_role=model_role,
                max_attempts_per_slide=1,
                tone=tone,
                bullet_count=bullet_count,
            )
        else:
            print(f"✅ Skipping AI fill (legacy path): {len(slides)} valid slides already generated")

        return {
            "success": True,
            "slides": slides,
            "total_slides": len(slides),
            "requested_slides": num_slides,
            "used_fallback": not use_document_path,
            "approach": "document" if use_document_path else "ai",
            "topic": topic,
            "context_length": len(context),
            "model_used": self.models.get(model_role, "unknown"),
            "model_role": model_role,
            "tone": tone,
            "bullet_count": bullet_count,
            "generation_method": "manual_parsing_fallback",
            "structured_output_status": "failed" if use_structured_output else "not_attempted",
            "user_prompt_applied": user_prompt is not None,
            "custom_structure": custom_structure is not None,
            "original_topic": original_topic,
        }

    # ================================================================================
    # PHASE 4: GROUNDED SLIDE GENERATION (4-Phase Pipeline)
    # Safe incremental implementation - keeps all existing code as fallback
    # ================================================================================

    def generate_slide(
        self,
        slide_plan,  # SlidePlan object
        slide_context: str,
        topic: str,
        tone: str,
        model_role: str
    ) -> Optional[Dict]:
        """
        Phase 4: DISPATCHER - Routes to type-specific generators

        Centralizes Phase-4 logic, easier to extend for future types (chart, code, diagram).
        Confidence gating: Low-confidence comparison/timeline slides get downgraded to bullets.
        Returns None on any failure (triggers automatic fallback).
        """
        # Confidence gating: Downgrade low-confidence comparison/timeline slides
        effective_type = slide_plan.preferred_type
        confidence_threshold = 0.6

        if slide_plan.role in ["comparison", "timeline"] and slide_plan.confidence < confidence_threshold:
            print(f"[PHASE 4] ⚠️ Low confidence ({slide_plan.confidence:.2f}) for {slide_plan.role} slide → downgrading to bullet-points")
            effective_type = "bullet-points"
            # Optionally modify role to explanation for better retrieval context
            # (Note: slide_plan is immutable Pydantic, so we can't change it directly)

        if effective_type == "table":
            return self._generate_table_slide(
                slide_plan, slide_context, topic, tone, model_role
            )
        else:
            return self._generate_bullet_slide(
                slide_plan, slide_context, topic, tone, model_role
            )

    # =========================================================================
    # Phase I3: JSON Security Helper (Sanitization Only)
    # =========================================================================

    @staticmethod
    def _sanitize_strings(obj):
        """
        Recursively sanitize strings in JSON object to prevent XSS/injection.

        PHASE I3 FIX: Remove potential security vulnerabilities from LLM output.
        Applied after existing json.loads() calls to add security layer.

        Args:
            obj: JSON object (dict, list, str, or primitive)

        Returns:
            Sanitized object
        """
        if isinstance(obj, str):
            # Remove potential XSS patterns
            obj = obj.replace("<script>", "").replace("</script>", "")
            obj = obj.replace("<iframe>", "").replace("</iframe>", "")
            obj = re.sub(r'javascript:', '', obj, flags=re.I)
            obj = re.sub(r'on\w+\s*=', '', obj, flags=re.I)  # Remove event handlers like onclick=
            return obj
        elif isinstance(obj, dict):
            return {k: PPTGenerator._sanitize_strings(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [PPTGenerator._sanitize_strings(item) for item in obj]
        else:
            return obj

    # =========================================================================
    # Phase I4: Table Worthiness Check
    # =========================================================================

    @staticmethod
    def _is_table_worthy(table_data: Dict) -> bool:
        """
        Check if table data justifies a table slide.

        PHASE I4 FIX: Prevent 1-2 row tables that should be bullets.
        Validates that table has sufficient data to warrant table format.

        Args:
            table_data: Table dict with 'headers' and 'rows'

        Returns:
            True if table is worthy, False if should be converted to bullets
        """
        if not isinstance(table_data, dict):
            print(f"[TABLE_CHECK] ✗ Invalid table data type")
            return False

        if "headers" not in table_data or "rows" not in table_data:
            print(f"[TABLE_CHECK] ✗ Missing headers or rows")
            return False

        headers = table_data["headers"]
        rows = table_data["rows"]

        # Rule 1: At least 2 columns
        if not headers or len(headers) < 2:
            print(f"[TABLE_CHECK] ✗ Less than 2 columns ({len(headers) if headers else 0})")
            return False

        # Rule 2: At least 2 data rows (header + 2 data = 3 total minimum)
        if not rows or len(rows) < 2:
            print(f"[TABLE_CHECK] ✗ Less than 2 data rows ({len(rows) if rows else 0})")
            return False

        # Rule 3: Not all cells empty (need at least 4 non-empty cells)
        non_empty = 0
        for row in rows:
            if isinstance(row, list):
                non_empty += sum(1 for cell in row if cell and str(cell).strip())

        if non_empty < 4:
            print(f"[TABLE_CHECK] ✗ Too many empty cells ({non_empty}/4 minimum)")
            return False

        return True

    def _generate_bullet_slide(
        self,
        slide_plan,  # SlidePlan object
        slide_context: str,
        topic: str,
        tone: str,
        model_role: str
    ) -> Optional[Dict]:
        """
        Phase 4A: Grounded Bullet-Points Slide Generation

        ONLY shows bullet-points schema. NEVER mentions tables.
        Returns None on any failure (triggers automatic fallback).
        """
        print(f"\n[PHASE 4: FILL-BULLET] Slide {slide_plan.slide} - {slide_plan.title}")

        # STEP 1: Hard-fail guard
        if not slide_context or len(slide_context) < 200:
            print(f"[PHASE 4] ⚠️ Insufficient context ({len(slide_context)} chars)")
            return None  # Fallback

        # STEP 2: Build confidence-based prompt (temperature=0) - ONLY BULLET SCHEMA
        tone_spec = self._resolve_tone(tone)

        # Phase D: Confidence-based AI-fill control
        # Weak sections (confidence < 0.9): Allow controlled AI elaboration
        # Strong sections (confidence >= 0.9): Strict grounding only
        ai_fill_allowed = slide_plan.confidence < 0.9

        if ai_fill_allowed:
            ai_fill_instruction = """
AI-ASSISTED MODE (Weak Document Section):
- You MAY use general knowledge to ELABORATE on concepts mentioned in the document
- You MAY explain implications, clarify terms, or provide additional context
- You MUST NOT introduce new facts, dates, laws, section numbers, or entities not in the document
- You MUST NOT contradict the document
- Always prefer document wording over general knowledge
- Mark elaborated points clearly if needed"""
            print(f"[PHASE 4] AI-assisted mode enabled (confidence={slide_plan.confidence:.2f})")
        else:
            ai_fill_instruction = """
STRICT GROUNDING MODE (Strong Document Section):
- Extract ONLY from document excerpts below
- Do NOT use general knowledge or external information
- Paraphrasing and summarizing the document is encouraged
- Each bullet must be traceable to document content"""
            print(f"[PHASE 4] Strict grounding mode (confidence={slide_plan.confidence:.2f})")

        prompt = f"""You are generating content for EXACTLY ONE presentation slide.

Slide metadata:
- Slide number: {slide_plan.slide}
- Title: {slide_plan.title}
- Intent: {slide_plan.intent}
- Confidence: {slide_plan.confidence}

{ai_fill_instruction}

Document excerpts:
{slide_context}

Output rules:
- Tone: {tone_spec.name}
- Bullet length: {tone_spec.bullet_min_len}-{tone_spec.bullet_max_len} chars
- Generate 3-5 concise bullet points
- Each bullet can paraphrase or summarize document content
- Focus on extracting the most relevant information for this slide's intent
- Only use "Not specified in document" if the information is truly absent

Return ONLY valid JSON (bullet-points format):
{{
  "slide": {slide_plan.slide},
  "type": "bullet-points",
  "title": "{slide_plan.title}",
  "bullets": ["point1", "point2", "point3"]
}}

JSON:"""

        # STEP 3: LLM invocation (single-slide, temp=0)
        try:
            llm = self._get_model(model_role)
            response = llm.invoke(prompt)
            content = response.content.strip()

            # STEP 4: Strict JSON parsing
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            slide_json = json.loads(content)

            # PHASE I3: Sanitize strings (security)
            slide_json = self._sanitize_strings(slide_json)

            # STEP 5: Schema validation
            if slide_json.get("slide") != slide_plan.slide:
                print(f"[PHASE 4] ✗ Slide number mismatch")
                return None
            if slide_json.get("type") != "bullet-points":
                print(f"[PHASE 4] ✗ Invalid type (expected bullet-points)")
                return None
            if "bullets" not in slide_json or not isinstance(slide_json["bullets"], list):
                print(f"[PHASE 4] ✗ Missing bullets array")
                return None

            # STEP 6: Anti-hallucination guard (ONLY for bullet slides)
            # Using SequenceMatcher for better paraphrase detection
            cleaned = []
            for bullet in slide_json["bullets"]:
                # Use SequenceMatcher to find best match in context
                best_ratio = 0.0
                context_lower = slide_context.lower()
                bullet_lower = bullet.lower()

                # Check overall sequence similarity
                matcher = SequenceMatcher(None, bullet_lower, context_lower)
                overall_ratio = matcher.ratio()

                # Also check if any sentence in context is similar
                for sentence in context_lower.split('.'):
                    if len(sentence.strip()) < 20:
                        continue
                    matcher = SequenceMatcher(None, bullet_lower, sentence.strip())
                    ratio = matcher.ratio()
                    best_ratio = max(best_ratio, ratio)

                # Use best of overall or sentence-level similarity
                similarity = max(overall_ratio, best_ratio)

                # Lower threshold (0.15) to allow more paraphrasing
                if similarity >= 0.15 or len(bullet) < 50:  # Short bullets get a pass
                    cleaned.append(bullet)
                else:
                    cleaned.append("Not specified in document")
                    print(f"[PHASE 4] ⚠️ Hallucination detected (similarity={similarity:.2f})")
            slide_json["bullets"] = cleaned

            # STEP 7: Add confidence score (UX win for UI)
            valid = sum(b != "Not specified in document" for b in cleaned)
            slide_json["confidence"] = round(valid / max(len(cleaned), 1), 2)

            print(f"[PHASE 4] ✓ Bullet slide generated ({len(cleaned)} bullets, confidence={slide_json['confidence']})")
            return slide_json

        except Exception as e:
            print(f"[PHASE 4] ✗ Generation failed: {e}")
            return None

    def _generate_table_slide(
        self,
        slide_plan,  # SlidePlan object
        slide_context: str,
        topic: str,
        tone: str,
        model_role: str
    ) -> Optional[Dict]:
        """
        Phase 4B: Grounded Table Slide Generation

        ONLY shows table schema. NEVER mentions bullets.
        NO hallucination detection (keyword overlap doesn't work for tables).
        Forces empty-table fallback if data insufficient.
        Returns None on any failure (triggers automatic fallback).
        """
        print(f"\n[PHASE 4: FILL-TABLE] Slide {slide_plan.slide} - {slide_plan.title}")

        # STEP 1: Hard-fail guard
        if not slide_context or len(slide_context) < 200:
            print(f"[PHASE 4] ⚠️ Insufficient context ({len(slide_context)} chars)")
            return None  # Fallback

        # STEP 2: Build strict prompt (temperature=0) - ONLY TABLE SCHEMA
        tone_spec = self._resolve_tone(tone)

        # Phase D: Tables ALWAYS use strict grounding (no AI-fill ever)
        print(f"[PHASE 4] Table mode: STRICT grounding enforced (confidence={slide_plan.confidence:.2f})")

        prompt = f"""You are generating content for EXACTLY ONE presentation slide.

Slide metadata:
- Slide number: {slide_plan.slide}
- Title: {slide_plan.title}
- Intent: {slide_plan.intent}
- Confidence: {slide_plan.confidence}

CRITICAL RULES FOR TABLES (STRICT GROUNDING MODE):
1. Extract structured data ONLY from the document excerpts below
2. DO NOT use general knowledge or external information
3. DO NOT invent rows, dates, entities, or comparisons not in the document
4. Each table cell must be traceable to document content
5. You may paraphrase the document content to fit table format
6. Only return an empty table if there is absolutely no relevant data in the excerpts

Document excerpts:
{slide_context}

Output rules:
- Extract ALL timeline events, dates, comparisons, or structured data you can find IN THE DOCUMENT
- Headers: Use column names that match the data (e.g., "Date", "Event", "Description")
- Rows: Create one row for each event, date, or comparison point found IN THE DOCUMENT
- Be thorough but ONLY use information from the provided excerpts
- For timelines: Look for any dates, years, or time-related information in the excerpts
- Do NOT add rows based on what "should" be there - only what IS there

Return ONLY valid JSON (table format):
{{
  "slide": {slide_plan.slide},
  "type": "table",
  "title": "{slide_plan.title}",
  "table": {{
    "headers": ["Column1", "Column2", "Column3"],
    "rows": [
      ["Entity A", "Value A1", "Value A2"],
      ["Entity B", "Value B1", "Value B2"]
    ]
  }}
}}

Example of EMPTY table (use if insufficient data in excerpts):
{{
  "slide": {slide_plan.slide},
  "type": "table",
  "title": "{slide_plan.title}",
  "table": {{
    "headers": ["Category", "Details"],
    "rows": []
  }}
}}

JSON:"""

        # STEP 3: LLM invocation (single-slide, temp=0)
        try:
            llm = self._get_model(model_role)
            response = llm.invoke(prompt)
            content = response.content.strip()

            # STEP 4: Strict JSON parsing
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0].strip()
            elif "```" in content:
                content = content.split("```")[1].split("```")[0].strip()

            slide_json = json.loads(content)

            # PHASE I3: Sanitize strings (security)
            slide_json = self._sanitize_strings(slide_json)

            # STEP 5: Schema validation
            if slide_json.get("slide") != slide_plan.slide:
                print(f"[PHASE 4] ✗ Slide number mismatch")
                return None
            if slide_json.get("type") != "table":
                print(f"[PHASE 4] ✗ Invalid type (expected table)")
                return None
            if "table" not in slide_json:
                print(f"[PHASE 4] ✗ Missing table field")
                return None

            table = slide_json["table"]
            if not isinstance(table, dict) or "headers" not in table or "rows" not in table:
                print(f"[PHASE 4] ✗ Invalid table structure")
                return None

            # STEP 6: Structure validation (NO keyword overlap for tables!)
            headers = table["headers"]
            rows = table["rows"]

            if not isinstance(headers, list) or len(headers) == 0:
                print(f"[PHASE 4] ✗ Invalid headers")
                return None

            if not isinstance(rows, list):
                print(f"[PHASE 4] ✗ Invalid rows")
                return None

            # Check row consistency (all rows must have same length as headers)
            for i, row in enumerate(rows):
                if not isinstance(row, list) or len(row) != len(headers):
                    print(f"[PHASE 4] ✗ Row {i} length mismatch (expected {len(headers)} columns)")
                    return None

            # PHASE I4: Table worthiness check (prevent 1-2 row tables)
            if not self._is_table_worthy(table):
                print(f"[PHASE 4] ⚠️ Table not worthy (too few rows/cols), returning None for fallback")
                return None  # Will trigger fallback to bullet generation

            # STEP 7: Table sanity heuristics (trust-building feature)
            if slide_plan.role == "comparison" and len(rows) == 0:
                print(f"[PHASE 4] ⚠️ Comparison requested but document lacks explicit comparison data")
                # Add UI hint to slide metadata
                slide_json["ui_hint"] = "Document does not provide explicit comparison data"

            # Add confidence score based on table fullness
            if len(rows) == 0:
                slide_json["confidence"] = 0.0
            else:
                # Higher confidence for more rows (capped at 1.0)
                slide_json["confidence"] = min(1.0, round(len(rows) / 3, 2))

            # Log results (NO hallucination detection for tables)
            if len(rows) == 0:
                print(f"[PHASE 4] ⚠️ Empty table (insufficient data, confidence=0.0)")
            else:
                print(f"[PHASE 4] ✓ Table generated ({len(headers)} cols, {len(rows)} rows, confidence={slide_json['confidence']})")

            return slide_json

        except Exception as e:
            print(f"[PHASE 4] ✗ Generation failed: {e}")
            return None

    def _generate_4phase(
        self,
        topic: str,
        file_paths: List[str],
        num_slides: int,
        model_role: str,
        tone: str,
        user_prompt: Optional[str] = None,
    ) -> Optional[Dict[str, Any]]:
        """
        4-PHASE PIPELINE ORCHESTRATOR

        Returns None on failure → triggers automatic fallback to legacy
        """
        print(f"\n{'='*80}")
        print(f"[4-PHASE PIPELINE] Starting enhanced generation")
        print(f"{'='*80}")

        # PHASE 1: UNDERSTAND (already automatic)
        from .vectorstore_cache import GLOBAL_VS_CACHE
        doc_insights = GLOBAL_VS_CACHE.document_insights or {}

        print(f"\n[PHASE 1: UNDERSTAND]")
        if doc_insights and any(doc_insights.values()):
            print(f"[PHASE 1] ✓ Insights: {len(doc_insights.get('themes', []))} themes")
        else:
            print(f"[PHASE 1] ⚠️ No insights (continuing anyway)")

        # PHASE 2: PLAN
        from .slide_planner import plan_presentation_slides

        print(f"\n[PHASE 2: PLAN] Generating {num_slides} slide blueprints")
        slide_plan = plan_presentation_slides(
            topic=topic,
            num_slides=num_slides,
            user_prompt=user_prompt,
            doc_insights=doc_insights,
            doc_index=GLOBAL_VS_CACHE.document_index,  # PHASE C: PRIMARY input for document-driven planning
            use_fallback_on_failure=True,
            model_name="gpt-oss:20b"
        )

        if not slide_plan or not slide_plan.slides:
            print(f"[PHASE 2] ✗ Planning failed → fallback")
            return None

        print(f"[PHASE 2] ✓ {len(slide_plan.slides)} blueprints created")

        # PHASES 3+4: Per-slide RETRIEVE + FILL loop
        print(f"\n[PHASES 3+4: RETRIEVE + FILL]")
        slides = []

        for i, blueprint in enumerate(slide_plan.slides, 1):
            # PHASE 3: Retrieve
            context = self.retrieval_engine.retrieve_for_slide(
                slide_plan=blueprint,
                file_paths=file_paths,
                main_topic=topic
            )

            if not context:
                print(f"[SLIDE {i}] ✗ No context → fallback")
                return None  # Hard fail → triggers legacy

            # PHASE 4: Fill (dispatcher routes to bullet/table generators)
            slide = self.generate_slide(
                slide_plan=blueprint,
                slide_context=context,
                topic=topic,
                tone=tone,
                model_role=model_role
            )

            if not slide:
                print(f"[SLIDE {i}] ✗ Generation failed → fallback")
                return None  # Hard fail → triggers legacy

            slides.append(slide)
            print(f"[SLIDE {i}] ✓ Complete")

        # Success!
        print(f"\n[4-PHASE] ✓ All {len(slides)} slides generated successfully")

        return {
            "success": True,
            "slides": slides,
            "total_slides": len(slides),
            "requested_slides": num_slides,
            "approach": "4phase_grounded",
            "topic": topic,
            "model_used": self.models.get(model_role, "unknown"),
            "model_role": model_role,
            "tone": tone,
            "generation_method": "4phase_pipeline"
        }

    def _generate_with_custom_structure(
        self,
        topic: str,
        structure: List[Dict[str, str]],
        file_paths: Optional[List[str]],
        num_slides: int,
        model_role: str,
        tone: str,
        user_prompt: str,
        bullet_count: int,
        keywords: Optional[Dict[str, float]] = None
    ) -> Dict[str, Any]:
        """
        Generate slides following custom structure from user prompt.
        IMPORTANT: Uses SAME cached vectorstore, only queries change.

        Args:
            topic: Presentation topic
            structure: Custom slide structure
            file_paths: Document files (uses cache if same)
            num_slides: Number of slides
            model_role: Model to use
            tone: Content tone
            user_prompt: User instructions
            bullet_count: Bullets per slide

        Returns:
            Generation result dictionary
        """
        slides = []
        total_context_length = 0

        print(f"🎯 Generating {num_slides} slides with custom structure")

        for i, slide_spec in enumerate(structure[:num_slides], 1):
            slide_title = slide_spec.get("title", f"Slide {i}")
            slide_focus = slide_spec.get("focus", "general information")
            preferred_type = slide_spec.get("preferred_type", "bullet-points")  # Extract preferred_type

            print(f"  Slide {i}: {slide_title} (type: {preferred_type})")

            # Get targeted context for this specific slide
            # USES CACHED VECTORSTORE if files haven't changed
            context = ""
            if file_paths:
                try:
                    # Create targeted query with slide info and keywords
                    search_parts = [slide_title, slide_focus]

                    # Add top keywords to search
                    if keywords:
                        top_keywords = list(keywords.keys())[:2]
                        search_parts.extend(top_keywords)

                    search_query = " ".join(search_parts)

                    # This uses CACHED vectorstore, just different query
                    context = self.retrieval_engine.enhanced_extract_document_context(
                        file_paths,  # Same files = same cache
                        main_topic=topic,
                        slide_topic=search_query,
                        desired_slides=1,
                        bullet_count=bullet_count,
                        user_prompt=None  # No user prompt for adaptive fill
                    )
                    total_context_length += len(context) if context else 0
                except Exception as e:
                    print(f"    ⚠️ Could not get context: {e}")

            # Generate slide with specific focus
            slide = self._generate_focused_slide(
                slide_number=i,
                slide_title=slide_title,
                slide_focus=slide_focus,
                topic=topic,
                context=context,
                tone=tone,
                bullet_count=bullet_count,
                model_role=model_role,
                user_instructions=user_prompt,
                preferred_type=preferred_type  # Pass preferred_type to respect structure planner's decision
            )

            if slide:
                slides.append(slide)
            else:
                # Fallback slide if generation fails
                slides.append({
                    "slide": i,
                    "type": "bullet-points",
                    "title": slide_title,
                    "bullets": [f"Point about {slide_focus}"] * bullet_count
                })

        return {
            "success": True,
            "slides": slides,
            "total_slides": len(slides),
            "requested_slides": num_slides,
            "approach": "custom-structured",
            "topic": topic,
            "context_length": total_context_length,
            "model_used": self.models.get(model_role, "unknown"),
            "model_role": model_role,
            "tone": tone,
            "bullet_count": bullet_count,
            "custom_structure": True,
            "user_prompt_applied": True
        }

    def _generate_focused_slide(
        self,
        slide_number: int,
        slide_title: str,
        slide_focus: str,
        topic: str,
        context: str,
        tone: str,
        bullet_count: int,
        model_role: str,
        user_instructions: str,
        preferred_type: str = "bullet-points"  # Structure planner's decision
    ) -> Optional[Dict]:
        """
        Generate a single slide with specific focus from user instructions.

        Args:
            preferred_type: Type recommended by structure planner ("bullet-points" or "table")
                           This respects the intelligent analysis done during structure generation
                           # "mixed" type removed - not supported by frontend

        Returns formatted slide dict or None on failure.
        """
        tone_spec = self._resolve_tone(tone)

        # Build type-specific guidance based on structure planner's decision
        if preferred_type == "table":
            type_guidance = f"""
SLIDE TYPE: TABLE (recommended by structure planner)
- This slide was planned as a comparison/table slide
- Use "type": "table" format
- First column should be features/attributes, other columns are entities being compared
- Example: {{"headers": ["Feature", "Entity1", "Entity2"], "rows": [["feature1", "value1", "value2"], ...]}}
"""
            default_type = "table"
        # MIXED TYPE DISABLED - Frontend doesn't support mixed type properly
        # elif preferred_type == "mixed":
        #     type_guidance = f"""
        # SLIDE TYPE: MIXED (recommended by structure planner)
        # - This slide should combine bullet points with a small comparison table
        # - Use "type": "mixed" format if model supports it, otherwise use "bullet-points" with comparative content
        # """
        #     default_type = "bullet-points"  # Fallback if mixed not supported
        else:  # bullet-points
            type_guidance = f"""
SLIDE TYPE: BULLET-POINTS (recommended by structure planner)
- This slide was planned as a narrative/explanatory slide
- Use "type": "bullet-points" format
- Generate exactly {bullet_count} concise bullet points
"""
            default_type = "bullet-points"

        focused_prompt = f"""Create exactly 1 slide for a presentation.

Presentation Topic: {topic}
Slide {slide_number} Title: {slide_title}
Slide Focus: {slide_focus}
User Requirements: {user_instructions}

{f"Relevant Document Content: {context[:1500]}" if context else '''IMPORTANT: No document provided.

Generate ONLY general, educational, conceptual content.'''}

Tone: {tone_spec.name}
Bullet length: {tone_spec.bullet_min_len}-{tone_spec.bullet_max_len} characters
{type_guidance}

Create a slide that:
1. Uses the title: "{slide_title}" (KEEP SLIDE TITLE 4 WORDS OR LESS)
2. Focuses on: {slide_focus}
3. Addresses user requirements: {user_instructions}
4. Follows the recommended type: {preferred_type}
5. {"Uses ONLY factual information from the document content above" if context else "CRITICAL: Use ONLY general concepts. NEVER use specific numbers, percentages, dates, dollar amounts, or equipment quantities"}

OUTPUT SCHEMA - Return ONLY a JSON array with 1 slide object:

For bullet-points slides:
[{{"slide": {slide_number}, "type": "bullet-points", "title": "{slide_title}", "bullets": ["point1", "point2", "point3", "point4"]}}]

For table slides:
[{{"slide": {slide_number}, "type": "table", "title": "{slide_title}", "table": {{"headers": ["Feature", "Entity1", "Entity2"], "rows": [["Row1Col1", "Row1Col2", "Row1Col3"], ["Row2Col1", "Row2Col2", "Row2Col3"]]}}}}]

TABLE RULES (if creating table):
- Max 4 columns, Max 6 rows
- All rows MUST have same number of cells as headers
- Keep cells concise (max 50 chars each)
- First column = attribute/feature, other columns = entities being compared
- If can't fit in limits, use bullet-points instead

Return only the JSON array, no other text."""

        llm = self._get_model(model_role)
        model_name = self.models.get(model_role, "unknown")

        print(f"    [FOCUSED_GEN] Invoking LLM for slide {slide_number}")
        print(f"    [FOCUSED_GEN] Model: {model_name}")

        try:
            response = llm.invoke(focused_prompt)

            print(f"    [FOCUSED_GEN] LLM response received ({len(response.content)} chars)")
            print(f"    [FOCUSED_GEN] ===== FULL LLM RESPONSE START =====")
            print(response.content)
            print(f"    [FOCUSED_GEN] ===== FULL LLM RESPONSE END =====")

            parse_result = self.parse_slides_simple(response.content, model_name=model_name)

            if parse_result.get("success") and parse_result.get("slides"):
                slide = parse_result["slides"][0]
                slide["slide"] = slide_number
                slide["title"] = slide_title  # Ensure correct title

                # Validate bullet count
                if "bullets" in slide:
                    bullets = slide["bullets"]
                    while len(bullets) < bullet_count:
                        bullets.append(f"Additional point about {slide_focus}")
                    if len(bullets) > bullet_count:
                        bullets = bullets[:bullet_count]
                    slide["bullets"] = bullets

                return slide

        except Exception as e:
            print(f"     Failed to generate slide {slide_number}: {e}")

        return None

    def extract_keywords_from_sources(
        self,
        topic: str,
        user_prompt: Optional[str],
        file_paths: Optional[List[str]]
    ) -> Dict[str, float]:
        """
        Extract and weight keywords from multiple sources using LLM.
        Uses AI to extract keywords rather than hardcoded lists.

        Args:
            topic: Presentation topic
            user_prompt: User's custom instructions
            file_paths: Document paths (uses cache if exists)

        Returns:
            Dictionary of keywords with weights (0-1 scale)
        """
        keywords = {}

        print(f" Extracting keywords from sources...")

        # ===== SOURCE 1: Topic Keywords (weight: 0.3) =====
        if topic and topic.strip():
            # Simple extraction from topic
            topic_words = []
            for word in topic.replace('-', ' ').replace('_', ' ').split():
                word = word.lower().strip()
                if len(word) > 3 and word.isalpha():
                    topic_words.append(word)
                    keywords[word] = 0.3

            if topic_words:
                print(f"   Topic keywords: {topic_words[:5]}")

        # ===== SOURCE 2: User Prompt Keywords (weight: 0.5) =====
        if user_prompt:
            try:
                # Use LLM to extract keywords intelligently
                llm = self._get_model("primary")

                extraction_prompt = f"""Extract 5-8 important keywords from this instruction:

"{user_prompt}"

Return ONLY comma-separated keywords, nothing else.
Focus on: main topics, technical terms, specific requirements.

Keywords:"""

                response = llm.invoke(extraction_prompt)
                extracted_terms = response.content.strip().lower()

                # Parse the response
                terms = [term.strip() for term in extracted_terms.split(',')]

                prompt_keywords = []
                for term in terms[:8]:
                    if len(term) > 2 and len(term) < 20:  # Basic validation
                        # Clean the term
                        clean_term = ''.join(c for c in term if c.isalnum() or c.isspace()).strip()
                        if clean_term:
                            keywords[clean_term] = keywords.get(clean_term, 0) + 0.5
                            prompt_keywords.append(clean_term)

                if prompt_keywords:
                    print(f"  💬 Prompt keywords: {prompt_keywords[:8]}")

            except Exception as e:
                print(f"  ⚠️ LLM extraction failed, using fallback: {e}")
                # Fallback: Simple extraction
                import re

                # Look for quoted phrases
                quoted = re.findall(r'"([^"]+)"', user_prompt)
                for phrase in quoted:
                    words = phrase.lower().split()
                    for word in words[:3]:
                        if len(word) > 3:
                            keywords[word] = keywords.get(word, 0) + 0.5

                # Look for words after "focus on", "emphasize"
                focus_patterns = [
                    r'(?:focus on|emphasize|highlight|concentrate on|specifically)\s+([^,\.]+)',
                ]

                for pattern in focus_patterns:
                    matches = re.findall(pattern, user_prompt.lower())
                    for match in matches:
                        focus_words = match.split()[:3]
                        for word in focus_words:
                            if len(word) > 3 and word.isalpha():
                                keywords[word] = keywords.get(word, 0) + 0.5

        # ===== SOURCE 3: Document Keywords (weight: 0.2) =====
        if file_paths:
            try:
                # Get sample from cached documents
                sample = self.retrieval_engine.extract_document_context(
                    file_paths,  # Uses cache if same files
                    topic if topic else "content",
                    desired_slides=1
                )

                if sample and len(sample) > 50:
                    # Use simple frequency analysis
                    sample_lower = sample[:500].lower()
                    words = sample_lower.split()

                    # Count frequencies
                    word_freq = {}
                    for word in words:
                        clean_word = ''.join(c for c in word if c.isalnum())
                        if len(clean_word) > 4:
                            word_freq[clean_word] = word_freq.get(clean_word, 0) + 1

                    # Get top frequency words
                    sorted_words = sorted(word_freq.items(), key=lambda x: x[1], reverse=True)

                    # Skip very common words
                    skip_words = {'would', 'could', 'should', 'there', 'these', 'those',
                                 'about', 'which', 'where', 'while', 'being', 'having'}

                    doc_keywords = []
                    for word, freq in sorted_words:
                        if word not in skip_words and freq > 1:  # Appears more than once
                            keywords[word] = keywords.get(word, 0) + 0.2
                            doc_keywords.append(word)
                            if len(doc_keywords) >= 5:
                                break

                    if doc_keywords:
                        print(f"  📄 Document keywords: {doc_keywords}")

            except Exception as e:
                print(f"  ⚠️ Could not extract document keywords: {e}")

        # Sort by weight and return top 10
        sorted_keywords = sorted(
            keywords.items(),
            key=lambda x: x[1],
            reverse=True
        )[:10]

        result = dict(sorted_keywords)

        if result:
            print(f"  ✅ Final keywords ({len(result)}): {list(result.keys())}")
        else:
            print(f"  ⚠️ No keywords extracted")

        return result

    def regenerate_single_slide(
        self,
        slide_number: int,
        slide_title: str,
        topic: str,
        file_paths: Optional[List[str]] = None,
        model_role: str = "regeneration",
        current_slide_content: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
        tone: str = "concise",
        bullet_count: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Regenerate a specific slide with specified model and user customization support"""
        print(f"\n[REGENERATION] SLIDE REGENERATION STARTED")
        print(f"   Slide {slide_number}: {slide_title}")
        print(f"   Topic: {topic}")
        print(f"   Files provided: {len(file_paths) if file_paths else 0}")
        print(f"   User prompt: '{user_prompt}'" if user_prompt else "   No user prompt")
        print(f"   Tone: {tone}")

        # ===== SAFETY CHECK =====
        print(f"\n🛡️ [SAFETY CHECK] Validating slide title and user prompt...")
        # Check both the slide title and user prompt for safety
        content_to_check = f"{topic} - {slide_title}"
        safety_result = self._check_topic_safety(content_to_check, user_prompt)

        if not safety_result["is_safe"]:
            print(f"❌ [SAFETY CHECK FAILED] Slide content deemed unsafe")
            return {
                "success": False,
                "error": safety_result["message"],
                "error_type": "SAFETY_VIOLATION",
                "slide": None,
                "approach": "blocked"
            }
        print(f"✅ [SAFETY CHECK PASSED] Slide content is safe to proceed")

        # Determine bullet count
        if bullet_count is None:
            if current_slide_content and 'bullets' in current_slide_content:
                bullet_count = len(current_slide_content['bullets'])
            else:
                bullet_count = DEFAULT_BULLET_COUNT

        # Validate bullet count
        bullet_count = max(MIN_BULLET_COUNT, min(MAX_BULLET_COUNT, bullet_count))
        print(f"   Bullet count: {bullet_count}")

        # Show current slide content details
        if current_slide_content:
            print(f"   [CURRENT SLIDE] CONTENT:")
            print(f"      Title: '{current_slide_content.get('title', 'N/A')}'")
            bullets = current_slide_content.get('bullets', [])
            print(f"      Bullets ({len(bullets)}):")
            for i, bullet in enumerate(bullets, 1):
                print(f"        {i}. {bullet[:100]}{'...' if len(bullet) > 100 else ''}")
        else:
            print(f"   No current slide content provided")

        # Per-slide context (scaled) - Always try to get context (uses cache if no file_paths)
        print(f"\n[CONTEXT] EXTRACTION:")
        print(f"   Main topic (historical context): {topic}")
        print(f"   Slide focus (specific subject): {slide_title}")
        print(f"   User prompt: {user_prompt if user_prompt else 'None'}")
        try:
            context = self.retrieval_engine.enhanced_extract_document_context(
                file_paths, topic, slide_title, desired_slides=1, bullet_count=bullet_count, user_prompt=user_prompt
            )
            if context:
                print(f"   Retrieved context ({len(context)} chars): {context[:200]}{'...' if len(context) > 200 else ''}")
            else:
                print(f"   No relevant context found in documents")
        except ValueError as e:
            # No cache available and no files provided
            print(f"   No document context available: {e}")
            context = ""

        # Tone-aware prompt
        print(f"\n[PROMPT] CREATION:")
        prompt = self.create_single_slide_regeneration_prompt(
            topic, context, slide_title, current_slide_content, user_prompt, tone=tone, bullet_count=bullet_count
        )
        print(f"   Prompt length: {len(prompt)} characters")
        print(f"   Prompt preview (first 300 chars):\n   {prompt[:300].replace(chr(10), chr(10) + '   ')}...")

        print(f"\n[LLM] GENERATION:")
        llm = self._get_model(model_role)
        print(f"   Using model: {self.models.get(model_role, 'unknown')}")
        try:
            print(f"   [DEBUG] FULL PROMPT BEING SENT:")
            print(f"   {prompt}")
            print(f"   [DEBUG] Prompt length: {len(prompt)} chars")
            print(f"   Invoking LLM...")
            response = llm.invoke(prompt)
            print(f"   LLM response received ({len(response.content)} chars)")
            print(f"   Response preview: {response.content[:200].replace(chr(10), ' ')}...")
            print(f"   [DEBUG] FULL RESPONSE:")
            print(f"   {response.content}")
            print(f"   [DEBUG] Last 100 chars: {response.content[-100:]}")
        except Exception as e:
            print(f"   LLM invocation failed: {e}")
            return {
                "success": False,
                "error": f"Single slide generation failed: {e}",
                "model_used": self.models.get(model_role, "unknown")
            }

        print(f"\n[PARSING] VALIDATION:")
        model_name = self.models.get(model_role, "unknown")
        parse_result = self.parse_slides_simple(response.content, model_name=model_name)
        if not parse_result["success"]:
            print(f"   Parsing failed: {parse_result['error']}")
            return {
                "success": False,
                "error": parse_result["error"],
                "model_used": self.models.get(model_role, "unknown")
            }

        slides = parse_result["slides"]
        if not slides:
            print(f"   No slides found in parsed result")
            return {
                "success": False,
                "error": "No slide generated",
                "model_used": self.models.get(model_role, "unknown")
            }

        print(f"   Parsing successful, found {len(slides)} slide(s)")

        # DEBUG: Log parsed slide BEFORE validation
        print(f"   [DEBUG] BEFORE VALIDATION:")
        print(f"      Raw slide type: {slides[0].get('type', 'N/A')}")
        print(f"      Has table key: {'table' in slides[0]}")
        if 'table' in slides[0]:
            print(f"      Table data: {slides[0]['table']}")

        regenerated_slide = self.validate_simple(slides, tone=tone, bullet_count=bullet_count)[0]
        regenerated_slide["slide"] = slide_number

        # DEBUG: Log slide AFTER validation
        print(f"   [DEBUG] AFTER VALIDATION:")
        print(f"      Type: {regenerated_slide.get('type', 'N/A')}")
        print(f"      Has table key: {'table' in regenerated_slide}")

        # CRITICAL DEBUG SUMMARY
        print(f"\n✅ [DEBUG - REGENERATION RESULT SUMMARY]:")
        print(f"   Generated type: '{regenerated_slide.get('type', 'N/A')}'")
        if regenerated_slide.get('type') == 'table':
            print(f"   ✓ SUCCESS: Table format preserved")
            if 'table' in regenerated_slide:
                headers = regenerated_slide['table'].get('headers', [])
                print(f"   ✓ Table headers: {headers}")
                rows_count = len(regenerated_slide['table'].get('rows', []))
                print(f"   ✓ Table rows: {rows_count} rows")
        elif regenerated_slide.get('type') == 'bullet-points':
            print(f"   ℹ️  Generated as bullet-points")
            bullets_count = len(regenerated_slide.get('bullets', []))
            print(f"   ℹ️  Bullets: {bullets_count} bullets")
        else:
            print(f"   ⚠️  Unexpected type: {regenerated_slide.get('type', 'N/A')}")
        if 'table' in regenerated_slide:
            print(f"      Table data: {regenerated_slide['table']}")

        print(f"   [FINAL] REGENERATED SLIDE:")
        print(f"      Title: '{regenerated_slide.get('title', 'N/A')}'")
        print(f"      Type: '{regenerated_slide.get('type', 'N/A')}'")

        # Log table data if present
        if regenerated_slide.get('type') == 'table' and regenerated_slide.get('table'):
            table = regenerated_slide['table']
            headers = table.get('headers', [])
            rows = table.get('rows', [])
            print(f"      Table ({len(headers)} columns, {len(rows)} rows):")
            print(f"         Headers: {headers}")
            print(f"         Rows:")
            for i, row in enumerate(rows, 1):
                print(f"            Row {i}: {row}")

        # Log bullets
        final_bullets = regenerated_slide.get('bullets', [])
        print(f"      Bullets ({len(final_bullets)}):")
        for i, bullet in enumerate(final_bullets, 1):
            print(f"        {i}. {bullet}")

        print(f"\n[COMPLETE] REGENERATION SUMMARY:")
        print(f"   Approach: {'Document-based' if context else 'AI-based'}")
        print(f"   Context used: {len(context)} chars")
        print(f"   User prompt applied: {'Yes' if user_prompt else 'No'}")
        print(f"   Had previous content: {'Yes' if current_slide_content else 'No'}")

        # DEBUG: Show what's being returned
        print(f"\n[DEBUG] RESPONSE BEING SENT:")
        print(f"   Slide type in response: {regenerated_slide.get('type')}")
        print(f"   Has table in response: {'table' in regenerated_slide}")
        if 'table' in regenerated_slide:
            print(f"   Table in response: {regenerated_slide['table']}")

        return {
            "success": True,
            "slide": regenerated_slide,
            "approach": "document" if context else "ai",
            "context_length": len(context),
            "model_used": self.models.get(model_role, "unknown"),
            "model_role": model_role,
            "tone": tone,
            "bullet_count": bullet_count,
            "user_prompt_applied": user_prompt is not None,
            "had_previous_content": current_slide_content is not None
        }