import os
from pydantic_settings import BaseSettings
from dotenv import load_dotenv

load_dotenv()


class Settings(BaseSettings):
    PROJECT_NAME: str = "AIaaS"
    DEBUG: bool = True
    API_V1_STR: str = "/api/v1"
    MODEL_DIR: str = "ml_models/deployed"

    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 480

    POSTGRES_CONNECTION_STRING: str = ""
    MONGODB_CONNECTION_STRING: str = ""
    DATABASE_NAME: str = "aiaas"

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
