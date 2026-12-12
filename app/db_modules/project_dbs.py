"""
Independent Per-Project Database Provisioning Modules (DA1 -> DA4).

Supports 3 automatic deployment topologies with zero code changes:
1. 4 Dedicated Cloud PostgreSQL URLs (env: DA1_DATABASE_URL .. DA4_DATABASE_URL)
2. Render Free Shared PostgreSQL with 4 strictly isolated schemas:
   da1_iris.*, da2_cancer.*, da3_aqi.*, da4_moviematch.*
3. Local Windows/Linux development with 4 separate physical SQLite database files:
   data/da1_iris.db, data/da2_cancer.db, data/da3_aqi.db, data/da4_moviematch.db
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from app.database import AUTH_DB_HOST, IS_SQLITE, engine as shared_engine, extract_db_host, normalize_database_url

BASE_DIR = Path(__file__).resolve().parents[2]
LOCAL_DB_DIR = BASE_DIR / "data"
STRICT_ISOLATED_PROJECT_DBS = os.getenv("STRICT_ISOLATED_PROJECT_DBS", "true").strip().lower() not in (
    "0",
    "false",
    "no",
)

PROJECT_DB_SPECS: dict[str, dict[str, str]] = {
    "iris": {
        "app_id": "iris",
        "project_code": "DA1",
        "display_name": "CSDL Dự án 1 — Iris Classifier",
        "db_name": "da1_iris",
        "schema": "da1_iris",
        "env_var": "DA1_DATABASE_URL",
        "sqlite_file": "da1_iris.db",
        "bound_api": "/api/gateway/iris/invoke · https://iris-fastapi-1-zxxi.onrender.com",
        "default_config": json.dumps(
            {"default_species_view": "setosa", "auto_log_predictions": True}, ensure_ascii=False
        ),
    },
    "breast-cancer": {
        "app_id": "breast-cancer",
        "project_code": "DA2",
        "display_name": "CSDL Dự án 2 — Breast Cancer SVM",
        "db_name": "da2_cancer",
        "schema": "da2_cancer",
        "env_var": "DA2_DATABASE_URL",
        "sqlite_file": "da2_cancer.db",
        "bound_api": "/api/gateway/breast-cancer/invoke · https://breast-cancer-svm-api-nsqn.onrender.com",
        "default_config": json.dumps(
            {"clinical_threshold": 0.50, "anonymize_case_code": True}, ensure_ascii=False
        ),
    },
    "air-quality": {
        "app_id": "air-quality",
        "project_code": "DA3",
        "display_name": "CSDL Dự án 3 — Air Quality Forecast",
        "db_name": "da3_aqi",
        "schema": "da3_aqi",
        "env_var": "DA3_DATABASE_URL",
        "sqlite_file": "da3_aqi.db",
        "bound_api": "/api/gateway/air-quality/invoke · https://air-quality-forecast-platform-di2t.onrender.com",
        "default_config": json.dumps(
            {"favorite_station": "AOTIZHONGXIN", "pm25_alert_threshold": 150}, ensure_ascii=False
        ),
    },
    "moviematch": {
        "app_id": "moviematch",
        "project_code": "DA4",
        "display_name": "CSDL Dự án 4 — MovieMatch Studio",
        "db_name": "da4_moviematch",
        "schema": "da4_moviematch",
        "env_var": "DA4_DATABASE_URL",
        "sqlite_file": "da4_moviematch.db",
        "bound_api": "/api/gateway/moviematch/invoke · https://moviematch-api-ystu.onrender.com",
        "default_config": json.dumps(
            {"preferred_genres": ["Sci-Fi", "Animation", "Drama"], "watchlist_limit": 50}, ensure_ascii=False
        ),
    },
}

_LOCK = threading.Lock()
_ENGINES: dict[str, tuple[Engine, str, str, str]] = {}
_INITIALIZED_APPS: set[str] = set()
# Maps app_id -> (Engine, mode_label, table_prefix, safe_host)
# mode_label in ("dedicated_postgres", "isolated_pg_schema", "separate_sqlite_file")


def _utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve_engine(app_id: str) -> tuple[Engine, str, str, str]:
    with _LOCK:
        if app_id in _ENGINES:
            return _ENGINES[app_id]

        spec = PROJECT_DB_SPECS[app_id]
        custom_url = (os.getenv(spec["env_var"]) or "").strip()

        if custom_url:
            norm = normalize_database_url(custom_url)
            safe_host = extract_db_host(norm)
            if norm.startswith("sqlite"):
                eng = create_engine(norm, pool_pre_ping=True, connect_args={"check_same_thread": False})
                entry = (eng, "separate_sqlite_file", "", safe_host)
            else:
                eng = create_engine(
                    norm,
                    pool_pre_ping=True,
                    pool_size=1,
                    max_overflow=1,
                    pool_timeout=10,
                    pool_recycle=300,
                )
                entry = (eng, "dedicated_postgres", f"{spec['schema']}.", safe_host)
        elif not IS_SQLITE:
            if STRICT_ISOLATED_PROJECT_DBS:
                raise RuntimeError(
                    f"Che do cach ly tuyet doi dang bat: can gan bien moi truong {spec['env_var']} "
                    f"(Neon/PostgreSQL rieng), khong dung chung CSDL dang nhap CoreAuth."
                )
            entry = (shared_engine, "isolated_pg_schema", f"{spec['schema']}.", AUTH_DB_HOST)
        else:
            # Local dev: create 4 separate physical SQLite files under data/ (strictly separate from coreauth_local.db)
            LOCAL_DB_DIR.mkdir(parents=True, exist_ok=True)
            db_file = LOCAL_DB_DIR / spec["sqlite_file"]
            eng = create_engine(
                f"sqlite:///{db_file.as_posix()}",
                pool_pre_ping=True,
                connect_args={"check_same_thread": False},
            )
            entry = (eng, "separate_sqlite_file", "", f"sqlite:data/{spec['sqlite_file']}")

        _ENGINES[app_id] = entry
        return entry


def init_single_project_db(app_id: str, force: bool = False) -> dict[str, Any]:
    spec = PROJECT_DB_SPECS[app_id]
    eng, mode, prefix, safe_host = _resolve_engine(app_id)
    if not force and app_id in _INITIALIZED_APPS:
        return {"app_id": app_id, "mode": mode, "schema": spec["schema"], "host": safe_host, "ok": True}

    with eng.begin() as conn:
        if prefix:
            schema = spec["schema"]
            conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {schema}"))
        conn.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {prefix}user_profiles (
                    user_id VARCHAR(36) PRIMARY KEY,
                    email VARCHAR(255) NOT NULL,
                    full_name VARCHAR(140) NOT NULL,
                    role VARCHAR(32) NOT NULL DEFAULT 'user',
                    project_config_json TEXT NOT NULL DEFAULT '{{}}',
                    provisioned_at VARCHAR(48) NOT NULL,
                    last_synced_at VARCHAR(48) NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                f"""
                CREATE TABLE IF NOT EXISTS {prefix}ml_records (
                    id VARCHAR(36) PRIMARY KEY,
                    user_id VARCHAR(36) NOT NULL,
                    model_version VARCHAR(64) NOT NULL DEFAULT '1.0.0',
                    summary_json TEXT NOT NULL DEFAULT '{{}}',
                    latency_ms INTEGER NOT NULL DEFAULT 0,
                    cache_hit INTEGER NOT NULL DEFAULT 0,
                    created_at VARCHAR(48) NOT NULL
                )
                """
            )
        )
    _INITIALIZED_APPS.add(app_id)
    return {"app_id": app_id, "mode": mode, "schema": spec["schema"], "host": safe_host, "ok": True}


def init_all_project_dbs() -> list[dict[str, Any]]:
    results = []
    for app_id in PROJECT_DB_SPECS:
        try:
            results.append(init_single_project_db(app_id, force=True))
        except Exception as exc:
            results.append({"app_id": app_id, "ok": False, "error": str(exc)[:180]})
    return results


def delete_user_from_project_dbs(user_id: str) -> None:
    """Remove a deleted user's profile and ML history across all 4 isolated project DBs."""
    for app_id in PROJECT_DB_SPECS:
        try:
            init_single_project_db(app_id)
            eng, _, prefix, _ = _resolve_engine(app_id)
            with eng.begin() as conn:
                conn.execute(text(f"DELETE FROM {prefix}ml_records WHERE user_id = :uid"), {"uid": user_id})
                conn.execute(text(f"DELETE FROM {prefix}user_profiles WHERE user_id = :uid"), {"uid": user_id})
        except Exception:
            continue


