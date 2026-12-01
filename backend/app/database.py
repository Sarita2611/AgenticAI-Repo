import os
from pathlib import Path
from typing import Generator

from dotenv import load_dotenv
from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "postgresql+psycopg2://user:password@localhost:4134/pn_learn",
)

engine = create_engine(DATABASE_URL, echo=False)


def create_db_and_tables() -> None:
    from models import schemas  # noqa: F401

    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    SQLModel.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                'ALTER TABLE "ragevaluationresult" '
                'ALTER COLUMN "precision" DROP NOT NULL, '
                'ALTER COLUMN "recall" DROP NOT NULL, '
                'ALTER COLUMN "mrr" DROP NOT NULL'
            )
        )


def get_session() -> Generator[Session, None, None]:
    with Session(engine) as session:
        yield session
