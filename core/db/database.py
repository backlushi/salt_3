# core/db/database.py
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session
from core.db.base import Base

# SQLite database
DATABASE_URL = "sqlite:///./kitchen.db"

# Create engine
engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False},  # Needed for SQLite
    echo=False  # Set to True for SQL query logging
)

# Create SessionLocal class
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

def get_db() -> Session:
    """Dependency для FastAPI"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def init_db():
    """Инициализация БД (создание всех таблиц)"""
    Base.metadata.create_all(bind=engine)
