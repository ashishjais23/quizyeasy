import os

# Keep native C/ONNX/OpenCV thread pools bounded on small containers (e.g. 512 MB RAM)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.models.schemas import HealthResponse
from app.routers import documents, quizzes
from app.services.pdf_processor import is_ocr_available

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title="QuizLens API",
    description="AI-Powered PDF to MCQ Generator Backend",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(documents.router)
app.include_router(quizzes.router)


@app.get("/api/health", response_model=HealthResponse, tags=["system"])
async def health_check() -> HealthResponse:
    return HealthResponse(
        status="ok",
        ai_configured=settings.is_ai_configured(),
        llm_provider=settings.llm_provider,
        active_model=settings.active_model_name(),
        max_file_size_mb=settings.max_file_size_mb,
        ocr_available=is_ocr_available(),
    )
