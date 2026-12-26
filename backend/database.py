
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import declarative_base, sessionmaker

import os

# Project root folder
BASE_DIR = Path(__file__).resolve().parent.parent

# SQLite database file
DB_PATH = BASE_DIR / os.environ.get("TWIGGY_DB_NAME", "twiggy.db")
DATABASE_URL = f"sqlite:///{DB_PATH}"

# Database connection
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False
)

# Database session
SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

# Base class for database models
Base = declarative_base()


# Dependency for FastAPI endpoints
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# Create all database tables
def init_db():
    Base.metadata.create_all(bind=engine)

    inspector = inspect(engine)
    user_columns = {
        column["name"]
        for column in inspector.get_columns("users")
    }

    confirmation_columns = {
        column["name"]
        for column in inspector.get_columns("order_confirmations")
    }

    with engine.begin() as connection:
        if "delivery_lat" not in user_columns:
            connection.execute(
                text("ALTER TABLE users ADD COLUMN delivery_lat FLOAT")
            )

        if "delivery_lng" not in user_columns:
            connection.execute(
                text("ALTER TABLE users ADD COLUMN delivery_lng FLOAT")
            )

        if "cart_snapshot" not in confirmation_columns:
            connection.execute(
                text(
                    "ALTER TABLE order_confirmations "
                    "ADD COLUMN cart_snapshot TEXT"
                )
            )

        if "presented_at" not in confirmation_columns:
            connection.execute(
                text(
                    "ALTER TABLE order_confirmations "
                    "ADD COLUMN presented_at INTEGER"
                )
            )
