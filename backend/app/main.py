from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.core.database import engine, Base

# Import models to ensure they register on Base
from app.models.db_models import User, Chat, Message

# Create database tables automatically
Base.metadata.create_all(bind=engine)

from contextlib import asynccontextmanager
from sentence_transformers import SentenceTransformer, CrossEncoder

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load embedding and reranking models into memory at server startup
    print("[Lifespan] Pre-loading RAG Embedding and Reranker models...")
    device = getattr(settings, "RAG_DEVICE", "cpu")
    app.state.embed_model = SentenceTransformer("BAAI/bge-small-en-v1.5", device=device)
    app.state.reranker = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2", device=device)
    print("[Lifespan] Models loaded successfully.")
    yield
    # Clean up model references
    app.state.embed_model = None
    app.state.reranker = None

app = FastAPI(
    title="NyayaBot API",
    description="Backend service for NyayaBot, the Advanced Indian Law RAG Chatbot",
    version="1.0.0",
    lifespan=lifespan,
)


# Set up CORS middleware to allow local frontend access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact domains
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Import and register routers
from app.api import auth, chat

app.include_router(auth.router, prefix="/api")
app.include_router(chat.router, prefix="/api")


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "NyayaBot Backend",
        "version": "1.0.0",
    }
