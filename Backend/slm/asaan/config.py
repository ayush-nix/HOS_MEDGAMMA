"""Asaan-local configuration consumed by ``ds.py`` via ``from config import Config``."""
import os


class Config:
    EMBEDDING_MODEL       = os.getenv("EMBEDDING_MODEL", os.getenv("EMBED_MODEL", "nomic-embed-text:latest"))
    EMBEDDING_BASE_URL    = os.getenv("EMBEDDING_BASE_URL", os.getenv("OLLAMA_BASE_URL", "http://172.17.0.1:11434"))
    EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0"))

    GENERATIVE_MODEL       = os.getenv("GENERATIVE_MODEL", os.getenv("ASAAN_MODEL", "asaan-slm-model:latest"))
    GENERATIVE_BASE_URL    = os.getenv("GENERATIVE_BASE_URL", os.getenv("OLLAMA_BASE_URL", "http://172.17.0.1:11434"))
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.18"))

    CHUNK_SIZE    = int(os.getenv("CHUNK_SIZE", "1024"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))

    RETRIEVAL_K       = int(os.getenv("RETRIEVAL_K", "8"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.7"))
    BM25_WEIGHT       = float(os.getenv("BM25_WEIGHT", "0.3"))

    MAX_FILE_SIZE_BYTES = int(os.getenv("MAX_FILE_SIZE_BYTES", str(50 * 1024 * 1024)))
