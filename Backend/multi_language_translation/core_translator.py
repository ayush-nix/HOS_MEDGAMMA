# core_translator.py
import logging
import json
import csv
import os
import re
import time
from pathlib import Path
from datetime import datetime


try:
    from langchain_ollama import ChatOllama
except ImportError:
    from langchain_community.chat_models import ChatOllama

# Document processing imports
import fitz  # PyMuPDF
from docx import Document
import pytesseract
from PIL import Image, ImageEnhance, ImageFilter
import io

from language_config import LanguageConfig
from language_detector import LanguageDetector

# Local default; override via env
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
# If your app runs in Docker and Ollama on host, you can switch to:
#OLLAMA_BASE_URL = "http://152.160.6.33:9000"
# OLLAMA_BASE_URL="http://host.docker.internal:11434"

class MultiModelTranslator:
    def __init__(
        self, aya_model="aya-expanse:8b", urdu_model="aya-expanse:8b"
    ):
        """
        Initialize multi-model translator for 4 languages

        Args:
            aya_model: Aya Expanse model for en/hi/zh
            urdu_model: Llama model for Urdu translations
        """
        self.logger = logging.getLogger(__name__)
        self.aya_model = aya_model
        self.urdu_model = urdu_model

        # Initialize language detector
        try:
            self.detector = LanguageDetector()
            self.logger.info("Language detector initialized")
        except Exception as e:
            self.logger.warning(f"Language detector initialization failed: {e}")
            self.detector = None

        # Initialize both models
        self._initialize_models()

    def _initialize_models(self):
        """Initialize both Aya and Urdu models"""
        try:
            # Aya Expanse for en/hi/zh
            self.aya_llm = ChatOllama(
                model=self.aya_model,
                temperature=0.1,
                num_predict=1024,
                stop=["<|end_of_text|>"],
                timeout=60,
                base_url=OLLAMA_BASE_URL,
            )

            # Llama model for Urdu
            self.urdu_llm = ChatOllama(
                model=self.urdu_model,
                temperature=0.1,
                num_predict=1024,
                timeout=60,
                base_url=OLLAMA_BASE_URL,
            )

            self._test_connections()
            self.logger.info(f"Connecting to Ollama at: {OLLAMA_BASE_URL}")
            self.logger.info(f"✅ Both models initialized successfully")
            self.logger.info(f"   - Aya Expanse: {self.aya_model}")
            self.logger.info(f"   - Urdu Model: {self.urdu_model}")

        except Exception as e:
            self.logger.error(f"❌ Failed to initialize models: {str(e)}")
            raise ConnectionError(f"Cannot connect to Ollama: {str(e)}")

    def _test_connections(self):
        """Test both model connections"""
        try:
            # Test Aya
            self.aya_llm.invoke("Hello")
            # Test Urdu model
            self.urdu_llm.invoke("Hello")
            self.logger.info("✅ Both model connections successful")
        except Exception as e:
            raise ConnectionError(f"Model connection test failed: {str(e)}")

    def _get_model_for_pair(self, src_lang, tgt_lang):
        """Choose appropriate model based on language pair"""
        urdu_languages = {"ur"}
        aya_languages = {"en", "hi", "zh"}
        indian_extended_langs = {"ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"}

        # If either language is Urdu, use Urdu model
        if src_lang in urdu_languages or tgt_lang in urdu_languages:
            return self.urdu_llm, "urdu_model"

        # For en/hi/zh pairs, use Aya
        if src_lang in aya_languages and tgt_lang in aya_languages:
            return self.aya_llm, "aya_model"

        # For Indian extended languages, use Aya model (it supports multilingual translation)
        if src_lang in indian_extended_langs or tgt_lang in indian_extended_langs:
            return self.aya_llm, "aya_model"

        # For unknown languages, use Aya model (it's better at multilingual)
        if src_lang == "unknown" or tgt_lang == "unknown":
            return self.aya_llm, "aya_model"

        # Default to Aya
        return self.aya_llm, "aya_model"

    def _save_translation_result(self, result, output_path, input_path, additional_info=None):
        """
        Save translation result to file and return standardized response.
        Eliminates code duplication across all file processing methods.
        """
        try:
            if result["status"] == "success":
                # Save the translated text to output file
                with open(output_path, "w", encoding="utf-8") as f:
                    f.write(result["translated_text"])

                self.logger.info(f"Translation saved to: {output_path}")

                # Build standardized response
                response = {
                    "status": "success",
                    "input_file": input_path,
                    "output_file": output_path,
                    "method": result.get("method", "unknown"),
                    "model_used": result.get("model_used", "unknown"),
                    "processing_time": result.get("processing_time", 0),
                }

                # Add any additional metadata
                if additional_info:
                    response.update(additional_info)

                # Include detection info if available
                if "detection_info" in result:
                    response["detection_info"] = result["detection_info"]

                return response
            else:
                # If translation failed, return the error result as-is
                return result

        except Exception as e:
            self.logger.error(f"Failed to save translation result: {str(e)}")
            return {
                "status": "error",
                "error": f"Save failed: {str(e)}",
                "input_file": input_path
            }

    def _detect_or_default(self, text, default="en"):
        """Detect language from text or return default"""
        if self.detector:
            detection = self.detector.detect_language(text)
            detected_lang = detection.get("language", default)

            # Accept both core supported languages AND Indian extended languages
            if detection.get("supported"):
                detection_info = {
                    "detected_language": detected_lang,
                    "detection_confidence": detection.get("confidence", 0.0),
                    "detection_method": detection.get("method", "unknown"),
                }
                # If it's an Indian language (ta, ml, mr, etc.), keep the detected code
                # The model will translate it even though it's not in the core 4 languages
                return detected_lang, detection_info

        return default, None

    def _get_language_name(self, lang_code):
        """Get language name from code"""
        # Extended language names for Indian languages
        extended_names = {
            "ta": "Tamil",
            "ml": "Malayalam",
            "mr": "Marathi",
            "bn": "Bengali",
            "te": "Telugu",
            "gu": "Gujarati",
            "kn": "Kannada",
            "pa": "Punjabi",
        }

        try:
            return LanguageConfig.get_language_info(lang_code)["name"]
        except:
            # Check extended Indian languages
            if lang_code in extended_names:
                return extended_names[lang_code]
            # For unknown languages, return generic name
            if lang_code == "unknown":
                return "detected language"
            return lang_code.upper()

    def _create_translation_prompt(self, text, src_lang, tgt_lang, model_type):
        """Create translation prompt optimized for the specific model"""
        src_name = self._get_language_name(src_lang)
        tgt_name = self._get_language_name(tgt_lang)

        if model_type == "urdu_model":
            # Optimized prompts for Urdu model
            if src_lang == "ur":
                prompt = f"""You are a professional translator specializing in Urdu to {tgt_name} translation.

Translate the following Urdu text to natural, fluent {tgt_name}. Maintain the original meaning and cultural context.

Urdu text:
{text}

Instructions:
- Preserve the original meaning and intent
- Use natural {tgt_name} expressions
- Handle cultural references appropriately
- Maintain proper grammar and flow
- Provide only the translation

{tgt_name} translation:"""

            elif tgt_lang == "ur":
                prompt = f"""You are a professional translator specializing in {src_name} to Urdu translation.

Translate the following {src_name} text to natural, fluent Urdu. Maintain the original meaning and adapt cultural context appropriately.

{src_name} text:
{text}

Instructions:
- Preserve the original meaning and intent
- Use natural Urdu expressions and vocabulary
- Handle cultural references appropriately
- Maintain proper Urdu grammar and flow
- Provide only the translation

Urdu translation:"""

        else:
            # Aya model prompts for all other languages
            indian_extended_langs = {"ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"}

            # Special handling for Indian extended languages
            if src_lang in indian_extended_langs:
                prompt = f"""You are a professional translator specializing in Indian languages.

Translate the following {src_name} text to natural, fluent {tgt_name}. Maintain the original meaning and cultural context.

{src_name} text:
{text}

Requirements:
- Preserve the original meaning precisely
- Use natural {tgt_name} expressions
- Convert technical and cultural terms appropriately
- Provide clear, flowing {tgt_name} output
- Do not add explanations or notes

{tgt_name} translation:"""

            elif src_lang == "zh":
                prompt = f"""You are a professional translator specializing in Chinese academic and technical texts.

Translate this Chinese text to natural, fluent {tgt_name}. Focus on accuracy and readability.

Chinese text:
{text}

Requirements:
- Maintain the original meaning precisely
- Use natural {tgt_name} expressions
- Convert technical terms to standard {tgt_name} equivalents
- Provide clear, flowing {tgt_name} output
- Do not add explanations or notes

{tgt_name} translation:"""

            elif src_lang == "hi":
                prompt = f"""Translate the following Hindi text to fluent {tgt_name}, maintaining context and cultural nuances.

Instructions:
- Preserve the original meaning and intent
- Convert Hindi technical/academic terms appropriately
- Maintain natural {tgt_name} flow and readability
- Keep proper nouns and names as appropriate

Hindi text:
{text}

{tgt_name} translation:"""

            else:
                # Generic prompt for other languages (including unknown)
                if src_lang == "unknown":
                    prompt = f"""Translate the following text to {tgt_name}.

Instructions:
- Detect the source language automatically
- Provide ONLY the translation in {tgt_name}
- Maintain the original meaning and tone
- Preserve any formatting or structure
- For technical terms, use appropriate equivalents in {tgt_name}
- Keep proper nouns as they are unless they have established translations

Source text (unknown language):
{text}

Translation ({tgt_name}):"""
                else:
                    prompt = f"""Translate the following text from {src_name} to {tgt_name}.

Instructions:
- Provide ONLY the translation
- Maintain the original meaning and tone
- Preserve any formatting or structure
- For technical terms, use appropriate equivalents in the target language
- Keep proper nouns as they are unless they have established translations

Source text ({src_name}):
{text}

Translation ({tgt_name}):"""

        return prompt

    def translate_text(self, text, src_lang=None, tgt_lang="en"):
        """
        Translate text between supported languages using appropriate model

        Args:
            text: Text to translate
            src_lang: Source language (en, hi, zh, ur) - auto-detected if None
            tgt_lang: Target language (en, hi, zh, ur)

        Returns:
            dict: Translation result
        """
        try:
            # Validate inputs
            if not text or not text.strip():
                return {
                    "translated_text": "",
                    "source_language": src_lang,
                    "target_language": tgt_lang,
                    "status": "success",
                    "method": "empty",
                }

            # Language detection if src_lang not provided
            detection_info = None
            indian_extended_langs = {"ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"}

            if src_lang is None:
                src_lang, detection_info = self._detect_or_default(text, default="unknown")
                if detection_info:
                    self.logger.info(
                        f"Detected language: {src_lang} "
                        f"(confidence: {detection_info.get('detection_confidence', 0.0):.2f})"
                    )
                else:
                    self.logger.warning(f"Language detection failed, treating as unknown language for {tgt_lang} translation")
            else:
                self.logger.info(f"Using user-provided language: {src_lang}")

            # Don't skip translation even if source == target
            # Let the model handle it - it's smart enough to detect and translate properly
            # This prevents issues when OCR/detection is wrong (e.g., Kannada gibberish detected as "en")
            if src_lang == tgt_lang and src_lang != "unknown":
                self.logger.info(f"Source and target are both {src_lang}, but sending to model anyway for proper handling")
                # Continue to translation (removed the early return)

            # Validate language pair (skip validation for Indian extended languages and 'unknown')
            # The model can translate Indian languages and unknown languages even if not in official pairs
            if src_lang not in indian_extended_langs and src_lang != "unknown":
                LanguageConfig.validate_pair(src_lang, tgt_lang)

            # Get appropriate model
            model, model_type = self._get_model_for_pair(src_lang, tgt_lang)

            # Handle chunking for long text
            if len(text) > 600:
                chunked_result = self._translate_long_text(
                    text, src_lang, tgt_lang, model_type
                )
                if detection_info:
                    chunked_result["detection_info"] = detection_info
                return chunked_result

            # Single translation
            prompt = self._create_translation_prompt(
                text, src_lang, tgt_lang, model_type
            )

            self.logger.info(f"Translating: {src_lang} → {tgt_lang} using {model_type}")
            start_time = time.time()

            response = model.invoke(prompt)

            # Extract translation from response
            if hasattr(response, "content"):
                translated_text = response.content.strip()
            else:
                translated_text = str(response).strip()

            # Clean up response
            translated_text = self._clean_translation_response(translated_text)

            elapsed_time = time.time() - start_time
            self.logger.info(f"Translation completed in {elapsed_time:.2f}s")

            result = {
                "translated_text": translated_text,
                "source_language": src_lang,
                "target_language": tgt_lang,
                "status": "success",
                "method": "direct",
                "model_used": model_type,
                "processing_time": elapsed_time,
            }

            # Add detection metadata if language was detected
            if detection_info:
                result["detection_info"] = detection_info

            return result

        except Exception as e:
            self.logger.error(f"Translation failed: {str(e)}")
            return {
                "translated_text": "",
                "source_language": src_lang,
                "target_language": tgt_lang,
                "status": "error",
                "error": str(e),
            }

    def _clean_translation_response(self, response_text):
        """Clean up the translation response"""
        lines = response_text.split("\n")

        # Remove empty lines and potential prompt echoing
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if line and not line.startswith(
                (
                    "Translation",
                    "Source text",
                    "Instructions",
                    "Urdu translation",
                    "English translation",
                )
            ):
                cleaned_lines.append(line)

        # Take the best line (usually the last meaningful one)
        if cleaned_lines:
            return "\n".join(cleaned_lines)
        else:
            return response_text.strip()

    def _translate_long_text(
        self,
        text,
        src_lang,
        tgt_lang,
        model_type,
        max_chunk_size=600,
        is_pdf=False,
        detection_info=None,
    ):
        """Handle long text by chunking with model-specific optimization"""
        try:
            # Use PDF-specific chunking if needed
            if is_pdf:
                chunks = self._smart_pdf_chunking(text, src_lang, max_size=600)
                self.logger.info(f"Using PDF-specific chunking: {len(chunks)} chunks")
            else:
                chunks = self._smart_chunk_text(text, src_lang, max_chunk_size)
                self.logger.info(f"Using standard chunking: {len(chunks)} chunks")

            translated_chunks = []
            total_time = 0

            # Get the model for this language pair
            model, _ = self._get_model_for_pair(src_lang, tgt_lang)

            for i, chunk in enumerate(chunks):
                self.logger.info(
                    f"Translating chunk {i+1}/{len(chunks)} using {model_type} (chunk size: {len(chunk)} chars)"
                )

                # Directly translate chunk without going through translate_text to avoid recursion
                try:
                    start_time = time.time()
                    prompt = self._create_translation_prompt(
                        chunk, src_lang, tgt_lang, model_type
                    )
                    self.logger.info(f"Sending chunk {i+1} to Ollama model...")
                    response = model.invoke(prompt)
                    self.logger.info(
                        f"Received response for chunk {i+1} in {time.time() - start_time:.2f}s"
                    )

                    if hasattr(response, "content"):
                        translated_text = response.content.strip()
                    else:
                        translated_text = str(response).strip()

                    translated_text = self._clean_translation_response(translated_text)
                    translated_chunks.append(translated_text)
                    total_time += time.time() - start_time
                except Exception as e:
                    self.logger.error(f"Chunk {i+1} translation failed: {str(e)}")
                    translated_chunks.append("")  # Keep structure

            return {
                "translated_text": " ".join(translated_chunks),
                "source_language": src_lang,
                "target_language": tgt_lang,
                "status": "success",
                "method": "chunked_pdf" if is_pdf else "chunked",
                "model_used": model_type,
                "chunks_processed": len(chunks),
                "processing_time": total_time,
            }

        except Exception as e:
            return {
                "translated_text": "",
                "source_language": src_lang,
                "target_language": tgt_lang,
                "status": "error",
                "error": f"Chunked translation failed: {str(e)}",
            }

    def _smart_pdf_chunking(self, text, lang_code, max_size=600):
        """PDF-specific chunking strategy with smaller chunks"""
        try:
            # Get language patterns
            lang_info = LanguageConfig.get_language_info(lang_code)
            sentence_endings = lang_info["sentence_endings"]
            conjunctions = lang_info["conjunctions"]

            # Split into sentences using language-specific patterns
            pattern = "|".join(re.escape(ending) for ending in sentence_endings)
            sentences = re.split(f"({pattern})", text)

            # Reconstruct sentences with their endings
            full_sentences = []
            for i in range(0, len(sentences) - 1, 2):
                if i + 1 < len(sentences):
                    full_sentences.append(sentences[i] + sentences[i + 1])

            chunks = []
            current_chunk = []
            current_size = 0

            for sentence in full_sentences:
                sentence_size = len(sentence)

                # More aggressive chunking for PDF text
                if sentence_size > max_size:
                    # Split by commas and conjunctions more aggressively
                    if current_chunk:
                        chunks.append(" ".join(current_chunk))
                        current_chunk = []
                        current_size = 0

                    # Split long sentences
                    parts = sentence.split(", ")
                    for part in parts:
                        if len(part) > max_size:
                            # Split by words as last resort
                            words = part.split()
                            temp_chunk = []
                            temp_size = 0

                            for word in words:
                                if temp_size + len(word) + 1 > max_size and temp_chunk:
                                    chunks.append(" ".join(temp_chunk))
                                    temp_chunk = [word]
                                    temp_size = len(word)
                                else:
                                    temp_chunk.append(word)
                                    temp_size += len(word) + 1

                            if temp_chunk:
                                chunks.append(" ".join(temp_chunk))
                        else:
                            chunks.append(part)
                else:
                    # Normal sentence processing with smaller threshold
                    if current_size + sentence_size + 1 > max_size and current_chunk:
                        chunks.append(" ".join(current_chunk))
                        current_chunk = [sentence]
                        current_size = sentence_size
                    else:
                        current_chunk.append(sentence)
                        current_size += sentence_size + 1

            # Add final chunk
            if current_chunk:
                chunks.append(" ".join(current_chunk))

            return [chunk.strip() for chunk in chunks if chunk.strip()]

        except Exception as e:
            self.logger.warning(f"PDF-specific chunking failed: {str(e)}")
            # Fallback to simple chunking with smaller size
            return self._split_text_into_chunks(text, max_size)

    def _smart_chunk_text(self, text, lang_code, max_size=600):
        """Split text into chunks intelligently"""
        lang_info = LanguageConfig.get_language_info(lang_code)
        sentence_endings = lang_info["sentence_endings"]
        conjunctions = lang_info["conjunctions"]

        # Split by sentences first
        pattern = "|".join(re.escape(ending) for ending in sentence_endings)
        sentences = re.split(f"({pattern})", text)

        # Reconstruct sentences with their endings
        full_sentences = []
        for i in range(0, len(sentences) - 1, 2):
            if i + 1 < len(sentences):
                full_sentences.append(sentences[i] + sentences[i + 1])

        # Group sentences into chunks
        chunks = []
        current_chunk = []
        current_size = 0

        for sentence in full_sentences:
            sentence_size = len(sentence)

            if sentence_size > max_size:
                # Split long sentences by conjunctions
                if current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = []
                    current_size = 0

                # Split by conjunctions
                parts = [sentence]
                for conj in conjunctions:
                    new_parts = []
                    for part in parts:
                        if conj in part:
                            split_parts = part.split(conj)
                            for j, split_part in enumerate(split_parts):
                                if j > 0:
                                    split_part = conj + split_part
                                if split_part.strip():
                                    new_parts.append(split_part.strip())
                        else:
                            new_parts.append(part)
                    parts = new_parts

                chunks.extend(parts)
            else:
                if current_size + sentence_size > max_size and current_chunk:
                    chunks.append(" ".join(current_chunk))
                    current_chunk = [sentence]
                    current_size = sentence_size
                else:
                    current_chunk.append(sentence)
                    current_size += sentence_size

        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return [chunk.strip() for chunk in chunks if chunk.strip()]

    def _split_text_into_chunks(self, text, max_size=600):
        """Simple fallback chunking method"""
        words = text.split()
        chunks = []
        current_chunk = []
        current_size = 0

        for word in words:
            word_size = len(word) + 1  # +1 for space

            if current_size + word_size > max_size and current_chunk:
                chunks.append(" ".join(current_chunk))
                current_chunk = [word]
                current_size = word_size
            else:
                current_chunk.append(word)
                current_size += word_size

        if current_chunk:
            chunks.append(" ".join(current_chunk))

        return chunks

    # [Include all the file processing methods from original code - _process_txt_file, _process_pdf_file, etc.]
    # These remain largely the same, just using the new translate_text method

    def process_file(self, input_path, output_path, src_lang=None, tgt_lang="en"):
        """Process files (TXT, PDF, DOCX, CSV, JSON, Images)"""
        try:
            file_ext = Path(input_path).suffix.lower()

            if file_ext == ".txt":
                return self._process_txt_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            elif file_ext == ".pdf":
                return self._process_pdf_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            elif file_ext in [".docx", ".doc"]:
                return self._process_docx_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            elif file_ext == ".csv":
                return self._process_csv_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            elif file_ext == ".json":
                return self._process_json_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            elif file_ext in [".jpg", ".jpeg", ".png", ".bmp", ".tiff"]:
                return self._process_image_file(
                    input_path, output_path, src_lang, tgt_lang
                )
            else:
                raise ValueError(f"Unsupported file format: {file_ext}")

        except Exception as e:
            return {"status": "error", "error": str(e), "input_file": input_path}

    def get_supported_languages(self):
        """Get supported languages"""
        return LanguageConfig.get_all_languages()

    def get_system_info(self):
        """Get system information"""
        return {
            "aya_model": self.aya_model,
            "urdu_model": self.urdu_model,
            "supported_languages": ["English", "Hindi", "Chinese", "Urdu"],
            "language_codes": ["en", "hi", "zh", "ur"],
            "translation_pairs": LanguageConfig.TRANSLATION_PAIRS,
            "file_formats": [
                ".txt", ".pdf", ".docx", ".csv", ".json",
                ".jpg", ".jpeg", ".png", ".bmp", ".tiff"
            ],
            "service_status": "active",
            "total_supported_pairs": len(LanguageConfig.TRANSLATION_PAIRS),
        }

    # [Add all the remaining file processing methods from the original code]
    def _process_txt_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process plain text files"""
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                content = f.read()

            result = self.translate_text(content, src_lang, tgt_lang)
            return self._save_translation_result(result, output_path, input_path)

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _process_pdf_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process PDF files with smart language detection and OCR support"""
        try:
            # Smart detection: handles both text-based and scanned PDFs
            # This runs BEFORE text extraction to solve the chicken-egg problem
            if src_lang is None:
                detected_lang, detection_method = self._smart_detect_pdf_language(input_path)
                src_lang = detected_lang
                self.logger.info(f"Smart detection: {src_lang} (method: {detection_method})")

            # Extract text from PDF using detected language
            extracted_text = self._extract_pdf_text(input_path, src_lang)

            if not extracted_text.strip():
                return {"status": "error", "error": "No text found in PDF"}

            # Get model type for this language pair
            _, model_type = self._get_model_for_pair(src_lang, tgt_lang)

            # Translate extracted text using PDF-specific chunking
            result = self._translate_long_text(
                extracted_text,
                src_lang,
                tgt_lang,
                model_type,
                max_chunk_size=600,
                is_pdf=True,
            )

            return self._save_translation_result(result, output_path, input_path)

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _extract_pdf_text(self, pdf_path, src_lang):
        """
        Extract text from PDF using embedded text + smart OCR fallback.

        For scanned pages, uses OSD to detect script and apply optimal OCR languages.
        """
        try:
            doc = fitz.open(pdf_path)
            all_text = []

            for page_num in range(len(doc)):
                page = doc.load_page(page_num)

                # Try embedded text first
                embedded_text = page.get_text("text").strip()

                if len(embedded_text) > 50:
                    all_text.append(embedded_text)
                    self.logger.info(
                        f"Page {page_num+1}: Using embedded text ({len(embedded_text)} chars)"
                    )
                else:
                    # Page needs OCR - use smart detection
                    pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
                    img_data = pix.tobytes("png")
                    img = Image.open(io.BytesIO(img_data))

                    # Try OSD first for script-based language selection
                    osd_result = self._detect_script_from_image(img)

                    if osd_result and osd_result['confidence'] > 0.5:
                        # Use script-specific Tesseract languages
                        script = osd_result['script']
                        tesseract_langs = LanguageConfig.get_tesseract_langs_for_script(script)

                        # OCR with optimized language set
                        img_preprocessed = img.convert("L")
                        enhancer = ImageEnhance.Contrast(img_preprocessed)
                        img_preprocessed = enhancer.enhance(1.5)

                        ocr_text = pytesseract.image_to_string(
                            img_preprocessed,
                            lang=tesseract_langs,
                            config=r"--oem 3 --psm 6"
                        ).strip()

                        self.logger.info(
                            f"Page {page_num+1}: OSD detected '{script}' → OCR with {tesseract_langs}"
                        )
                    else:
                        # Fallback: use language-based OCR if OSD fails
                        ocr_lang = LanguageConfig.get_ocr_lang(src_lang) if src_lang else "eng"
                        ocr_text = self._extract_text_from_image(img, src_lang)
                        self.logger.info(f"Page {page_num+1}: OCR with {ocr_lang} (OSD unavailable)")

                    if ocr_text:
                        all_text.append(ocr_text)

            doc.close()
            return "\n\n".join(all_text)

        except Exception as e:
            self.logger.error(f"PDF extraction failed: {str(e)}")
            raise

    def _extract_text_from_image(self, image, src_lang):
        """Extract text from PIL Image using OCR"""
        ocr_lang = LanguageConfig.get_ocr_lang(src_lang) if src_lang else "eng"

        # Preprocess for better OCR
        img = image.convert("L")
        enhancer = ImageEnhance.Contrast(img)
        img = enhancer.enhance(1.5)

        # Run OCR
        ocr_text = pytesseract.image_to_string(
            img, lang=ocr_lang, config=r"--oem 3 --psm 6"
        ).strip()

        self.logger.info(f"OCR extracted {len(ocr_text)} chars using {ocr_lang}")
        return ocr_text

    def _detect_script_from_image(self, image):
        """
        Detect script from image using Tesseract OSD (Orientation and Script Detection).

        OSD detects the script WITHOUT needing any language-specific training data.
        This solves the chicken-egg problem: we can know the script before OCR.

        Args:
            image: PIL Image object

        Returns:
            dict with 'script' (e.g., 'Devanagari', 'Tamil') and 'confidence'
            Returns None if detection fails
        """
        try:
            # Preprocess for better OSD detection
            img = image.convert("L")  # Grayscale
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(1.5)

            # Run OSD - detects script without language packs
            # --psm 0 = OSD only mode
            osd_data = pytesseract.image_to_osd(img, config='--psm 0')

            # Parse OSD output
            script = None
            confidence = 0.0

            for line in osd_data.split('\n'):
                if line.startswith('Script:'):
                    script = line.split(':')[1].strip()
                elif line.startswith('Script confidence:'):
                    confidence = float(line.split(':')[1].strip())

            if script:
                self.logger.info(f"OSD detected script: {script} (confidence: {confidence:.2f})")
                return {'script': script, 'confidence': confidence}
            else:
                self.logger.warning("OSD could not detect script")
                return None

        except Exception as e:
            self.logger.warning(f"OSD detection failed: {str(e)}")
            return None

    def _smart_detect_pdf_language(self, pdf_path):
        """
        Smart language detection for PDFs - handles both text-based and scanned PDFs.

        Strategy:
        1. Try extracting embedded text from first page
        2. If text found: Use FastText to detect language
        3. If no text (scanned PDF): Use OSD to detect script, map to language

        Args:
            pdf_path: Path to PDF file

        Returns:
            tuple: (detected_lang_code, detection_method)
            Example: ('hi', 'fasttext') or ('ta', 'osd')
            Falls back to ('en', 'default') if all detection fails
        """
        try:
            doc = fitz.open(pdf_path)

            # Try first page only for detection (faster)
            page = doc.load_page(0)
            embedded_text = page.get_text("text").strip()

            # Strategy 1: Text-based detection (fast path)
            if len(embedded_text) > 50:
                self.logger.info(f"PDF has embedded text ({len(embedded_text)} chars) - using FastText")
                doc.close()

                # Use FastText detection
                detected_lang, _ = self._detect_or_default(embedded_text, default="en")
                return (detected_lang, "fasttext")

            # Strategy 2: OSD-based detection for scanned PDFs (slow path)
            self.logger.info("PDF appears to be scanned - using OSD for script detection")

            # Render first page as image
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0))
            img_data = pix.tobytes("png")
            img = Image.open(io.BytesIO(img_data))
            doc.close()

            # Detect script using OSD
            osd_result = self._detect_script_from_image(img)

            if osd_result and osd_result['confidence'] > 0.5:
                script = osd_result['script']

                # Map script to primary language
                # Use first language from SCRIPT_TESSERACT_MAP
                tesseract_langs = LanguageConfig.get_tesseract_langs_for_script(script)
                primary_lang = tesseract_langs.split('+')[0]  # e.g., 'hin' from 'hin+mar+eng'

                # Map Tesseract code back to our language codes
                lang_map = {
                    'hin': 'hi', 'mar': 'hi', 'ben': 'bn', 'tam': 'ta',
                    'tel': 'te', 'mal': 'ml', 'guj': 'gu', 'kan': 'kn',
                    'pan': 'pa', 'urd': 'ur', 'eng': 'en',
                    'chi_sim': 'zh', 'chi_tra': 'zh'
                }

                detected_lang = lang_map.get(primary_lang, 'en')
                self.logger.info(f"OSD detected script '{script}' → language '{detected_lang}'")
                return (detected_lang, "osd")

            # Fallback: default to English
            self.logger.warning("OSD detection failed or low confidence - defaulting to English")
            return ("en", "default")

        except Exception as e:
            self.logger.error(f"Smart PDF detection failed: {str(e)}")
            return ("en", "default")

    def _process_docx_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process DOCX files"""
        try:
            doc = Document(input_path)

            # Extract all text
            paragraphs = []
            for paragraph in doc.paragraphs:
                if paragraph.text.strip():
                    paragraphs.append(paragraph.text)

            full_text = "\n\n".join(paragraphs)

            if not full_text.strip():
                return {"status": "error", "error": "No text found in DOCX"}

            # Translate
            result = self.translate_text(full_text, src_lang, tgt_lang)

            return self._save_translation_result(
                result,
                output_path,
                input_path,
                additional_info={"paragraphs_processed": len(paragraphs)}
            )

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _process_csv_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process CSV files"""
        try:
            rows = []
            with open(input_path, "r", encoding="utf-8") as f:
                reader = csv.reader(f)
                for row in reader:
                    rows.append(row)

            translated_rows = []
            cells_translated = 0

            for row in rows:
                translated_row = []
                for cell in row:
                    if cell.strip():
                        result = self.translate_text(cell, src_lang, tgt_lang)
                        if result["status"] == "success":
                            translated_row.append(result["translated_text"])
                            cells_translated += 1
                        else:
                            translated_row.append(cell)  # Keep original on error
                    else:
                        translated_row.append(cell)
                translated_rows.append(translated_row)

            # Write translated CSV
            with open(output_path, "w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerows(translated_rows)

            return {
                "status": "success",
                "input_file": input_path,
                "output_file": output_path,
                "rows_processed": len(rows),
                "cells_translated": cells_translated,
            }

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _process_json_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process JSON files"""
        try:
            with open(input_path, "r", encoding="utf-8") as f:
                data = json.load(f)

            def translate_json_recursive(obj):
                if isinstance(obj, str) and obj.strip():
                    result = self.translate_text(obj, src_lang, tgt_lang)
                    return (
                        result["translated_text"]
                        if result["status"] == "success"
                        else obj
                    )
                elif isinstance(obj, list):
                    return [translate_json_recursive(item) for item in obj]
                elif isinstance(obj, dict):
                    return {
                        key: translate_json_recursive(value)
                        for key, value in obj.items()
                    }
                else:
                    return obj

            translated_data = translate_json_recursive(data)

            with open(output_path, "w", encoding="utf-8") as f:
                json.dump(translated_data, f, ensure_ascii=False, indent=2)

            return {
                "status": "success",
                "input_file": input_path,
                "output_file": output_path,
                "document_type": "json",
                "method": "json_recursive"
            }

        except Exception as e:
            return {"status": "error", "error": str(e)}

    def _process_image_file(self, input_path, output_path, src_lang, tgt_lang):
        """Process image files (.jpg, .png, .jpeg, .bmp, .tiff) with smart OCR"""
        try:
            self.logger.info(f"Processing image: {input_path}, src_lang={src_lang}, tgt_lang={tgt_lang}")
            # Load image
            img = Image.open(input_path)
            self.logger.info(f"Loaded image: {input_path} (size: {img.size})")

            # Step 1: Use OSD to detect script (if src_lang not provided)
            tesseract_langs = None
            detection_method = None

            if src_lang is None:
                self.logger.info("Attempting OSD script detection...")
                osd_result = self._detect_script_from_image(img)

                if osd_result:
                    self.logger.info(f"OSD returned: script={osd_result.get('script')}, confidence={osd_result.get('confidence')}")

                    # OSD threshold at 0.5 - reject low confidence detections that might be wrong
                    # (e.g., OSD misdetecting Kannada as Arabic with 0.37 confidence)
                    if osd_result['confidence'] > 0.5:
                        # Use script-specific Tesseract languages
                        script = osd_result['script']
                        tesseract_langs = LanguageConfig.get_tesseract_langs_for_script(script)
                        detection_method = "osd"
                        self.logger.info(f"OSD SUCCESS: '{script}' (conf: {osd_result['confidence']:.2f}) → using {tesseract_langs}")
                    else:
                        self.logger.warning(f"OSD confidence too low: {osd_result['confidence']:.2f} (threshold: 0.5) - using multi-language OCR")
                else:
                    self.logger.warning("OSD returned None - falling back to multi-language OCR")

            # Step 2: Extract text with optimal OCR languages
            if tesseract_langs:
                # Use OSD-detected languages for OCR
                self.logger.info(f"Using OSD-detected languages for OCR: {tesseract_langs}")
                img_preprocessed = img.convert("L")
                enhancer = ImageEnhance.Contrast(img_preprocessed)
                img_preprocessed = enhancer.enhance(1.5)

                extracted_text = pytesseract.image_to_string(
                    img_preprocessed,
                    lang=tesseract_langs,
                    config=r"--oem 3 --psm 6"
                ).strip()
            else:
                # Fallback: use multi-language OCR for robustness
                # This handles images where OSD fails or has low confidence
                multi_lang_ocr = "eng+hin+kan+tam+tel+mal+ben+mar+guj+pan+urd+chi_sim"
                self.logger.info(f"Using multi-language OCR fallback: {multi_lang_ocr}")
                img_preprocessed = img.convert("L")
                enhancer = ImageEnhance.Contrast(img_preprocessed)
                img_preprocessed = enhancer.enhance(1.5)

                extracted_text = pytesseract.image_to_string(
                    img_preprocessed,
                    lang=multi_lang_ocr,
                    config=r"--oem 3 --psm 6"
                ).strip()
                detection_method = "fallback_multilang"

            if not extracted_text.strip():
                return {"status": "error", "error": "No text found in image"}

            self.logger.info(f"Extracted {len(extracted_text)} characters from image")

            # Step 3: Determine source language
            if src_lang is None:
                # If OSD was successful, map script to language directly (more reliable than FastText)
                if detection_method == "osd" and tesseract_langs:
                    # Map Tesseract language pack to our language code
                    # Extract primary language from pack (e.g., 'kan' from 'kan+eng')
                    primary_tesseract_lang = tesseract_langs.split('+')[0]

                    # Map Tesseract codes to our language codes
                    tesseract_to_lang = {
                        'hin': 'hi', 'mar': 'mr', 'ben': 'bn', 'tam': 'ta',
                        'tel': 'te', 'mal': 'ml', 'guj': 'gu', 'kan': 'kn',
                        'pan': 'pa', 'urd': 'ur', 'eng': 'en',
                        'chi_sim': 'zh', 'chi_tra': 'zh'
                    }

                    src_lang = tesseract_to_lang.get(primary_tesseract_lang, 'en')
                    self.logger.info(f"OSD-based language mapping: {primary_tesseract_lang} → {src_lang}")
                else:
                    # Fallback to FastText detection
                    src_lang, _ = self._detect_or_default(extracted_text, default="en")
                    self.logger.info(f"FastText detected language: {src_lang}")

            # Step 4: Translate
            result = self.translate_text(extracted_text, src_lang, tgt_lang)

            # Step 5: Save result
            additional_info = {
                "extracted_chars": len(extracted_text),
                "detection_method": detection_method or "language_based"
            }

            return self._save_translation_result(
                result,
                output_path,
                input_path,
                additional_info=additional_info
            )

        except Exception as e:
            self.logger.error(f"Image processing failed: {str(e)}")
            return {"status": "error", "error": str(e)}

    def get_supported_languages(self):
        """Get supported languages"""
        return LanguageConfig.get_all_languages()

    def get_system_info(self):
        """Get system information"""
        return {
            "model": self.model_name,
            "supported_languages": ["English", "Hindi", "Chinese"],
            "language_codes": ["en", "hi", "zh"],
            "translation_pairs": LanguageConfig.TRANSLATION_PAIRS,
            "file_formats": [
                ".txt", ".pdf", ".docx", ".csv", ".json",
                ".jpg", ".jpeg", ".png", ".bmp", ".tiff"
            ],
            "service_status": "active",
            "total_supported_pairs": len(LanguageConfig.TRANSLATION_PAIRS),
        }
