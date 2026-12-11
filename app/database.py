import os

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


def normalize_database_url(url: str) -> str:
    clean = (url or "").strip()
    if clean.startswith("postgres://"):
        clean = clean.replace("postgres://", "postgresql+psycopg://", 1)
    elif clean.startswith("postgresql://"):
        clean = clean.replace("postgresql://", "postgresql+psycopg://", 1)
    if "render.com" in clean and "sslmode=" not in clean:
        sep = "&" if "?" in clean else "?"
        clean = f"{clean}{sep}sslmode=require"
    return clean


DATABASE_URL = normalize_database_url(
    os.getenv("DATABASE_URL", "sqlite:///./coreauth_local.db")
)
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
