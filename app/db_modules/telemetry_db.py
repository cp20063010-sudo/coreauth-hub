"""Independent Database Module 2: Telemetry, Cross-Project Prefs & Portfolio Profile."""

from sqlalchemy import func, select

from app.database import IS_SQLITE, SessionLocal
from app.models import HubProfile, InferenceAuditLog, UserProjectPref
from app.telemetry import get_buffer_depth


def get_telemetry_db_status() -> dict:
    with SessionLocal() as db:
        logs = db.execute(select(func.count(InferenceAuditLog.id))).scalar() or 0
        avg_ms = db.execute(select(func.avg(InferenceAuditLog.latency_ms))).scalar() or 0.0
        prefs = db.execute(select(func.count(UserProjectPref.app_id))).scalar() or 0
        has_profile = db.get(HubProfile, "default") is not None

    return {
        "module_id": "telemetry_db",
        "name": "Telemetry, Prefs & Portfolio DB Module",
        "schema": "sqlite_local" if IS_SQLITE else "auth",
        "engine": "Batched Async Writer (5s / 20 rows)",
        "connected": True,
        "bound_apis": ["ML Gateway", "Admin Analytics", "Cross-Project Sync", "About Me"],
        "tables": ["inference_audit_logs", "user_project_prefs", "hub_profile"],
        "metrics": {
            "audit_events": int(logs),
            "avg_latency_ms": round(float(avg_ms), 1),
            "synced_prefs": int(prefs),
            "ram_buffer_pending": get_buffer_depth(),
            "profile_ready": has_profile,
        },
    }
