import os
from urllib.parse import urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def normalize_database_url(url: str) -> str:
    clean = (url or "").strip()
    if clean.lower().startswith("psql "):
        clean = clean[5:].strip()
    if len(clean) >= 2 and clean[0] == clean[-1] and clean[0] in ("'", '"'):
        clean = clean[1:-1].strip()
    if clean.startswith("postgres://"):
        clean = clean.replace("postgres://", "postgresql+psycopg://", 1)
    elif clean.startswith("postgresql://"):
        clean = clean.replace("postgresql://", "postgresql+psycopg://", 1)
    if ("render.com" in clean or "neon.tech" in clean) and "sslmode=" not in clean:
        sep = "&" if "?" in clean else "?"
        clean = f"{clean}{sep}sslmode=require"
    return clean


def extract_db_host(url: str) -> str:
    """Return safe hostname/path without exposing credentials."""
    clean = normalize_database_url(url)
    if clean.startswith("sqlite"):
        return clean.replace("sqlite:///", "sqlite:", 1)
    parsed = urlparse(clean.replace("postgresql+psycopg://", "postgresql://", 1))
    host = parsed.hostname or "postgres"
    db_name = (parsed.path or "").lstrip("/") or "postgres"
    return f"{host}/{db_name}"


DATABASE_URL = normalize_database_url(
    os.getenv("DATABASE_URL", "sqlite:///./coreauth_local.db")
)
AUTH_DB_HOST = extract_db_host(DATABASE_URL)
IS_SQLITE = DATABASE_URL.startswith("sqlite")

connect_args = {"check_same_thread": False} if IS_SQLITE else {}
engine_kwargs: dict = {
    "pool_pre_ping": True,
    "connect_args": connect_args,
}

if IS_SQLITE:
    # Translate schema="auth" seamlessly to default SQLite schema for zero-config local tests
    engine_kwargs["execution_options"] = {"schema_translate_map": {"auth": None}}
else:
    # Render Free shared PostgreSQL pool protection
    engine_kwargs.update(
        {
            "pool_size": 2,
            "max_overflow": 1,
            "pool_timeout": 10,
            "pool_recycle": 300,
        }
    )

engine = create_engine(DATABASE_URL, **engine_kwargs)

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def init_db() -> None:
    if not IS_SQLITE:
        with engine.begin() as conn:
            conn.execute(text("CREATE SCHEMA IF NOT EXISTS auth"))
    Base.metadata.create_all(bind=engine)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
