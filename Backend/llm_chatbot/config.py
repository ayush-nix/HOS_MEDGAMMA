# import os


# class Config:
#     EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3:latest")
#     EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0.0"))
#     EMBEDDING_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
# #llama4:16x17b
#     GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "gpt-oss:120b")
#     GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.35"))
#     GENERATIVE_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
#     GENERATIVE_CONTEXT_LENTGH = int(os.getenv("GENERATIVE_CONTEXT_LENTGH", "32000"))

#     RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "15"))
#     SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.60"))
#     BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.40"))

#     CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
#     CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))

import os


class Config:
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3:latest")
    EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0.0"))
    EMBEDDING_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://192.168.210.167:9000")
#llama4:16x17b
    # Gateway Configuration
    GATEWAY_URL = "http://gateway_service:8016"
    # GATEWAY_URL = "http://192.168.210.167:8062/v1/chat/completions"
    
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "llama3.1:8b")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.35"))
    # Use Gateway URL for generation
    GENERATIVE_BASE_URL = GATEWAY_URL
    GENERATIVE_BASE_URL_OLLAMA=os.getenv("OLLAMA_BASE_URL", "http://192.168.210.167:9000")
    GENERATIVE_CONTEXT_LENTGH = int(os.getenv("GENERATIVE_CONTEXT_LENTGH", "32000"))

    RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "15"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.60"))
    BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.40"))

    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))

    # --- NEW: Vision Language Model (auto-used when images uploaded) ---
    VISION_MODEL = os.getenv("VISION_MODEL", "llama3.2-vision:90b")
    # VISION_MODEL = os.getenv("VISION_MODEL", "llama3.1:8b")
    # --- NEW: Code Generation Model (user-selectable) ---
    CODE_MODEL = os.getenv("CODE_MODEL", "codestral:22b")

    # --- NEW: Safety Guard Model (auto-used on every query) ---
    GUARD_MODEL = os.getenv("GUARD_MODEL", "llama-guard3:1b")
    # GUARD_MODEL = os.getenv("GUARD_MODEL", "llama3.1:8b")
    # --- NEW: OCR confidence threshold (0-100, avg word confidence) ---
    OCR_CONFIDENCE_THRESHOLD = int(os.getenv("OCR_CONFIDENCE_THRESHOLD", "60"))

    # --- NEW: Code generation temperature (0 = deterministic, correct syntax) ---
    CODE_TEMPERATURE = float(os.getenv("CODE_TEMPERATURE", "0.0"))

    RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "15"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.60"))
    BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.40"))

    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))