# language_config.py
"""
Updated language configuration for 4-language translation system
Hindi, English, Chinese, Urdu
"""


class LanguageConfig:
    # 4 core supported languages + 8 Indian extended languages
    SUPPORTED_LANGUAGES = {
        "en": {
            "name": "English",
            "native": "English",
            "script": "Latn",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["and", "but", "however", "therefore", "moreover"],
        },
        "hi": {
            "name": "Hindi",
            "native": "हिन्दी",
            "script": "Deva",
            "rtl": False,
            "sentence_endings": ["।", "!", "?"],
            "conjunctions": ["और", "तथा", "लेकिन", "परंतु", "इसलिए"],
        },
        "zh": {
            "name": "Chinese",
            "native": "中文",
            "script": "Hans",
            "rtl": False,
            "sentence_endings": ["。", "！", "？"],
            "conjunctions": ["和", "但是", "然而", "因此", "而且"],
        },
        "ur": {
            "name": "Urdu",
            "native": "اردو",
            "script": "Arab",
            "rtl": True,  # Urdu is right-to-left
            "sentence_endings": ["۔", "!", "؟"],
            "conjunctions": ["اور", "لیکن", "مگر", "تاہم", "اس لیے", "جبکہ"],
        },
        # Extended Indian languages (for OCR and translation support)
        "ta": {
            "name": "Tamil",
            "native": "தமிழ்",
            "script": "Taml",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["மற்றும்", "ஆனால்", "எனவே"],
        },
        "ml": {
            "name": "Malayalam",
            "native": "മലയാളം",
            "script": "Mlym",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["ഒപ്പം", "പക്ഷേ", "അതിനാൽ"],
        },
        "mr": {
            "name": "Marathi",
            "native": "मराठी",
            "script": "Deva",
            "rtl": False,
            "sentence_endings": ["।", "!", "?"],
            "conjunctions": ["आणि", "पण", "म्हणून"],
        },
        "bn": {
            "name": "Bengali",
            "native": "বাংলা",
            "script": "Beng",
            "rtl": False,
            "sentence_endings": ["।", "!", "?"],
            "conjunctions": ["এবং", "কিন্তু", "তাই"],
        },
        "te": {
            "name": "Telugu",
            "native": "తెలుగు",
            "script": "Telu",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["మరియు", "కానీ", "కాబట్టి"],
        },
        "gu": {
            "name": "Gujarati",
            "native": "ગુજરાતી",
            "script": "Gujr",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["અને", "પરંતુ", "તેથી"],
        },
        "kn": {
            "name": "Kannada",
            "native": "ಕನ್ನಡ",
            "script": "Knda",
            "rtl": False,
            "sentence_endings": [".", "!", "?"],
            "conjunctions": ["ಮತ್ತು", "ಆದರೆ", "ಆದ್ದರಿಂದ"],
        },
        "pa": {
            "name": "Punjabi",
            "native": "ਪੰਜਾਬੀ",
            "script": "Guru",
            "rtl": False,
            "sentence_endings": ["।", "!", "?"],
            "conjunctions": ["ਅਤੇ", "ਪਰ", "ਇਸ ਲਈ"],
        },
        "unknown": {
            "name": "Unknown",
            "native": "Unknown",
            "script": "Latn",
            "rtl": False,
            "sentence_endings": [".", "!", "?", "।", "。"],
            "conjunctions": ["and", "but", "however"],
        },
    }

    # OCR language mappings
    OCR_LANGUAGE_MAP = {
        "en": "eng",
        "hi": "hin",
        "zh": "chi_sim",
        "ur": "urd",
        "ta": "tam",
        "ml": "mal",
        "mr": "mar",
        "bn": "ben",
        "te": "tel",
        "gu": "guj",
        "kn": "kan",
        "pa": "pan",
        "unknown": "eng",  # Default to English for unknown
    }

    # Script to Tesseract language mapping (for OSD-based detection)
    # Maps Tesseract OSD script names to relevant Tesseract language packs
    # Multiple languages per script handle cases where one script represents multiple languages
    # English fallback (+eng) handles mixed-script documents (common in Indian context)
    SCRIPT_TESSERACT_MAP = {
        'Devanagari': 'hin+mar+eng',    # Hindi, Marathi + English fallback
        'Bengali': 'ben+eng',            # Bengali + English
        'Tamil': 'tam+eng',              # Tamil + English
        'Telugu': 'tel+eng',             # Telugu + English
        'Malayalam': 'mal+eng',          # Malayalam + English
        'Gujarati': 'guj+eng',           # Gujarati + English
        'Kannada': 'kan+eng',            # Kannada + English
        'Gurmukhi': 'pan+eng',           # Punjabi + English
        'Arabic': 'urd+eng',             # Urdu + English
        'Latin': 'eng',                  # English
        'Han': 'chi_sim+eng',            # Chinese (generic Han script)
        'HanS': 'chi_sim+eng',           # Chinese Simplified
        'HanT': 'chi_tra+eng',           # Chinese Traditional
    }

    # Generate all possible translation pairs for 12 languages
    # Supports bidirectional translation between all languages
    CORE_LANGUAGES = ["en", "hi", "zh", "ur"]
    EXTENDED_INDIAN_LANGUAGES = ["ta", "ml", "mr", "bn", "te", "gu", "kn", "pa"]
    ALL_LANGUAGES = CORE_LANGUAGES + EXTENDED_INDIAN_LANGUAGES

    # Generate all bidirectional pairs dynamically
    TRANSLATION_PAIRS = []
    for src in ALL_LANGUAGES:
        for tgt in ALL_LANGUAGES:
            if src != tgt:  # Don't include same-language pairs
                TRANSLATION_PAIRS.append((src, tgt))

    # Total: 12 languages × 11 targets = 132 translation pairs

    @classmethod
    def is_supported(cls, lang_code):
        """Check if language is supported"""
        return lang_code in cls.SUPPORTED_LANGUAGES

    @classmethod
    def validate_pair(cls, src_lang, tgt_lang):
        """Validate translation pair - relaxed validation for extended languages"""
        # Allow 'unknown' source language to pass through to model
        if src_lang != "unknown" and not cls.is_supported(src_lang):
            raise ValueError(
                f"Source language '{src_lang}' not supported. Supported: en, hi, zh, ur, ta, ml, mr, bn, te, gu, kn, pa"
            )
        if not cls.is_supported(tgt_lang):
            raise ValueError(
                f"Target language '{tgt_lang}' not supported. Supported: en, hi, zh, ur, ta, ml, mr, bn, te, gu, kn, pa"
            )
        # Removed same-language check - let the model handle it
        # Model is smart enough to detect and translate properly even if detection was wrong
        return True

    @classmethod
    def get_language_info(cls, lang_code):
        """Get language information"""
        if not cls.is_supported(lang_code):
            raise ValueError(f"Language '{lang_code}' not supported")
        return cls.SUPPORTED_LANGUAGES[lang_code]

    @classmethod
    def get_all_languages(cls):
        """Get all supported languages"""
        return cls.SUPPORTED_LANGUAGES

    @classmethod
    def get_ocr_lang(cls, lang_code):
        """Get OCR language code"""
        return cls.OCR_LANGUAGE_MAP.get(lang_code, "eng")

    @classmethod
    def get_tesseract_langs_for_script(cls, script):
        """
        Get Tesseract language codes for a detected script (from OSD).

        Args:
            script: Script name detected by Tesseract OSD (e.g., 'Devanagari', 'Tamil')

        Returns:
            String of Tesseract language codes (e.g., 'hin+mar+eng' for Devanagari)
            Falls back to 'eng' if script not recognized
        """
        return cls.SCRIPT_TESSERACT_MAP.get(script, 'eng')