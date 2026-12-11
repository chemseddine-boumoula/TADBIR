"""CLI script to initialize tables and seed simulated demo data."""

from app.ingestion.seed import seed_database
from app.persistence.session import SessionLocal, init_db


def main() -> None:
    """Create database tables and load idempotent simulated demo records."""
    init_db()
    with SessionLocal() as db:
        result = seed_database(db)
    print(f"Seed complete: {result}")


if __name__ == "__main__":
    main()
