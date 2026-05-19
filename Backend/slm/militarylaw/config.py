import os

class Config:
    GENERATIVE_MODEL = os.getenv("GENERATIVE_MODEL", "law:latest")  # Your Ollama model name
    GENERATIVE_BASE_URL = os.getenv("GENERATIVE_BASE_URL", "http://localhost:11434")
    GENERATIVE_TEMPERATURE = float(os.getenv("GENERATIVE_TEMPERATURE", "0.2"))
    GENERATIVE_MAX_TOKENS = int(os.getenv("GENERATIVE_MAX_TOKENS", "512"))
