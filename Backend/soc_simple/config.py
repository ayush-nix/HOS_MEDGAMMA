"""Configuration settings for SOC Simple service."""
import os

class Config:
    """Configuration class for SOC Simple service."""
    
    # LLM configuration
    OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.1:8b")
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434")
    
    # Storage configuration
    SAVE_FOLDER = os.getenv("SOC_SAVE_FOLDER", "./generated_soc_simple")
    
    # Required fields for SOC (only 2 questions)
    REQUIRED_FIELDS = [
        "title",
        "comprehensive_answer"
    ]
