"""Abstract AI model adapter interface for optional exogenous forecasts."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date

from app.schemas.ai import ModelCard, ModelPrediction


@dataclass(frozen=True, slots=True)
class AdapterPredictionRequest:
    """Normalized pure input passed to a ModelAdapter.predict() implementation."""

    wilaya_code: str
    target_variable: str
    period: str
    period_start: date
    period_end: date
    historical_series: tuple[tuple[date, float], ...]


class ModelAdapter(ABC):
    """Abstract interface for optional AI prediction adapters.

    AI outputs are strictly optional exogenous forecast inputs for scenarios;
    adapters must never mutate water balances, bypass CSV validation,
    perform allocation, or make human decisions.
    """

    @abstractmethod
    def is_available(self) -> bool:
        """Return True when the adapter is enabled and ready to serve predictions."""

    @abstractmethod
    def describe(self) -> ModelCard:
        """Return model card metadata describing this adapter."""

    @abstractmethod
    def predict(self, request: AdapterPredictionRequest) -> ModelPrediction:
        """Produce a prediction or explicit insufficient/unavailable fallback without fabricating data."""
