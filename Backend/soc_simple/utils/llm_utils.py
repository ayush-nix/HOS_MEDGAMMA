"""LLM utility functions."""
import os
import time
from typing import Optional

try:
    from langchain_ollama import ChatOllama
    _OLLAMA_AVAILABLE = True
except Exception:
    _OLLAMA_AVAILABLE = False


def maybe_llm_generate(prompt: str, use_json_format: bool = False) -> str:
    """Invoke LLM and extract string content from response."""
    if not _OLLAMA_AVAILABLE:
        return ""
    
    try:
        model_kwargs = {}
        if use_json_format:
            model_kwargs['format'] = 'json'
        
        # Use HTTP Ollama connection from config
        from config import Config
        
        model_name = os.getenv("OLLAMA_MODEL", Config.OLLAMA_MODEL)
        
        # Always create new instance with proper configuration
        # (ChatOllama is lightweight and model_kwargs like format='json' are important)
        llm = ChatOllama(
            model=model_name,
            base_url=Config.OLLAMA_BASE_URL,
            **model_kwargs
        )
        print("*****************")
        print(llm)
        print("*****************")
        
        start_time = time.time()
        response = llm.invoke(prompt)
        end_time = time.time()
        print(f"DEBUG: LLM generation completed in {end_time - start_time:.2f} seconds")
        
        return response.content.strip()
    except Exception as e:
        print(f"ERROR calling LLM: {e}")
        return ""
