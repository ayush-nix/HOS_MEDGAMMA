"""Configuration settings for document query service."""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Configuration class for doc_query service."""
    
    # Embedding model configuration
    EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "nomic-embed-text:latest")
    EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "http://152.160.6.33:9000")
    EMBEDDING_TEMPERATURE = float(os.getenv("EMBEDDING_TEMPERATURE", "0"))
    
    # Generative model configuration
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "llama3.1:8b")
    GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", "http://152.160.6.33:9000")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.18"))
    
    # Chunk configuration
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1024"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "100"))
    
    # Retrieval configuration
    RETRIEVAL_K = int(os.getenv("RETRIEVAL_K", "8"))
    SIMILARITY_WEIGHT = float(os.getenv("SIMILARITY_WEIGHT", "0.7"))
    BM25_WEIGHT = float(os.getenv("BM25_WEIGHT", "0.3"))
