# translation_service.py
import os
import logging
from pathlib import Path
from core_translator import MultiModelTranslator
from language_config import LanguageConfig


class TranslationService:
    def __init__(
        self, aya_model="aya-expanse:8b", urdu_model="aya-expanse:8b"
    ):
        """Initialize translation service for 12 languages (4 core + 8 Indian extended)

        Core Languages: English, Hindi, Chinese, Urdu
        Extended Indian Languages: Tamil, Malayalam, Marathi, Bengali, Telugu, Gujarati, Kannada, Punjabi
        """
        self.logger = logging.getLogger(__name__)
        self.translator = MultiModelTranslator(
            aya_model=aya_model, urdu_model=urdu_model
        )

        self.logger.info("🚀 Translation Service initialized")
        self.logger.info(
            f"📋 Core languages: English (en), Hindi (hi), Chinese (zh), Urdu (ur)"
        )
        self.logger.info(
            f"📋 Extended languages: Tamil (ta), Malayalam (ml), Marathi (mr), Bengali (bn), Telugu (te), Gujarati (gu), Kannada (kn), Punjabi (pa)"
        )

    def translate_text(
        self, text: str, src_lang: str = None, tgt_lang: str = "en"
    ) -> dict:
        """Translate text between supported languages (handles long text automatically)

        Args:
            text: Text to translate
            src_lang: Source language code (auto-detected if None)
            tgt_lang: Target language code (default: 'en')
        """
        try:
            # If src_lang provided, validate the pair
            if src_lang:
                LanguageConfig.validate_pair(src_lang, tgt_lang)

            if not text or not text.strip():
                return {
                    "status": "success",
                    "translated_text": "",
                    "source_language": src_lang,
                    "target_language": tgt_lang,
                    "message": "Empty text provided",
                }

            if src_lang:
                self.logger.info(
                    f"🔄 Translating: {src_lang} → {tgt_lang} ({len(text)} chars)"
                )
            else:
                self.logger.info(
                    f"🔄 Auto-detecting language → {tgt_lang} ({len(text)} chars)"
                )

            result = self.translator.translate_text(
                text, src_lang=src_lang, tgt_lang=tgt_lang
            )

            if result["status"] == "success":
                if "detection_info" in result:
                    self.logger.info(
                        f"🔍 Detected language: {result['detection_info']['detected_language']} (confidence: {result['detection_info']['detection_confidence']:.2f})"
                    )
                self.logger.info(
                    f"✅ Translation completed: {result.get('method', 'unknown')} method"
                )
            else:
                self.logger.error(
                    f"❌ Translation failed: {result.get('error', 'Unknown error')}"
                )

            return result

        except ValueError as e:
            return {
                "status": "error",
                "error": str(e),
                "source_language": src_lang,
                "target_language": tgt_lang,
            }
        except Exception as e:
            self.logger.error(f"Unexpected error: {str(e)}")
            return {
                "status": "error",
                "error": f"Translation service error: {str(e)}",
                "source_language": src_lang,
                "target_language": tgt_lang,
            }

    def translate_file(
        self,
        input_path: str,
        output_path: str,
        src_lang: str = None,
        tgt_lang: str = "en",
    ) -> dict:
        """Translate file content

        Args:
            input_path: Path to input file
            output_path: Path to output file
            src_lang: Source language code (auto-detected if None)
            tgt_lang: Target language code (default: 'en')
        """
        try:
            if not os.path.exists(input_path):
                return {
                    "status": "error",
                    "error": f"Input file not found: {input_path}",
                }

            # If src_lang provided, validate the pair
            if src_lang:
                LanguageConfig.validate_pair(src_lang, tgt_lang)

            output_dir = Path(output_path).parent
            output_dir.mkdir(parents=True, exist_ok=True)

            file_ext = Path(input_path).suffix.lower()
            if src_lang:
                self.logger.info(
                    f"📁 Processing {file_ext} file: {input_path} ({src_lang} → {tgt_lang})"
                )
            else:
                self.logger.info(
                    f"📁 Processing {file_ext} file with auto-detection: {input_path} → {tgt_lang}"
                )

            result = self.translator.process_file(
                input_path, output_path, src_lang, tgt_lang
            )

            if result["status"] == "success":
                self.logger.info(f"✅ File translation completed: {output_path}")
            else:
                self.logger.error(
                    f"❌ File translation failed: {result.get('error', 'Unknown error')}"
                )

            return result

        except ValueError as e:
            return {"status": "error", "error": str(e), "input_file": input_path}
        except Exception as e:
            self.logger.error(f"File translation error: {str(e)}")
            return {
                "status": "error",
                "error": f"File processing error: {str(e)}",
                "input_file": input_path,
            }

    def get_supported_languages(self) -> dict:
        """Get supported languages"""
        return {
            "languages": LanguageConfig.get_all_languages(),
            "core_languages": {
                "codes": ["en", "hi", "zh", "ur"],
                "names": ["English", "Hindi", "Chinese", "Urdu"]
            },
            "extended_languages": {
                "codes": ["ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"],
                "names": ["Tamil", "Malayalam", "Marathi", "Bengali", "Telugu", "Gujarati", "Kannada", "Punjabi"]
            },
            "all_language_codes": ["en", "hi", "zh", "ur", "ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"],
            "pairs": LanguageConfig.TRANSLATION_PAIRS,
            "total_languages": 12,
            "total_pairs": len(LanguageConfig.TRANSLATION_PAIRS),
        }

    def get_system_info(self) -> dict:
        """Get system information"""
        return {
            "aya_model": self.translator.aya_model,
            "urdu_model": self.translator.urdu_model,
            "supported_languages": [
                "English", "Hindi", "Chinese", "Urdu",  # Core
                "Tamil", "Malayalam", "Marathi", "Bengali",  # Extended Indian
                "Telugu", "Gujarati", "Kannada", "Punjabi"
            ],
            "language_codes": ["en", "hi", "zh", "ur", "ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"],
            "core_languages": ["English", "Hindi", "Chinese", "Urdu"],
            "extended_languages": ["Tamil", "Malayalam", "Marathi", "Bengali", "Telugu", "Gujarati", "Kannada", "Punjabi"],
            "translation_pairs": LanguageConfig.TRANSLATION_PAIRS,
            "file_formats": [
                ".txt", ".pdf", ".docx", ".csv", ".json",
                ".jpg", ".jpeg", ".png", ".bmp", ".tiff"
            ],
            "total_languages": 12,
            "total_supported_pairs": len(LanguageConfig.TRANSLATION_PAIRS),
        }