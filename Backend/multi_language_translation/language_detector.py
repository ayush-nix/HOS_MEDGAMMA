# language_detector.py - Simple Language Detector
import fasttext
import os
import logging
from pathlib import Path


class LanguageDetector:
    """Simple language detector using FastText"""

    def __init__(self, model_path: str = None):
        self.logger = logging.getLogger(__name__)

        # If no path provided, default to project/models/lid.176.bin
        if model_path:
            self.model_path = Path(model_path).resolve()
        else:
            self.model_path = Path(__file__).resolve().parent / "models" / "lid.176.bin"

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Language ID model not found at {self.model_path}. "
                f"Please place 'lid.176.bin' in the models/ folder."
            )

        self.model = None
        self.cache = {}

        # Extended language mapping for Indian languages
        self.lang_map = {
            "__label__en": "en",
            "__label__hi": "hi",
            "__label__zh": "zh",
            "__label__ur": "ur",
            "__label__ta": "ta",  # Tamil
            "__label__ml": "ml",  # Malayalam
            "__label__mr": "mr",  # Marathi
            "__label__bn": "bn",  # Bengali
            "__label__te": "te",  # Telugu
            "__label__gu": "gu",  # Gujarati
            "__label__kn": "kn",  # Kannada
            "__label__pa": "pa",  # Punjabi
        }

        # Primary supported languages for translation
        self.supported = {"en", "hi", "zh", "ur"}

        # Extended Indian languages that can be detected and translated
        # (OCR + Model can handle them even if not in core 4 languages)
        self.indian_languages = {"ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"}
        self._load_model()

    def _load_model(self):
        """Load FastText model"""
        try:
            if os.path.exists(self.model_path):
                self.model = fasttext.load_model(str(self.model_path))
                self.logger.info(f"✅ FastText model loaded from {self.model_path}")
            else:
                self.logger.warning("⚠️ Model not found, using fallback")
        except Exception as e:
            self.logger.error(f"❌ Model loading failed: {e}")

    def detect_language(self, text: str):
        """Detect language of text"""
        if not text or not text.strip():
            return {"language": None, "confidence": 0.0, "method": "empty"}

        text = text.strip()

        # Check cache
        if text in self.cache:
            return self.cache[text]

        # Use first 1000 chars for detection (faster, avoids newline issues)
        sample_text = text[:1000] if len(text) > 1000 else text

        # Try FastText detection
        if self.model:
            result = self._fasttext_detect(sample_text)
        else:
            result = self._fallback_detect(sample_text)

        # Cache result
        self.cache[text] = result
        return result

    def _fasttext_detect(self, text: str):
        """FastText detection"""
        try:
            # FastText requires single line - replace newlines with spaces
            text_single_line = text.replace('\n', ' ').replace('\r', ' ').strip()

            prediction = self.model.predict(text_single_line, k=1)
            detected = prediction[0][0]
            confidence = float(prediction[1][0])

            # Map to known language codes, or extract from label
            lang = self.lang_map.get(detected)

            # If not in map, extract language code from __label__xx format
            if lang is None and detected.startswith("__label__"):
                lang = detected.replace("__label__", "")

            # Check if it's in supported languages or Indian languages
            supported = lang in self.supported if lang else False
            is_indian_lang = lang in self.indian_languages if lang else False

            # If it's an Indian language, keep the detected code but mark as translatable
            if is_indian_lang:
                return {
                    "language": lang,  # Keep original code (ta, ml, mr, etc.)
                    "confidence": confidence,
                    "supported": True,  # Mark as supported for translation
                    "method": "fasttext",
                    "language_type": "indian_extended",
                }

            # If detected but not in our list at all, mark as "unknown"
            if lang and not supported and not is_indian_lang:
                return {
                    "language": "unknown",
                    "confidence": confidence,
                    "supported": False,
                    "method": "fasttext",
                    "raw_detected": lang,
                }

            return {
                "language": lang,
                "confidence": confidence,
                "supported": supported,
                "method": "fasttext",
            }
        except Exception as e:
            self.logger.warning(f"⚠️ FastText detection failed: {e}, using fallback")
            return self._fallback_detect(text)

    def _fallback_detect(self, text: str):
        """Enhanced script-based detection with Indian language support"""
        scripts = {
            "hi": 0,      # Hindi/Devanagari (also includes Marathi)
            "ur": 0,      # Urdu/Arabic
            "zh": 0,      # Chinese
            "en": 0,      # English/Latin
            "ta": 0,      # Tamil
            "ml": 0,      # Malayalam
            "bn": 0,      # Bengali
            "te": 0,      # Telugu
            "gu": 0,      # Gujarati
            "kn": 0,      # Kannada
            "pa": 0,      # Punjabi (Gurmukhi)
            "other": 0    # Other scripts
        }

        for char in text:
            if "\u0900" <= char <= "\u097f":  # Devanagari (Hindi/Marathi)
                scripts["hi"] += 1
            elif "\u0600" <= char <= "\u06ff":  # Arabic/Urdu
                scripts["ur"] += 1
            elif "\u4e00" <= char <= "\u9fff":  # Chinese (CJK Unified Ideographs)
                scripts["zh"] += 1
            elif "\u0b80" <= char <= "\u0bff":  # Tamil
                scripts["ta"] += 1
            elif "\u0d00" <= char <= "\u0d7f":  # Malayalam
                scripts["ml"] += 1
            elif "\u0980" <= char <= "\u09ff":  # Bengali
                scripts["bn"] += 1
            elif "\u0c00" <= char <= "\u0c7f":  # Telugu
                scripts["te"] += 1
            elif "\u0a80" <= char <= "\u0aff":  # Gujarati
                scripts["gu"] += 1
            elif "\u0c80" <= char <= "\u0cff":  # Kannada
                scripts["kn"] += 1
            elif "\u0a00" <= char <= "\u0a7f":  # Gurmukhi (Punjabi)
                scripts["pa"] += 1
            elif char.isalpha() and ord(char) < 128:  # English/Latin (ASCII only)
                scripts["en"] += 1
            elif char.isalpha():  # Other Unicode scripts
                scripts["other"] += 1

        if max(scripts.values()) == 0:
            lang = "en"
            confidence = 0.5
            supported = True
        else:
            detected_script = max(scripts, key=scripts.get)
            total = sum(scripts.values())
            confidence = scripts[detected_script] / total if total > 0 else 0.5

            # If 'other' script detected, mark as 'unknown' language
            if detected_script == "other":
                lang = "unknown"
                supported = False
            else:
                lang = detected_script
                # Mark Indian languages as supported
                supported = lang in self.supported or lang in self.indian_languages

        return {
            "language": lang,
            "confidence": confidence,
            "supported": supported,
            "method": "fallback",
        }

    def is_available(self) -> bool:
        """Check if model is loaded"""
        return self.model is not None

    def test(self):
        """Simple test"""
        tests = ["Hello world", "आप कैसे हैं", "你好世界", "آپ کیسے ہیں"]

        print("🧪 Testing detection:")
        for text in tests:
            result = self.detect_language(text)
            print(f"'{text}' -> {result['language']} ({result['confidence']:.2f})")

# Quick test
if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    detector = LanguageDetector()
    detector.test()