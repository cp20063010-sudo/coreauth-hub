import threading
import time

from app.database import SessionLocal
from app.models import InferenceAuditLog

FLUSH_INTERVAL_SECONDS = 5.0
FLUSH_BATCH_SIZE = 20

_BUF_LOCK = threading.Lock()
_BUFFER: list[dict] = []
_STOP_EVENT = threading.Event()
_WORKER: threading.Thread | None = None


def get_buffer_depth() -> int:
    with _BUF_LOCK:
        return len(_BUFFER)


def enqueue_audit_event(
    *,
    app_id: str,
    event_type: str = "ml_predict",
    user_id: str | None = None,
    model_version: str = "v1",
    latency_ms: int = 0,
    cache_hit: bool = False,
    status_code: int = 200,
) -> None:
    should_flush = False
    with _BUF_LOCK:
        _BUFFER.append(
            {
                "user_id": user_id,
                "app_id": app_id[:48],
                "event_type": event_type[:32],
                "model_version": model_version[:64],
                "latency_ms": max(0, int(latency_ms)),
                "cache_hit": bool(cache_hit),
                "status_code": int(status_code),
            }
        )
        if len(_BUFFER) >= FLUSH_BATCH_SIZE:
            should_flush = True

    if should_flush:
        threading.Thread(target=flush_buffer, daemon=True).start()


def flush_buffer() -> int:
    with _BUF_LOCK:
        if not _BUFFER:
            return 0
        batch = list(_BUFFER)
        _BUFFER.clear()

    try:
        with SessionLocal() as db:
            db.add_all([InferenceAuditLog(**item) for item in batch])
            db.commit()
        return len(batch)
    except Exception:
        return 0


def _loop() -> None:
    while not _STOP_EVENT.wait(FLUSH_INTERVAL_SECONDS):
        flush_buffer()


def start_telemetry_worker() -> None:
    global _WORKER
    if _WORKER is not None and _WORKER.is_alive():
        return
    _STOP_EVENT.clear()
    _WORKER = threading.Thread(target=_loop, name="telemetry-flusher", daemon=True)
    _WORKER.start()


def stop_telemetry_worker() -> None:
    _STOP_EVENT.set()
    flush_buffer()
