from pydantic_settings import BaseSettings
from pydantic import ConfigDict
import os

class Settings(BaseSettings):
    PORT: int = 8000
    HOST: str = "127.0.0.1"
    
    # SQLite Database Connection
    DATABASE_URL: str = "sqlite:///./nyayabot.db"
    
    # JWT Authentication Config
    SECRET_KEY: str = "supersecretkeyreplaceinproduction12345"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    
    # RAG Config
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    LLM_PROVIDER: str = "groq"
    LLM_MODEL: str = "llama3.1:8b"
    EMBEDDING_PROVIDER: str = "local"
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    CHROMADB_DIR: str = "./chroma_db"
    RAG_DEVICE: str = "cpu"
    
    # Optional keys
    GROQ_API_KEY: str | None = None
    CLAUDE_API_KEY: str | None = None
    OPENAI_API_KEY: str | None = None

    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

settings = Settings()
