"""Independent Database Module 1: Identity & Centralized SSO Store (auth schema)."""

from sqlalchemy import func, select

from app.database import AUTH_DB_HOST, IS_SQLITE, SessionLocal
from app.models import OAuthApp, RefreshSession, SigningKey, User, utcnow


def get_auth_db_status() -> dict:
    with SessionLocal() as db:
        users = db.execute(select(func.count(User.id))).scalar() or 0
        active_sessions = (
            db.execute(
                select(func.count(RefreshSession.id)).where(
                    RefreshSession.revoked_at.is_(None),
                    RefreshSession.expires_at > utcnow(),
                )
            ).scalar()
            or 0
        )
        apps = db.execute(select(func.count(OAuthApp.app_id))).scalar() or 0
        keys = db.execute(select(func.count(SigningKey.kid))).scalar() or 0

    return {
        "module_id": "auth_db",
        "name": "Identity & SSO Database Module (Chỉ lưu Đăng nhập)",
        "schema": "sqlite_local" if IS_SQLITE else "auth",
        "engine": "SQLite (Local Dev)" if IS_SQLITE else "PostgreSQL (Dedicated SSO Auth Schema)",
        "connected": True,
        "bound_apis": ["CoreAuth SSO", "DA1 Iris", "DA2 Cancer SVM", "DA3 AQI", "DA4 MovieMatch"],
        "tables": ["users", "refresh_sessions", "oauth_apps", "sso_tickets", "signing_keys"],
        "metrics": {
            "host": AUTH_DB_HOST,
            "users": int(users),
            "active_sessions": int(active_sessions),
            "registered_apps": int(apps),
            "rsa_keys": int(keys),
        },
        "note": "CSDL đăng nhập trung tâm SSO — hoàn toàn tách biệt với 4 máy chủ CSDL nghiệp vụ DA1 → DA4.",
    }
