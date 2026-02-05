import os


class Config:
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "bge-m3:latest")
    EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0.0"))
    EMBEDDING_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
#llama4:16x17b
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "gpt-oss:120b")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.35"))
    GENERATIVE_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
    GENERATIVE_CONTEXT_LENTGH = int(os.getenv("GENERATIVE_CONTEXT_LENTGH", "32000"))

    RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "15"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.60"))
    BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.40"))

    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "800"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "150"))