def provision_user_project_dbs(
    user_id: str,
    email: str,
    full_name: str,
    role: str = "user",
    project_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Auto-provision a user's isolated profile space inside each chosen project database."""
    targets = [p for p in (project_ids or list(PROJECT_DB_SPECS.keys())) if p in PROJECT_DB_SPECS]
    if not targets:
        targets = list(PROJECT_DB_SPECS.keys())

    now = _utcnow_iso()
    provisioned: list[dict[str, Any]] = []

    for app_id in targets:
        t0 = time.perf_counter()
        spec = PROJECT_DB_SPECS[app_id]
        try:
            init_single_project_db(app_id)
            eng, mode, prefix, safe_host = _resolve_engine(app_id)
            with eng.begin() as conn:
                existing = conn.execute(
                    text(f"SELECT user_id FROM {prefix}user_profiles WHERE user_id = :uid"),
                    {"uid": user_id},
                ).first()
                if existing is None:
                    conn.execute(
                        text(
                            f"""
                            INSERT INTO {prefix}user_profiles
                                (user_id, email, full_name, role, project_config_json, provisioned_at, last_synced_at)
                            VALUES
                                (:uid, :email, :full_name, :role, :cfg, :now, :now)
                            """
                        ),
                        {
                            "uid": user_id,
                            "email": email,
                            "full_name": full_name,
                            "role": role,
                            "cfg": spec["default_config"],
                            "now": now,
                        },
                    )
                    action = "created"
                else:
                    conn.execute(
                        text(
                            f"""
                            UPDATE {prefix}user_profiles
                            SET email = :email, full_name = :full_name, role = :role, last_synced_at = :now
                            WHERE user_id = :uid
                            """
                        ),
                        {"uid": user_id, "email": email, "full_name": full_name, "role": role, "now": now},
                    )
                    action = "synced"

            ms = int((time.perf_counter() - t0) * 1000)
            provisioned.append(
                {
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "display_name": spec["display_name"],
                    "db_name": spec["db_name"],
                    "schema": spec["schema"] if prefix else spec["sqlite_file"],
                    "host": safe_host,
                    "mode": mode,
                    "action": action,
                    "latency_ms": ms,
                    "ok": True,
                }
            )
        except Exception as exc:
            provisioned.append(
                {
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "display_name": spec["display_name"],
                    "db_name": spec["db_name"],
                    "ok": False,
                    "error": str(exc)[:160],
                }
            )
    return provisioned


def record_project_ml_call(
    app_id: str,
    user_id: str,
    model_version: str,
    summary_payload: dict[str, Any],
    latency_ms: int,
    cache_hit: bool,
) -> bool:
    """Persist an authenticated user's ML call directly inside that project's isolated DB."""
    if app_id not in PROJECT_DB_SPECS or not user_id:
        return False
    try:
        init_single_project_db(app_id)
        eng, _, prefix, _ = _resolve_engine(app_id)
        with eng.begin() as conn:
            conn.execute(
                text(
                    f"""
                    INSERT INTO {prefix}ml_records
                        (id, user_id, model_version, summary_json, latency_ms, cache_hit, created_at)
                    VALUES
                        (:id, :uid, :mv, :summary, :lat, :ch, :now)
                    """
                ),
                {
                    "id": str(uuid.uuid4()),
                    "uid": user_id,
                    "mv": str(model_version)[:64],
                    "summary": json.dumps(summary_payload, ensure_ascii=False)[:1500],
                    "lat": int(latency_ms),
                    "ch": 1 if cache_hit else 0,
                    "now": _utcnow_iso(),
                },
            )
        return True
    except Exception:
        return False


def get_user_project_db_overview(user_id: str) -> list[dict[str, Any]]:
    out = []
    for app_id, spec in PROJECT_DB_SPECS.items():
        try:
            init_single_project_db(app_id)
            eng, mode, prefix, safe_host = _resolve_engine(app_id)
            with eng.connect() as conn:
                prof = conn.execute(
                    text(
                        f"""
                        SELECT user_id, email, full_name, role, project_config_json, provisioned_at, last_synced_at
                        FROM {prefix}user_profiles
                        WHERE user_id = :uid
                        """
                    ),
                    {"uid": user_id},
                ).mappings().first()

                rec_count = (
                    conn.execute(
                        text(f"SELECT COUNT(*) FROM {prefix}ml_records WHERE user_id = :uid"),
                        {"uid": user_id},
                    ).scalar()
                    or 0
                )
                recent_rows = (
                    conn.execute(
                        text(
                            f"""
                            SELECT id, model_version, latency_ms, cache_hit, created_at
                            FROM {prefix}ml_records
                            WHERE user_id = :uid
                            ORDER BY created_at DESC
                            LIMIT 3
                            """
                        ),
                        {"uid": user_id},
                    )
                    .mappings()
                    .all()
                )

            location = (
                f"Dedicated PostgreSQL ({safe_host})"
                if mode == "dedicated_postgres"
                else f"PostgreSQL schema {spec['schema']}.*"
                if mode == "isolated_pg_schema"
                else f"SQLite file data/{spec['sqlite_file']}"
            )
            out.append(
                {
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "display_name": spec["display_name"],
                    "db_name": spec["db_name"],
                    "host": safe_host,
                    "isolated_from_auth": safe_host != AUTH_DB_HOST,
                    "location": location,
                    "mode": mode,
                    "provisioned": prof is not None,
                    "provisioned_at": prof["provisioned_at"] if prof else None,
                    "last_synced_at": prof["last_synced_at"] if prof else None,
                    "record_count": int(rec_count),
                    "recent_records": [dict(r) for r in recent_rows],
                }
            )
        except Exception as exc:
            out.append(
                {
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "display_name": spec["display_name"],
                    "db_name": spec["db_name"],
                    "provisioned": False,
                    "record_count": 0,
                    "error": str(exc)[:140],
                }
            )
    return out


def get_all_project_db_statuses() -> list[dict[str, Any]]:
    statuses = []
    for app_id, spec in PROJECT_DB_SPECS.items():
        try:
            init_single_project_db(app_id)
            eng, mode, prefix, safe_host = _resolve_engine(app_id)
            with eng.connect() as conn:
                u_cnt = conn.execute(text(f"SELECT COUNT(*) FROM {prefix}user_profiles")).scalar() or 0
                r_cnt = conn.execute(text(f"SELECT COUNT(*) FROM {prefix}ml_records")).scalar() or 0
            engine_label = (
                "Dedicated PostgreSQL (Server riêng)"
                if mode == "dedicated_postgres"
                else "PostgreSQL (Isolated Schema)"
                if mode == "isolated_pg_schema"
                else f"Separate SQLite ({spec['sqlite_file']})"
            )
            is_isolated = safe_host != AUTH_DB_HOST
            statuses.append(
                {
                    "module_id": f"{spec['db_name']}_db",
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "name": spec["display_name"],
                    "engine": engine_label,
                    "schema": spec["schema"] if prefix else spec["sqlite_file"],
                    "host": safe_host,
                    "mode": mode,
                    "connected": True,
                    "tables": [f"{prefix}user_profiles", f"{prefix}ml_records"],
                    "bound_apis": [spec["bound_api"]],
                    "metrics": {
                        "host": safe_host,
                        "isolation": "100% Độc lập khỏi auth_db" if is_isolated else "Cảnh báo: trùng auth_db",
                        "provisioned_users": int(u_cnt),
                        "ml_records": int(r_cnt),
                    },
                    "note": (
                        f"CSDL độc lập hoàn toàn (biến {spec['env_var']}), không chứa mật khẩu đăng nhập CoreAuth."
                        if mode == "dedicated_postgres"
                        else f"Tách riêng tệp vật lý {spec['sqlite_file']} (không nằm chung với coreauth_local.db)."
                    ),
                }
            )
        except Exception as exc:
            statuses.append(
                {
                    "module_id": f"{spec['db_name']}_db",
                    "app_id": app_id,
                    "project_code": spec["project_code"],
                    "name": spec["display_name"],
                    "engine": "Strict Isolation (Chờ gắn URL riêng)",
                    "schema": spec["schema"],
                    "connected": False,
                    "tables": [],
                    "bound_apis": [spec["bound_api"]],
                    "metrics": {"strict_mode": "ON", "required_env": spec["env_var"]},
                    "note": str(exc)[:180],
                }
            )
    return statuses


def get_project_db_user_directory(limit_per_project: int = 30) -> list[dict[str, Any]]:
    """Read registered accounts directly from each project's dedicated Neon/SQLite DB (DA1 -> DA4)."""
    rows_out: list[dict[str, Any]] = []
    for app_id, spec in PROJECT_DB_SPECS.items():
        try:
            init_single_project_db(app_id)
            eng, mode, prefix, safe_host = _resolve_engine(app_id)
            with eng.connect() as conn:
                users = (
                    conn.execute(
                        text(
                            f"""
                            SELECT user_id, email, full_name, role, provisioned_at, last_synced_at
                            FROM {prefix}user_profiles
                            ORDER BY last_synced_at DESC
                            LIMIT :lim
                            """
                        ),
                        {"lim": limit_per_project},
                    )
                    .mappings()
                    .all()
                )
            for u in users:
                rows_out.append(
                    {
                        "app_id": app_id,
                        "project_code": spec["project_code"],
                        "db_name": spec["db_name"],
                        "host": safe_host,
                        "mode": mode,
                        "user_id": u["user_id"],
                        "email": u["email"],
                        "full_name": u["full_name"],
                        "role": u["role"],
                        "provisioned_at": u["provisioned_at"],
                        "last_synced_at": u["last_synced_at"],
                    }
                )
        except Exception:
            continue
    rows_out.sort(key=lambda r: str(r.get("last_synced_at") or ""), reverse=True)
    return rows_out
