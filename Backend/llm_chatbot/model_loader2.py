import asyncio
from typing import List
from langchain_ollama import ChatOllama, OllamaEmbeddings

MODEL_INSTANCES = {}

async def preload_models(model_names: List[str], embed_names: List[str]):
    """
    Preload specified Ollama models into VRAM at startup.
    
    Args:
        model_names: List of model names to preload (e.g., ['llama3.1:8b'])
    """
    print(f"Starting model preloading for: {model_names}")
    
    for model_name in model_names:
        try:
            # Make a simple API call to load the model into VRAM
            # This will pull the model if not available and keep it loaded
            print(f"Loading model: {model_name}...")
            
            # Initialize ChatOllama (consistent with rest of codebase)
            llm = ChatOllama(
                model=model_name,
                temperature=0,
                base_url="http://152.160.6.33:9000",
                num_ctx=32000
            )
            
            # Run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: llm.invoke("warmup")  # Minimal warmup call
            )
            MODEL_INSTANCES[model_name] = llm
            print(f"Model {model_name} loaded successfully and ready in VRAM")
            
        except Exception as e:
            print(f"Failed to load model {model_name}: {e}")
            print(f"Make sure Ollama is running and model is available")
    
    for model_name in embed_names:
        try:
            # Make a simple API call to load the model into VRAM
            # This will pull the model if not available and keep it loaded
            print(f"Loading model: {model_name}...")
            embed = OllamaEmbeddings(
                model=model_name,
                temperature=0,
                base_url="http://152.160.6.33:9000"
            )
            
            # Run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: embed.embed_query("warmup")  # Minimal warmup call
            )
            MODEL_INSTANCES[model_name] = embed
            print(f"Model {model_name} loaded successfully and ready in VRAM")
            
        except Exception as e:
            print(f"Failed to load model {model_name}: {e}")
            print(f"Make sure Ollama is running and model is available")



# Configuration: Add models to preload here
MODELS_TO_PRELOAD = [
    "llama3.1:8b",
    "gpt-oss:120b",
    "llama4:16x17b",
]

EMBEDMODELS_TO_RELOAD = [
    "nomic-embed-text"
]

def get_model(name):
    return MODEL_INSTANCES.get(name)