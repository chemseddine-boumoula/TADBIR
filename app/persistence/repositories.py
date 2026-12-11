"""Base repository abstractions for SQLAlchemy persistence."""

from typing import Generic, TypeVar

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.persistence.session import Base

ModelT = TypeVar("ModelT", bound=Base)


class BaseRepository(Generic[ModelT]):
    """Generic repository helper providing common CRUD operations."""

    def __init__(self, db: Session, model: type[ModelT]) -> None:
        self.db = db
        self.model = model

    def get(self, entity_id: object) -> ModelT | None:
        """Fetch an entity by primary key."""
        return self.db.get(self.model, entity_id)

    def list_all(self) -> list[ModelT]:
        """Return all rows for the model."""
        return list(self.db.scalars(select(self.model)).all())

    def add(self, instance: ModelT) -> ModelT:
        """Stage an entity in the current session."""
        self.db.add(instance)
        return instance
