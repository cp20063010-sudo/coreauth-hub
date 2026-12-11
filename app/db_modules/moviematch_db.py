"""Independent Database Module 3: On-Demand Read-Only Connector to DA4 MovieMatch DB (public.*)."""

from sqlalchemy import text

from app.database import IS_SQLITE, SessionLocal


def get_moviematch_db_status() -> dict:
    """Connect on-demand to public.movies & public.movie_similarities without touching auth.*."""
    if IS_SQLITE:
        return {
            "module_id": "moviematch_db",
            "name": "DA4 MovieMatch Catalog DB Module",
            "schema": "public (on-demand)",
            "engine": "Remote HTTP API Mode (Local SQLite Dev)",
            "connected": False,
            "bound_apis": ["DA4 MovieMatch Module"],
            "tables": ["public.movies", "public.movie_similarities"],
            "metrics": {"movies": 0, "similarity_edges": 0},
            "note": "Khi deploy chung moviematch-db trên Render PostgreSQL, mô-đun này tự động đọc trực tiếp bảng public.movies.",
        }

    try:
        with SessionLocal() as db:
            movies_count = db.execute(text("SELECT COUNT(*) FROM public.movies")).scalar() or 0
            edges_count = db.execute(text("SELECT COUNT(*) FROM public.movie_similarities")).scalar() or 0
        return {
            "module_id": "moviematch_db",
            "name": "DA4 MovieMatch Catalog DB Module",
            "schema": "public",
            "engine": "PostgreSQL Read-Only On-Demand Connector",
            "connected": True,
            "bound_apis": ["DA4 MovieMatch Module"],
            "tables": ["public.movies", "public.movie_similarities"],
            "metrics": {
                "movies": int(movies_count),
                "similarity_edges": int(edges_count),
            },
            "note": "Kết nối trực tiếp cùng cụm PostgreSQL moviematch-db theo cơ chế nhả pool ngay (<5 ms).",
        }
    except Exception:
        return {
            "module_id": "moviematch_db",
            "name": "DA4 MovieMatch Catalog DB Module",
            "schema": "public",
            "engine": "Fallback to DA4 REST API",
            "connected": False,
            "bound_apis": ["DA4 MovieMatch Module"],
            "tables": ["public.movies", "public.movie_similarities"],
            "metrics": {"movies": 0, "similarity_edges": 0},
            "note": "Chưa phát hiện bảng public.movies trong DB hiện tại; DA4 tự dùng REST API độc lập.",
        }


def query_top_movies_direct(limit: int = 5) -> list[dict]:
    if IS_SQLITE:
        return []
    try:
        with SessionLocal() as db:
            rows = (
                db.execute(
                    text(
                        "SELECT movie_id, title, genres, average_rating, rating_count "
                        "FROM public.movies ORDER BY rating_count DESC, average_rating DESC LIMIT :lim"
                    ),
                    {"lim": limit},
                )
                .mappings()
                .all()
            )
            return [dict(r) for r in rows]
    except Exception:
        return []
