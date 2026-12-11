"""
Base Modular ML Adapter with:
- Feature-Hash LRU+TTL Cache (sub-millisecond repeated inference)
- Single-Flight Request Coalescing (deduplicates concurrent identical calls)
- Circuit Breaker (protects Central Hub from slow/sleeping downstream ML services)
- Zero DB connection held during upstream ML HTTP I/O
"""

import hashlib
import json
import ssl
import threading
import time
import urllib.error
import urllib.request
from collections import OrderedDict
from typing import Any

from app.telemetry import enqueue_audit_event

USER_AGENT = "CoreAuthAI-MLGateway/2.0"


def _build_ssl() -> ssl.SSLContext:
    for mod_name in ("certifi", "pip._vendor.certifi"):
        try:
            mod = __import__(mod_name, fromlist=["where"])
            if mod.where():
                return ssl.create_default_context(cafile=mod.where())
        except Exception:
            continue
    return ssl.create_default_context()


_SSL_CTX = _build_ssl()


class CircuitBreaker:
    def __init__(self, fail_threshold: int = 3, recovery_seconds: float = 25.0):
        self.fail_threshold = fail_threshold
        self.recovery_seconds = recovery_seconds
        self._lock = threading.Lock()
        self._failures = 0
        self._opened_at = 0.0

    def state(self) -> str:
        with self._lock:
            if self._failures < self.fail_threshold:
                return "CLOSED"
            if (time.time() - self._opened_at) >= self.recovery_seconds:
                return "HALF_OPEN"
            return "OPEN"

    def allow_request(self) -> tuple[bool, float]:
        with self._lock:
            if self._failures < self.fail_threshold:
                return True, 0.0
            elapsed = time.time() - self._opened_at
            if elapsed >= self.recovery_seconds:
                return True, 0.0
            return False, round(self.recovery_seconds - elapsed, 1)

    def record_success(self) -> None:
        with self._lock:
            self._failures = 0
            self._opened_at = 0.0

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self.fail_threshold:
                self._opened_at = time.time()


