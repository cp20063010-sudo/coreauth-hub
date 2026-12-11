import ssl
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

USER_AGENT = "CoreAuthAI-PreWake/1.0"
FRESH_TTL_SECONDS = 75
PING_TIMEOUT_SECONDS = 18.0


def _build_ssl_context() -> ssl.SSLContext:
    for mod_name in ("certifi", "pip._vendor.certifi"):
        try:
            mod = __import__(mod_name, fromlist=["where"])
            cafile = mod.where()
            if cafile:
                return ssl.create_default_context(cafile=cafile)
        except Exception:
            continue
    return ssl.create_default_context()


_SSL_CTX = _build_ssl_context()
_EXECUTOR = ThreadPoolExecutor(max_workers=4, thread_name_prefix="prewake")
_STATUS_LOCK = threading.Lock()
_STATUS_MAP: dict[str, dict] = {}


def _probe_url(url: str, timeout: float = PING_TIMEOUT_SECONDS) -> tuple[bool, int, int]:
    t0 = time.perf_counter()
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            ms = int((time.perf_counter() - t0) * 1000)
            return True, resp.status, ms
    except urllib.error.HTTPError as e:
        ms = int((time.perf_counter() - t0) * 1000)
        # 401/403/404/405 still proves the Render container is awake and serving HTTP
        awake = e.code < 500
        return awake, e.code, ms
    except Exception:
        ms = int((time.perf_counter() - t0) * 1000)
        return False, 0, ms


def _wake_single_app(app_dict: dict) -> None:
    app_id = app_dict["app_id"]
    health_url = app_dict["health_url"]
    base_url = app_dict["base_url"]

    awake, code, ms = _probe_url(health_url)
    if not awake and base_url and base_url != health_url:
        awake, code, ms = _probe_url(base_url)

    now = time.time()
    with _STATUS_LOCK:
        _STATUS_MAP[app_id] = {
            "app_id": app_id,
            "status": "warm" if awake else "sleeping",
            "http_code": code,
            "latency_ms": ms,
            "checked_at": int(now),
            "in_flight": False,
        }


def trigger_prewake(apps: list[dict], force: bool = False) -> list[dict]:
    now = time.time()
    to_dispatch = []
    with _STATUS_LOCK:
        for app_dict in apps:
            app_id = app_dict["app_id"]
            cur = _STATUS_MAP.get(app_id)
            if cur and cur.get("in_flight"):
                continue
            if not force and cur and cur.get("status") == "warm" and (now - cur.get("checked_at", 0)) < FRESH_TTL_SECONDS:
                continue
            _STATUS_MAP[app_id] = {
                "app_id": app_id,
                "status": "waking",
                "http_code": cur.get("http_code", 0) if cur else 0,
                "latency_ms": cur.get("latency_ms", 0) if cur else 0,
                "checked_at": int(now),
                "in_flight": True,
            }
            to_dispatch.append(dict(app_dict))

    for item in to_dispatch:
        _EXECUTOR.submit(_wake_single_app, item)

    return get_statuses([a["app_id"] for a in apps])


def get_statuses(app_ids: list[str]) -> list[dict]:
    with _STATUS_LOCK:
        out = []
        for app_id in app_ids:
            cur = _STATUS_MAP.get(app_id)
            if cur:
                out.append(dict(cur))
            else:
                out.append(
                    {
                        "app_id": app_id,
                        "status": "unknown",
                        "http_code": 0,
                        "latency_ms": 0,
                        "checked_at": 0,
                        "in_flight": False,
                    }
                )
        return out
