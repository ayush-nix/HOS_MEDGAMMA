"""Configuration settings for document query service."""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

class Config:
    """Configuration class for doc_query service."""
    
    # Generative model configuration
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "gpt-oss:20b")
    GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", "http://192.168.210.167:11434")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.2"))
    GENERATIVE_NUM_CTX = int(os.getenv("GENERATIVE_NUM_CTX", "32000"))
    
    # Chunk configuration
    CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "1300"))
    CHUNK_OVERLAP = int(os.getenv("CHUNK_OVERLAP", "130"))
    
