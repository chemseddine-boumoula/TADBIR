"""AI model metadata and optional forecast inference API routes."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.ai.service import AIService
from app.persistence.session import get_db
from app.schemas.ai import ModelCard, ModelPrediction, ModelPredictRequest

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get(
    "/model",
    response_model=ModelCard,
    summary="Describe Active AI Model Adapter",
)
def get_ai_model(db: Session = Depends(get_db)) -> ModelCard:
    """Return metadata and availability status for the configured AI adapter."""
    return AIService(db).describe_model()


@router.post(
    "/predict",
    response_model=ModelPrediction,
    summary="Run Optional AI Baseline Forecast",
)
def predict_ai(
    payload: ModelPredictRequest,
    db: Session = Depends(get_db),
) -> ModelPrediction:
    """Run optional AI prediction (or fallback if unavailable/insufficient data) and persist ModelInference."""
    return AIService(db).predict_and_persist(payload)
