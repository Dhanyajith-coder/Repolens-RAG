import logging
import time

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.chat import router as chat_router
from app.api.graph import router as graph_router
from app.api.repos import router as repos_router
from app.config import settings
from app.errors import RepoLensError
from app.logging_config import configure_logging
from app.services.llm_client import OllamaLLMClient

configure_logging()
logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    description="AI-powered repository analysis and code understanding",
    version=settings.app_version,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Log HTTP method, path, status code, and duration for observability."""
    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000
    logger.info(
        "%s %s -> %s (%.1f ms)",
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )
    return response


@app.exception_handler(RepoLensError)
async def repolens_error_handler(request: Request, exc: RepoLensError):
    """Log and return structured JSON errors for known domain exceptions."""
    logger.warning(
        "%s %s -> %s: %s",
        request.method,
        request.url.path,
        exc.status_code,
        exc.message,
    )

    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": exc.message,
            "error_type": type(exc).__name__,
        },
    )


app.include_router(repos_router)
app.include_router(chat_router)
app.include_router(graph_router)


@app.get("/")
def home():
    return {
        "message": "Welcome to RepoLens API",
        "status": "Running successfully",
        "version": settings.app_version,
    }


@app.get("/health")
def health_check():
    ollama_status = OllamaLLMClient().status()
    return {
        "status": "healthy",
        "environment": settings.repolens_env,
        "ollama": {
            "reachable": ollama_status["reachable"],
            "model": ollama_status["model"],
            "model_ready": ollama_status["model_ready"],
        },
    }