class BaseMLModule:
    module_id: str = "base"
    project_code: str = "DA0"
    display_name: str = "Base ML Module"
    model_name: str = "ML Model"
    model_version: str = "1.0.0"
    algorithm_summary: str = ""
    training_pipeline: str = ""
    db_dependency: str = "Độc lập (Stateless Model Artifact)"
    base_url: str = ""
    cache_ttl_seconds: int = 180
    cache_max_size: int = 128

    def __init__(self) -> None:
        self._cache_lock = threading.Lock()
        self._cache: OrderedDict[str, tuple[float, dict]] = OrderedDict()
        self._inflight_lock = threading.Lock()
        self._inflight: dict[str, dict] = {}
        self.breaker = CircuitBreaker(fail_threshold=3, recovery_seconds=25.0)
        self._stats_lock = threading.Lock()
        self.stats = {
            "total_calls": 0,
            "cache_hits": 0,
            "coalesced_hits": 0,
            "errors": 0,
            "last_latency_ms": 0,
        }

    def sample_presets(self) -> list[dict]:
        return []

    def _normalize_for_hash(self, obj: Any) -> Any:
        if isinstance(obj, float):
            return round(obj, 4)
        if isinstance(obj, dict):
            return {str(k): self._normalize_for_hash(v) for k, v in sorted(obj.items())}
        if isinstance(obj, list):
            return [self._normalize_for_hash(x) for x in obj]
        return obj

    def _cache_key(self, payload: dict) -> str:
        norm = self._normalize_for_hash(payload)
        raw = json.dumps(norm, sort_keys=True, ensure_ascii=False).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()

    def _http_json(
        self,
        url: str,
        *,
        method: str = "GET",
        body: dict | None = None,
        timeout: float = 20.0,
    ) -> tuple[int, dict]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        if data is not None:
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
                raw = resp.read().decode("utf-8")
                return resp.status, json.loads(raw) if raw else {}
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw)
            except Exception:
                parsed = {"detail": raw[:300] or f"Upstream HTTP {e.code}"}
            return e.code, parsed

    def execute_upstream(self, payload: dict) -> tuple[int, dict]:
        raise NotImplementedError

    def invoke(self, payload: dict, *, user_id: str | None = None, bypass_cache: bool = False) -> dict:
        t0 = time.perf_counter()
        key = self._cache_key(payload)
        now = time.time()

        # 1. Layer 1: Feature-Hash LRU+TTL Cache (~0.5 - 1 ms)
        if not bypass_cache:
            with self._cache_lock:
                hit = self._cache.get(key)
                if hit and now < hit[0]:
                    self._cache.move_to_end(key)
                    ms = max(1, int((time.perf_counter() - t0) * 1000))
                    with self._stats_lock:
                        self.stats["total_calls"] += 1
                        self.stats["cache_hits"] += 1
                        self.stats["last_latency_ms"] = ms
                    enqueue_audit_event(
                        app_id=self.module_id,
                        event_type="gateway_predict",
                        user_id=user_id,
                        model_version=self.model_version,
                        latency_ms=ms,
                        cache_hit=True,
                        status_code=200,
                    )
                    return {
                        "ok": True,
                        "module_id": self.module_id,
                        "model_name": self.model_name,
                        "model_version": self.model_version,
                        "cache_hit": True,
                        "coalesced": False,
                        "circuit_state": self.breaker.state(),
                        "latency_ms": ms,
                        "db_connections_held": 0,
                        "data": hit[1],
                    }

        # 2. Layer 2: Circuit Breaker fast-fail guard
        allowed, retry_after = self.breaker.allow_request()
        if not allowed:
            return {
                "ok": False,
                "module_id": self.module_id,
                "model_name": self.model_name,
                "model_version": self.model_version,
                "cache_hit": False,
                "coalesced": False,
                "circuit_state": "OPEN",
                "latency_ms": int((time.perf_counter() - t0) * 1000),
                "db_connections_held": 0,
                "error": f"Circuit Breaker dang mo de bao ve Hub. Thu lai sau {retry_after}s hoac bam Danh thuc Pre-Wake.",
            }

        # 3. Layer 3: Single-Flight Request Coalescing (deduplicate concurrent identical calls)
        leader = False
        with self._inflight_lock:
            slot = self._inflight.get(key)
            if slot is None:
                slot = {"event": threading.Event(), "result": None, "error": None, "status": 200}
                self._inflight[key] = slot
                leader = True

        if not leader:
            slot["event"].wait(timeout=22.0)
            ms = max(1, int((time.perf_counter() - t0) * 1000))
            with self._stats_lock:
                self.stats["total_calls"] += 1
                self.stats["coalesced_hits"] += 1
                self.stats["last_latency_ms"] = ms
            if slot["error"]:
                return {
                    "ok": False,
                    "module_id": self.module_id,
                    "cache_hit": False,
                    "coalesced": True,
                    "circuit_state": self.breaker.state(),
                    "latency_ms": ms,
                    "db_connections_held": 0,
                    "error": slot["error"],
                }
            return {
                "ok": True,
                "module_id": self.module_id,
                "model_name": self.model_name,
                "model_version": self.model_version,
                "cache_hit": False,
                "coalesced": True,
                "circuit_state": self.breaker.state(),
                "latency_ms": ms,
                "db_connections_held": 0,
                "data": slot["result"],
            }

        # Leader executes real upstream call (with zero DB connections held)
        try:
            status_code, data = self.execute_upstream(payload)
            ms = max(1, int((time.perf_counter() - t0) * 1000))
            if 200 <= status_code < 300:
                self.breaker.record_success()
                with self._cache_lock:
                    self._cache[key] = (time.time() + self.cache_ttl_seconds, data)
                    self._cache.move_to_end(key)
                    while len(self._cache) > self.cache_max_size:
                        self._cache.popitem(last=False)
                with self._stats_lock:
                    self.stats["total_calls"] += 1
                    self.stats["last_latency_ms"] = ms
                slot["result"] = data
                slot["status"] = status_code
                enqueue_audit_event(
                    app_id=self.module_id,
                    event_type="gateway_predict",
                    user_id=user_id,
                    model_version=self.model_version,
                    latency_ms=ms,
                    cache_hit=False,
                    status_code=status_code,
                )
                return {
                    "ok": True,
                    "module_id": self.module_id,
                    "model_name": self.model_name,
                    "model_version": self.model_version,
                    "cache_hit": False,
                    "coalesced": False,
                    "circuit_state": self.breaker.state(),
                    "latency_ms": ms,
                    "db_connections_held": 0,
                    "data": data,
                }

            self.breaker.record_failure()
            err_msg = str(data.get("detail") if isinstance(data, dict) else data)
            slot["error"] = f"Upstream HTTP {status_code}: {err_msg}"
            with self._stats_lock:
                self.stats["total_calls"] += 1
                self.stats["errors"] += 1
                self.stats["last_latency_ms"] = ms
            enqueue_audit_event(
                app_id=self.module_id,
                event_type="gateway_error",
                user_id=user_id,
                model_version=self.model_version,
                latency_ms=ms,
                cache_hit=False,
                status_code=status_code,
            )
            return {
                "ok": False,
                "module_id": self.module_id,
                "model_name": self.model_name,
                "model_version": self.model_version,
                "cache_hit": False,
                "coalesced": False,
                "circuit_state": self.breaker.state(),
                "latency_ms": ms,
                "db_connections_held": 0,
                "error": slot["error"],
            }
        except Exception as exc:
            ms = max(1, int((time.perf_counter() - t0) * 1000))
            self.breaker.record_failure()
            slot["error"] = f"Dich vu {self.display_name} dang khoi dong nguoi hoac tam gian doan ({type(exc).__name__}). Hay bam Danh thuc Pre-Wake va thu lai."
            with self._stats_lock:
                self.stats["total_calls"] += 1
                self.stats["errors"] += 1
                self.stats["last_latency_ms"] = ms
            return {
                "ok": False,
                "module_id": self.module_id,
                "model_name": self.model_name,
                "model_version": self.model_version,
                "cache_hit": False,
                "coalesced": False,
                "circuit_state": self.breaker.state(),
                "latency_ms": ms,
                "db_connections_held": 0,
                "error": slot["error"],
            }
        finally:
            slot["event"].set()
            with self._inflight_lock:
                self._inflight.pop(key, None)

    def describe(self) -> dict:
        with self._stats_lock:
            st = dict(self.stats)
        with self._cache_lock:
            cached_items = len(self._cache)
        hit_pct = round((st["cache_hits"] / st["total_calls"]) * 100, 1) if st["total_calls"] else 0.0
        return {
            "module_id": self.module_id,
            "project_code": self.project_code,
            "display_name": self.display_name,
            "model_name": self.model_name,
            "model_version": self.model_version,
            "algorithm_summary": self.algorithm_summary,
            "training_pipeline": self.training_pipeline,
            "db_dependency": self.db_dependency,
            "base_url": self.base_url,
            "docs_url": f"{self.base_url}/docs",
            "circuit_state": self.breaker.state(),
            "cache_entries": cached_items,
            "cache_ttl_seconds": self.cache_ttl_seconds,
            "cache_hit_pct": hit_pct,
            "stats": st,
            "presets": self.sample_presets(),
        }
