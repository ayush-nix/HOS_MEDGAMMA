"""Configuration settings for document generator service."""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Configuration class for doc_generator service."""
    
    # Ollama LLM configuration
    OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://152.160.6.33:9000")
    MODEL_NAME = os.getenv("MODEL_NAME", "llama3.1:8b")
    MODEL_TEMPERATURE = float(os.getenv("MODEL_TEMPERATURE", "0.2"))
    
    # Directory configuration
    UPLOAD_DIR = os.getenv("UPLOAD_DIR", "uploads")
    OUTPUT_DIR = os.getenv("OUTPUT_DIR", "converted")
    
    # Application configuration
    APP_TITLE = "Defence Document Generator"
    
    # Formatting configuration
    FORMATTING_ANALYSIS_FILE = os.getenv(
        "FORMATTING_ANALYSIS_FILE", 
        "./precise_formatting_analysis.json"
    )

