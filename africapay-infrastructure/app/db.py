"""Database engine and session lifecycle for the persistent core."""
from __future__ import annotations

import os
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


DATABASE_URL = os.getenv(
    "AFRICAPAY_DATABASE_URL",
    "postgresql+psycopg://africapay:africapay@localhost:5432/africapay",
)

engine = create_engine(
    DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
)
SessionLocal = sessionmaker(bind=engine, class_=Session, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    """Yield one request-scoped session; callers own transaction boundaries."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
