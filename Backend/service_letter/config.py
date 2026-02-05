"""Configuration settings for service_letter service."""
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Configuration class for service_letter service."""

    # Generative model configuration (Ollama)
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "llama3.1:8b")
    GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434"))
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0"))

    # Storage configuration
    SAVE_FOLDER = os.getenv("SERVICE_LETTER_SAVE_FOLDER", "./generated_service_letters")

    # Defaults
    DEFAULT_SECURITY_CLASSIFICATION = os.getenv("DEFAULT_SECURITY_CLASSIFICATION", "CONFIDENTIAL")
    DEFAULT_PRECEDENCE = os.getenv("DEFAULT_PRECEDENCE", "IMMEDIATE")


