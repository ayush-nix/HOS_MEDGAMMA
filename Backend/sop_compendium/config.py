"""Configuration settings for SOP compendium service."""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Configuration class for sop_compendium service."""
    
    # Embedding model configuration
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")
    # EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "http://152.160.6.33:11434")
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "http://localhost:11434")
    EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0"))
    
    # Generative model configuration
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "llama3.1:8b")
    # GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", "http://152.160.6.33:11434")
    GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", "http://localhost:11434")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0"))
    
    # Chunk configuration
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1024"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "120"))
    
    # Retrieval configuration
    RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "8"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.65"))
    BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.35"))

    # Backend domains endpoint (used to fetch available domains dynamically)
    DOMAINS_URL = os.getenv(
        "DOMAINS_URL",
        "http://backend:8000/sop/domains"
    )
    
    # Reranker API configuration (optional - if not set, reranking will be skipped)
    RERANKER_API_URL = os.getenv("RERANKER_API_URL", None)  # Set to None to disable reranking