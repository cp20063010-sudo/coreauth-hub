"""
CoreAuth AI — Drop-in Stateless RS256 JWKS Guard & ML Optimization SDK
Copy this single file into any downstream FastAPI ML project (Projects 1-4):
    from coreauth_guard import attach_coreauth, require_user, optional_user, ml_predict_cached
"""

import asyncio
import hashlib
import json
import os
import ssl
import threading
import time
import urllib.request
from collections import OrderedDict
from typing import Any, Callable

import jwt
from fastapi import Cookie, FastAPI, HTTPException, Query, Request
from fastapi.responses import RedirectResponse

ACCESS_COOKIE_NAME = "coreauth_app_access"
JWKS_CACHE_TTL = 21600  # 6 hours in RAM -> 0ms DB/HTTP auth on every ML prediction


def _ssl_ctx() -> ssl.SSLContext:
    for mod_name in ("certifi", "pip._vendor.certifi"):
        try:
            mod = __import__(mod_name, fromlist=["where"])
            if mod.where():
                return ssl.create_default_context(cafile=mod.where())
        except Exception:
            continue
    return ssl.create_default_context()


_SSL = _ssl_ctx()


class CoreAuthClient:
    def __init__(
        self,
        hub_url: str | None = None,
        app_id: str | None = None,
        app_secret: str | None = None,
    ):
        self.hub_url = (hub_url or os.getenv("COREAUTH_HUB_URL", "https://coreauth-hub.onrender.com")).rstrip("/")
        self.app_id = app_id or os.getenv("COREAUTH_APP_ID", "moviematch")
        self.app_secret = app_secret or os.getenv("COREAUTH_APP_SECRET", "")
        self._lock = threading.Lock()
        self._keys_by_kid: dict[str, Any] = {}
        self._jwks_ts = 0.0

    def _refresh_jwks(self, force: bool = False) -> dict[str, Any]:
        now = time.time()
        with self._lock:
            if not force and self._keys_by_kid and (now - self._jwks_ts) < JWKS_CACHE_TTL:
                return self._keys_by_kid

        req = urllib.request.Request(
            f"{self.hub_url}/.well-known/jwks.json",
            headers={"Accept": "application/json", "User-Agent": f"CoreAuthGuard/{self.app_id}"},
        )
        with urllib.request.urlopen(req, timeout=8.0, context=_SSL) as resp:
            doc = json.loads(resp.read().decode("utf-8"))

        parsed = {}
        for jwk_item in doc.get("keys") or []:
            kid = jwk_item.get("kid")
            if kid:
                parsed[kid] = jwt.algorithms.RSAAlgorithm.from_jwk(json.dumps(jwk_item))

        with self._lock:
            self._keys_by_kid = parsed
            self._jwks_ts = now
            return self._keys_by_kid

    def verify_jwt_stateless(self, token: str) -> dict | None:
        if not token:
            return None
        try:
            header = jwt.get_unverified_header(token)
            kid = header.get("kid")
            keys = self._refresh_jwks(force=False)
            pub = keys.get(kid) if kid else None
            if pub is None:
                keys = self._refresh_jwks(force=True)
                pub = keys.get(kid) if kid else None
            if pub is None:
                return None
            return jwt.decode(token, pub, algorithms=["RS256"], options={"verify_aud": False})
        except Exception:
            return None

    def exchange_ticket(self, ticket: str) -> dict:
        payload = json.dumps(
            {"ticket": ticket, "app_id": self.app_id, "client_secret": self.app_secret}
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.hub_url}/api/sso/exchange",
            data=payload,
            method="POST",
            headers={"Content-Type": "application/json", "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=10.0, context=_SSL) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def report_telemetry_async(self, *, user_id: str | None, model_version: str, latency_ms: int, cache_hit: bool, status_code: int = 200) -> None:
        if not self.app_secret:
            return

        def _send():
            try:
                body = json.dumps(
                    {
                        "app_id": self.app_id,
                        "client_secret": self.app_secret,
                        "user_id": user_id,
                        "model_version": model_version,
                        "latency_ms": latency_ms,
                        "cache_hit": cache_hit,
                        "status_code": status_code,
                    }
                ).encode("utf-8")
                req = urllib.request.Request(
                    f"{self.hub_url}/api/telemetry/log",
                    data=body,
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                urllib.request.urlopen(req, timeout=3.0, context=_SSL).read()
            except Exception:
                pass

        threading.Thread(target=_send, daemon=True).start()


_DEFAULT_CLIENT = CoreAuthClient()


def _extract_token(request: Request, cookie_token: str | None) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return cookie_token


def optional_user(
    request: Request,
    coreauth_app_access: str | None = Cookie(default=None),
) -> dict | None:
    tok = _extract_token(request, coreauth_app_access)
    return _DEFAULT_CLIENT.verify_jwt_stateless(tok) if tok else None


def require_user(
    request: Request,
    coreauth_app_access: str | None = Cookie(default=None),
) -> dict:
    user = optional_user(request, coreauth_app_access)
    if not user:
        raise HTTPException(
            status_code=401,
            detail=f"Vui long dang nhap qua CoreAuth AI: {_DEFAULT_CLIENT.hub_url}/login",
        )
    return user


def attach_coreauth(
    app: FastAPI,
    *,
    hub_url: str | None = None,
    app_id: str | None = None,
    app_secret: str | None = None,
    post_login_redirect: str = "/",
) -> CoreAuthClient:
    global _DEFAULT_CLIENT
    client = CoreAuthClient(hub_url=hub_url, app_id=app_id, app_secret=app_secret)
    _DEFAULT_CLIENT = client

    @app.get("/auth/callback", include_in_schema=False)
    def coreauth_callback(request: Request, ticket: str = Query(min_length=10)):
        try:
            data = client.exchange_ticket(ticket)
        except Exception as exc:
            raise HTTPException(status_code=401, detail=f"SSO ticket khong hop le hoac da het han: {exc}") from exc

        resp = RedirectResponse(url=post_login_redirect, status_code=302)
        is_https = request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"
        resp.set_cookie(
            key=ACCESS_COOKIE_NAME,
            value=data["access_token"],
            httponly=True,
            secure=is_https,
            samesite="lax",
            max_age=int(data.get("expires_in", 900)),
            path="/",
        )
        return resp

    @app.get("/auth/me", tags=["Auth"])
    def coreauth_me(request: Request, coreauth_app_access: str | None = Cookie(default=None)):
        claims = optional_user(request, coreauth_app_access)
        return {"authenticated": bool(claims), "user": claims, "hub_url": client.hub_url}

    @app.post("/auth/logout", tags=["Auth"])
    def coreauth_logout():
        resp = RedirectResponse(url=f"{client.hub_url}/login", status_code=302)
        resp.delete_cookie(ACCESS_COOKIE_NAME, path="/")
        return resp

    return client


# Bounded TTL LRU cache + async threadpool offload for CPU-bound ML inference
_ML_CACHE: OrderedDict[str, tuple[float, Any]] = OrderedDict()
_ML_CACHE_LOCK = threading.Lock()


async def ml_predict_cached(
    cache_key_obj: Any,
    predict_fn: Callable[[], Any],
    *,
    ttl_seconds: int = 300,
    max_entries: int = 512,
    model_version: str = "v1",
    user_id: str | None = None,
) -> tuple[Any, bool, int]:
    t0 = time.perf_counter()
    digest = hashlib.sha256(json.dumps(cache_key_obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()
    now = time.time()

    with _ML_CACHE_LOCK:
        hit = _ML_CACHE.get(digest)
        if hit and now < hit[0]:
            _ML_CACHE.move_to_end(digest)
            ms = int((time.perf_counter() - t0) * 1000)
            _DEFAULT_CLIENT.report_telemetry_async(
                user_id=user_id, model_version=model_version, latency_ms=ms, cache_hit=True
            )
            return hit[1], True, ms

    # Offload CPU-heavy sklearn/numpy inference off Uvicorn's async event loop!
    result = await asyncio.to_thread(predict_fn)
    ms = int((time.perf_counter() - t0) * 1000)

    with _ML_CACHE_LOCK:
        _ML_CACHE[digest] = (now + ttl_seconds, result)
        _ML_CACHE.move_to_end(digest)
        while len(_ML_CACHE) > max_entries:
            _ML_CACHE.popitem(last=False)

    _DEFAULT_CLIENT.report_telemetry_async(
        user_id=user_id, model_version=model_version, latency_ms=ms, cache_hit=False
    )
    return result, False, ms
