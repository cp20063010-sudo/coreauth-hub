import asyncio
import json
import os
import re
import secrets
import smtplib
import threading
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path

from fastapi import Cookie, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db, init_db
from app.db_modules.auth_db import get_auth_db_status
from app.db_modules.moviematch_db import get_moviematch_db_status
from app.db_modules.project_dbs import (
    delete_user_from_project_dbs,
    get_all_project_db_statuses,
    get_user_project_db_overview,
    init_all_project_dbs,
    provision_user_project_dbs,
    record_project_ml_call,
)
from app.db_modules.telemetry_db import get_telemetry_db_status
from app.ml_modules.registry import get_gateway_summary, get_ml_module, list_ml_modules
from app.models import (
    HubProfile,
    InferenceAuditLog,
    OAuthApp,
    PasswordResetToken,
    RefreshSession,
    SsoTicket,
    User,
    UserProjectPref,
    utcnow,
)
from app.prewake import get_statuses, trigger_prewake
from app.security import (
    ACCESS_TOKEN_TTL_SECONDS,
    REFRESH_TOKEN_TTL_DAYS,
    ROLE_RANK,
    ROLE_RPM,
    SSO_TICKET_TTL_SECONDS,
    check_login_rate_limit,
    clear_login_failures,
    constant_time_equals,
    create_access_token,
    ensure_signing_keys,
    generate_opaque_token,
    get_issuer,
    get_jwks_document,
    has_required_role,
    hash_opaque_token,
    hash_password,
    record_login_failure,
    refresh_expiry,
    ticket_expiry,
    verify_access_token,
    verify_password,
)
from app.seed import seed_initial_data
from app.telemetry import enqueue_audit_event, start_telemetry_worker, stop_telemetry_worker

BASE_DIR = Path(__file__).resolve().parent
ACCESS_COOKIE = "coreauth_access"
REFRESH_COOKIE = "coreauth_refresh"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

_GW_RATE_LOCK = threading.Lock()
_GW_RATE_BUCKETS: defaultdict[str, deque[float]] = defaultdict(deque)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    with SessionLocal() as db:
        ensure_signing_keys(db)
        seed_initial_data(db)
        for app_row in db.execute(select(OAuthApp)).scalars().all():
            mod = get_ml_module(app_row.app_id)
            if mod is not None and app_row.base_url:
                mod.base_url = app_row.base_url.rstrip("/")
    init_all_project_dbs()
    start_telemetry_worker()
    try:
        yield
    finally:
        stop_telemetry_worker()


app = FastAPI(
    title="CoreAuth AI · Central ML Portfolio, Modular Gateway & Per-Project DB SSO Hub",
    description=(
        "Ung dung trung tam gioi thieu ban than & 4 du an ML mo-dun hoa (DA1-DA4), "
        "tich hop he thong xac thuc tap trung RS256/JWKS, Quen mat khau OTP, One-Time Cross-Domain SSO, "
        "tu dong khoi tao CSDL doc lap cho tung du an (da1_iris, da2_cancer, da3_aqi, da4_moviematch), "
        "ML Gateway LRU Cache + Coalescing + Circuit Breaker va Smart Pre-Wake."
    ),
    version="2.2.0",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://iris-fastapi-1-zxxi.onrender.com",
        "https://breast-cancer-svm-api-nsqn.onrender.com",
        "https://air-quality-forecast-platform-di2t.onrender.com",
        "https://moviematch-api-ystu.onrender.com",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


# ---------------------------------------------------------------------------
# Pydantic Schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=255)
    password: str = Field(min_length=8, max_length=128)
    selected_projects: list[str] = Field(
        default_factory=lambda: ["iris", "breast-cancer", "air-quality", "moviematch"]
    )


class ProvisionProjectDbsRequest(BaseModel):
    project_ids: list[str] = Field(
        default_factory=lambda: ["iris", "breast-cancer", "air-quality", "moviematch"]
    )


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember: bool = True


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    code: str = Field(min_length=6, max_length=12)
    new_password: str = Field(min_length=8, max_length=128)


class AdminResetPasswordRequest(BaseModel):
    new_password: str = Field(min_length=8, max_length=128)


class SsoExchangeRequest(BaseModel):
    ticket: str = Field(min_length=10, max_length=200)
    app_id: str = Field(min_length=1, max_length=48)
    client_secret: str = Field(min_length=8, max_length=128)


class PrefUpdateRequest(BaseModel):
    payload: dict = Field(default_factory=dict)


class TelemetryLogRequest(BaseModel):
    app_id: str = Field(min_length=1, max_length=48)
    client_secret: str = Field(min_length=8, max_length=128)
    user_id: str | None = None
    event_type: str = Field(default="ml_predict", max_length=32)
    model_version: str = Field(default="v1", max_length=64)
    latency_ms: int = Field(default=0, ge=0, le=120000)
    cache_hit: bool = False
    status_code: int = Field(default=200, ge=100, le=599)


class AppUpdateRequest(BaseModel):
    base_url: str | None = None
    health_url: str | None = None
    sso_enabled: bool | None = None
    required_role: str | None = None


class UserRoleUpdateRequest(BaseModel):
    role: str = Field(pattern="^(user|researcher|admin)$")
    is_active: bool = True


class ProfileUpdateRequest(BaseModel):
    owner_name: str = Field(min_length=2, max_length=120)
    headline: str = Field(min_length=4, max_length=220)
    bio: str = Field(min_length=10, max_length=2000)
    organization: str = Field(default="", max_length=160)
    contact_email: str = Field(default="", max_length=180)
    github_url: str = Field(default="", max_length=240)
    skills_csv: str = Field(default="", max_length=500)


class GatewayInvokeRequest(BaseModel):
    payload: dict = Field(default_factory=dict)
    bypass_cache: bool = False


# ---------------------------------------------------------------------------
# Request, Rate-Limit & Cookie Helpers
# ---------------------------------------------------------------------------


def _is_https(request: Request) -> bool:
    return request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https"


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()[:64]
    return (request.client.host if request.client else "0.0.0.0")[:64]


def _device_label(request: Request) -> str:
    ua = (request.headers.get("user-agent") or "Unknown Browser").strip()
    return ua[:220]


def _check_gateway_rate(identity_key: str, limit_rpm: int) -> bool:
    now = time.time()
    with _GW_RATE_LOCK:
        q = _GW_RATE_BUCKETS[identity_key]
        while q and (now - q[0]) > 60.0:
            q.popleft()
        if len(q) >= limit_rpm:
            return False
        q.append(now)
        return True


def _set_auth_cookies(
    response: Response,
    request: Request,
    access_token: str,
    refresh_token: str | None = None,
    remember: bool = True,
) -> None:
    secure = _is_https(request)
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        max_age=ACCESS_TOKEN_TTL_SECONDS,
        path="/",
    )
    if refresh_token is not None:
        response.set_cookie(
            key=REFRESH_COOKIE,
            value=refresh_token,
            httponly=True,
            secure=secure,
            samesite="lax",
            max_age=(REFRESH_TOKEN_TTL_DAYS * 86400) if remember else 86400,
            path="/",
        )


def _clear_auth_cookies(response: Response) -> None:
    response.delete_cookie(ACCESS_COOKIE, path="/")
    response.delete_cookie(REFRESH_COOKIE, path="/")


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "role": user.role,
        "rpm": ROLE_RPM.get(user.role, 30),
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
        "last_login_at": user.last_login_at.isoformat() if user.last_login_at else None,
    }


def _serialize_profile(prof: HubProfile | None) -> dict:
    if prof is None:
        return {
            "owner_name": "Phạm Cường",
            "headline": "AI / Machine Learning & Full-Stack FastAPI Engineer",
            "bio": "Hệ sinh thái 4 dự án Học máy mô-đun hóa (DA1–DA4) kết nối qua CoreAuth AI.",
            "organization": "AI & Data Science Portfolio",
            "contact_email": "cp20063010@gmail.com",
            "github_url": "https://github.com/cp20063010-sudo",
            "skills": ["Python", "FastAPI", "Scikit-Learn", "PostgreSQL", "RS256 SSO"],
            "skills_csv": "Python,FastAPI,Scikit-Learn,PostgreSQL,RS256 SSO",
        }
    skills = [s.strip() for s in (prof.skills_csv or "").split(",") if s.strip()]
    return {
        "owner_name": prof.owner_name,
        "headline": prof.headline,
        "bio": prof.bio,
        "organization": prof.organization,
        "contact_email": prof.contact_email,
        "github_url": prof.github_url,
        "skills": skills,
        "skills_csv": prof.skills_csv,
        "updated_at": prof.updated_at.isoformat() if prof.updated_at else None,
    }


def _serialize_app(app_obj: OAuthApp, include_secret: bool = False) -> dict:
    data = {
        "app_id": app_obj.app_id,
        "project_label": app_obj.project_label,
        "display_name": app_obj.display_name,
        "description": app_obj.description,
        "model_info": app_obj.model_info,
        "base_url": app_obj.base_url,
        "docs_url": f"{app_obj.base_url}/docs",
        "callback_url": app_obj.callback_url,
        "health_url": app_obj.health_url,
        "required_role": app_obj.required_role,
        "sso_enabled": app_obj.sso_enabled,
        "sort_order": app_obj.sort_order,
    }
    if include_secret:
        data["client_secret"] = app_obj.client_secret
    return data


def _extract_bearer(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return None


def _get_current_claims(
    request: Request,
    db: Session,
    access_cookie: str | None,
) -> dict | None:
    token = _extract_bearer(request) or access_cookie
    if not token:
        return None
    return verify_access_token(db, token)


def _rotate_refresh_session(
    db: Session,
    raw_refresh: str,
    request: Request,
) -> tuple[User, RefreshSession, str, str, dict] | None:
    token_hash = hash_opaque_token(raw_refresh)
    sess = db.execute(
        select(RefreshSession).where(RefreshSession.token_hash == token_hash)
    ).scalar_one_or_none()

    if sess is None:
        return None

    now = utcnow()
    if sess.revoked_at is not None:
        db.execute(
            update(RefreshSession)
            .where(RefreshSession.family_id == sess.family_id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )
        db.commit()
        enqueue_audit_event(
            app_id="coreauth-hub",
            event_type="token_reuse_blocked",
            user_id=sess.user_id,
            status_code=401,
        )
        return None

    exp = _as_utc(sess.expires_at)
    if exp is None or now >= exp:
        sess.revoked_at = now
        db.commit()
        return None

    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        return None

    sess.revoked_at = now
    new_raw = generate_opaque_token(32)
    next_rot = sess.rotation_num + 1
    new_sess = RefreshSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_opaque_token(new_raw),
        family_id=sess.family_id,
        rotation_num=next_rot,
        device_info=_device_label(request),
        ip_address=_client_ip(request),
        expires_at=refresh_expiry(),
    )
    db.add(new_sess)
    db.commit()

    access_jwt, claims = create_access_token(db, user, family_id=new_sess.family_id, rotation_num=next_rot)
    return user, new_sess, access_jwt, new_raw, claims


def require_auth_claims(
    request: Request,
    coreauth_access: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> dict:
    claims = _get_current_claims(request, db, coreauth_access)
    if not claims:
        raise HTTPException(status_code=401, detail="Phien dang nhap da het han. Vui long dang nhap lai.")
    return claims


def require_admin_claims(claims: dict = Depends(require_auth_claims)) -> dict:
    if not has_required_role(str(claims.get("role", "user")), "admin"):
        raise HTTPException(status_code=403, detail="Chuc nang nay chi danh cho Admin.")
    return claims


def _load_apps_light() -> list[dict]:
    with SessionLocal() as db:
        rows = db.execute(select(OAuthApp).order_by(OAuthApp.sort_order.asc())).scalars().all()
        return [_serialize_app(a, include_secret=False) for a in rows]


# ---------------------------------------------------------------------------
# HTML Pages: Public Central Portfolio & AI Hub (/) + Unified SSO Login (/login)
# ---------------------------------------------------------------------------


@app.get("/login", response_class=HTMLResponse, include_in_schema=False)
def login_page(
    request: Request,
    coreauth_access: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    claims = _get_current_claims(request, db, coreauth_access)
    if claims:
        return RedirectResponse(url="/", status_code=302)

    apps = [_serialize_app(a) for a in db.execute(select(OAuthApp).order_by(OAuthApp.sort_order.asc())).scalars().all()]
    demo_email = (os.getenv("ADMIN_EMAIL") or "admin@coreauth.local").strip().lower()
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={
            "apps": apps,
            "demo_email": demo_email,
            "show_demo_hint": os.getenv("HIDE_DEMO_HINT", "").lower() != "1",
        },
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def central_hub_page(
    request: Request,
    coreauth_access: str | None = Cookie(default=None),
    coreauth_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    claims = _get_current_claims(request, db, coreauth_access)
    rotated_cookies = None

    if claims is None and coreauth_refresh:
        rotated = _rotate_refresh_session(db, coreauth_refresh, request)
        if rotated:
            _, _, new_access, new_refresh, claims = rotated
            rotated_cookies = (new_access, new_refresh)

    user_data = None
    if claims is not None:
        user_obj = db.get(User, claims["sub"])
        if user_obj and user_obj.is_active:
            user_data = _serialize_user(user_obj)
        else:
            claims = None

    apps = [_serialize_app(a) for a in db.execute(select(OAuthApp).order_by(OAuthApp.sort_order.asc())).scalars().all()]
    profile = _serialize_profile(db.get(HubProfile, "default"))
    modules = list_ml_modules()

    resp = templates.TemplateResponse(
        request=request,
        name="portal.html",
        context={
            "user": user_data,
            "authenticated": user_data is not None,
            "claims": claims,
            "profile": profile,
            "apps": apps,
            "modules": modules,
            "issuer": get_issuer(),
        },
    )
    if rotated_cookies:
        _set_auth_cookies(resp, request, rotated_cookies[0], rotated_cookies[1], remember=True)
    return resp


# ---------------------------------------------------------------------------
# Public Portfolio Profile & Modular ML Gateway / Architecture APIs
# ---------------------------------------------------------------------------


@app.get("/api/profile", tags=["Portfolio"])
def get_profile_api(db: Session = Depends(get_db)):
    return {"profile": _serialize_profile(db.get(HubProfile, "default"))}


@app.put("/api/profile", tags=["Portfolio"])
def update_profile_api(
    body: ProfileUpdateRequest,
    _admin: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    prof = db.get(HubProfile, "default")
    now = utcnow()
    if prof is None:
        prof = HubProfile(
            id="default",
            owner_name=body.owner_name.strip(),
            headline=body.headline.strip(),
            bio=body.bio.strip(),
            organization=body.organization.strip(),
            contact_email=body.contact_email.strip(),
            github_url=body.github_url.strip(),
            skills_csv=body.skills_csv.strip(),
            updated_at=now,
        )
        db.add(prof)
    else:
        prof.owner_name = body.owner_name.strip()
        prof.headline = body.headline.strip()
        prof.bio = body.bio.strip()
        prof.organization = body.organization.strip()
        prof.contact_email = body.contact_email.strip()
        prof.github_url = body.github_url.strip()
        prof.skills_csv = body.skills_csv.strip()
        prof.updated_at = now
    db.commit()
    return {"ok": True, "profile": _serialize_profile(prof)}


@app.get("/api/modules", tags=["Modular ML Gateway"])
def list_modules_api():
    return {
        "gateway": get_gateway_summary(),
        "modules": list_ml_modules(),
    }


@app.post("/api/gateway/{module_id}/invoke", tags=["Modular ML Gateway"])
async def gateway_invoke_api(
    module_id: str,
    body: GatewayInvokeRequest,
    request: Request,
    coreauth_access: str | None = Cookie(default=None),
):
    mod = get_ml_module(module_id)
    if mod is None:
        raise HTTPException(status_code=404, detail=f"Khong tim thay ML module '{module_id}'.")

    # Verify optional RS256 token cleanly in RAM (<1 ms) and release DB before ML I/O!
    user_id = None
    role = "guest"
    limit_rpm = 20
    token = _extract_bearer(request) or coreauth_access
    if token:
        with SessionLocal() as db:
            claims = verify_access_token(db, token)
        if claims:
            user_id = str(claims.get("sub"))
            role = str(claims.get("role", "user"))
            limit_rpm = int(claims.get("rpm", ROLE_RPM.get(role, 30)))

    rate_key = user_id or f"ip:{_client_ip(request)}"
    if not _check_gateway_rate(rate_key, limit_rpm):
        raise HTTPException(
            status_code=429,
            detail=f"Vuot han muc goi ML Gateway ({limit_rpm} req/phut cho vai tro {role}).",
        )

    # Offload upstream HTTP + LRU cache + single-flight coalescing off async event loop (0 DB conn held!)
    result = await asyncio.to_thread(
        mod.invoke,
        body.payload,
        user_id=user_id,
        bypass_cache=body.bypass_cache,
    )
    if user_id and result.get("ok"):
        summary_obj = {
            "module_id": module_id,
            "http_status": result.get("http_status", 200),
            "cache_hit": bool(result.get("cache_hit")),
            "data_preview": str(result.get("data"))[:240],
        }
        await asyncio.to_thread(
            record_project_ml_call,
            module_id,
            user_id,
            str(result.get("model_version") or mod.model_version),
            summary_obj,
            int(result.get("latency_ms") or 0),
            bool(result.get("cache_hit")),
        )
        result["project_db_logged"] = True
    result["caller_role"] = role
    result["rate_limit_rpm"] = limit_rpm
    return result


@app.get("/api/architecture/live", tags=["Modular ML Gateway"])
def architecture_live_api():
    apps = _load_apps_light()
    prewake_map = {s["app_id"]: s for s in get_statuses([a["app_id"] for a in apps])}
    ml_mods = list_ml_modules()
    for m in ml_mods:
        m["runtime"] = prewake_map.get(m["module_id"])

    db_mods = [
        get_auth_db_status(),
        get_telemetry_db_status(),
        *get_all_project_db_statuses(),
        get_moviematch_db_status(),
    ]
    return {
        "gateway": get_gateway_summary(),
        "ml_modules": ml_mods,
        "db_modules": db_mods,
        "security": {
            "signing_alg": "RS256 (RSA-2048 JWKS)",
            "password_hash": "Argon2id",
            "session_strategy": "Refresh Token Rotation + Family Reuse Detection",
            "cross_domain_sso": "One-Time SHA-256 Ticket (30s TTL) -> First-Party Cookie",
            "per_project_db": "Auto-Provisioned Isolated Schema / Separate DB per Project (DA1-DA4)",
        },
    }


@app.get("/api/project-dbs/public-status", tags=["Per-Project Databases"])
def project_dbs_public_status_api():
    return {"project_dbs": get_all_project_db_statuses()}


@app.get("/api/project-dbs/mine", tags=["Per-Project Databases"])
def project_dbs_mine_api(claims: dict = Depends(require_auth_claims)):
    return {"user_id": claims["sub"], "project_dbs": get_user_project_db_overview(str(claims["sub"]))}


@app.post("/api/project-dbs/provision", tags=["Per-Project Databases"])
def project_dbs_provision_api(
    body: ProvisionProjectDbsRequest,
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    user = db.get(User, claims["sub"])
    if user is None:
        raise HTTPException(status_code=404, detail="Khong tim thay tai khoan.")
    provisioned = provision_user_project_dbs(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        project_ids=body.project_ids,
    )
    return {
        "ok": True,
        "provisioned": provisioned,
        "project_dbs": get_user_project_db_overview(user.id),
    }


# ---------------------------------------------------------------------------
# Standard Discovery & Health Endpoints
# ---------------------------------------------------------------------------


@app.get("/.well-known/jwks.json", tags=["Discovery"])
def jwks_endpoint(db: Session = Depends(get_db)):
    doc = get_jwks_document(db)
    return JSONResponse(
        content=doc,
        headers={"Cache-Control": "public, max-age=3600"},
    )


@app.get("/.well-known/openid-configuration", tags=["Discovery"])
def openid_config():
    iss = get_issuer()
    return {
        "issuer": iss,
        "jwks_uri": f"{iss}/.well-known/jwks.json",
        "authorization_endpoint": f"{iss}/login",
        "token_endpoint": f"{iss}/api/sso/exchange",
        "id_token_signing_alg_values_supported": ["RS256"],
    }


@app.get("/health", include_in_schema=False)
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "coreauth-hub", "version": "2.2.0", "database": "connected"}


# ---------------------------------------------------------------------------
# Authentication APIs (Register + Auto Project DB Provision, Login, Refresh)
# ---------------------------------------------------------------------------


@app.post("/api/auth/register", tags=["Auth"])
def register_api(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Dia chi email khong hop le.")

    existing = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(status_code=409, detail="Email nay da duoc dang ky. Hay chuyen sang tab Dang nhap.")

    user = User(
        id=str(uuid.uuid4()),
        email=email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role="user",
        is_active=True,
        last_login_at=utcnow(),
    )

    family_id = f"fam_{uuid.uuid4().hex[:10]}"
    raw_refresh = generate_opaque_token(32)
    sess = RefreshSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=family_id,
        rotation_num=1,
        device_info=_device_label(request),
        ip_address=_client_ip(request),
        expires_at=refresh_expiry(),
    )
    try:
        db.add(user)
        db.flush()
        db.add(sess)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Email nay da duoc dang ky. Hay chuyen sang tab Dang nhap.",
        )

    # Auto-provision dedicated database/schema space for each selected project (DA1 -> DA4)
    provisioned_dbs = provision_user_project_dbs(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        project_ids=payload.selected_projects,
    )

    access_jwt, claims = create_access_token(db, user, family_id=family_id, rotation_num=1)
    _set_auth_cookies(response, request, access_jwt, raw_refresh, remember=True)
    enqueue_audit_event(app_id="coreauth-hub", event_type="register", user_id=user.id, status_code=201)

    return {
        "ok": True,
        "user": _serialize_user(user),
        "claims": claims,
        "provisioned_dbs": provisioned_dbs,
    }


@app.post("/api/auth/login", tags=["Auth"])
def login_api(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    email = payload.email.strip().lower()
    rate_key = f"{_client_ip(request)}:{email}"
    allowed, retry_after = check_login_rate_limit(rate_key)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Ban thu sai qua nhieu lan. Vui long thu lai sau {retry_after} giay.",
        )

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        record_login_failure(rate_key)
        raise HTTPException(status_code=401, detail="Email hoac mat khau chua chinh xac.")

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Tai khoan nay dang bi tam khoa boi quan tri vien.")

    clear_login_failures(rate_key)
    user.last_login_at = utcnow()

    family_id = f"fam_{uuid.uuid4().hex[:10]}"
    raw_refresh = generate_opaque_token(32)
    sess = RefreshSession(
        id=str(uuid.uuid4()),
        user_id=user.id,
        token_hash=hash_opaque_token(raw_refresh),
        family_id=family_id,
        rotation_num=1,
        device_info=_device_label(request),
        ip_address=_client_ip(request),
        expires_at=refresh_expiry(),
    )
    db.add(sess)
    db.commit()

    # Auto-provision/sync user's isolated profile across all 4 project DBs on SSO login
    provisioned_dbs = provision_user_project_dbs(
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
    )

    access_jwt, claims = create_access_token(db, user, family_id=family_id, rotation_num=1)
    _set_auth_cookies(response, request, access_jwt, raw_refresh, remember=payload.remember)

    ms = int((time.perf_counter() - t0) * 1000)
    enqueue_audit_event(app_id="coreauth-hub", event_type="login", user_id=user.id, latency_ms=ms, status_code=200)

    return {
        "ok": True,
        "latency_ms": ms,
        "user": _serialize_user(user),
        "claims": claims,
        "provisioned_dbs": provisioned_dbs,
    }


@app.post("/api/auth/refresh", tags=["Auth"])
def refresh_api(
    request: Request,
    response: Response,
    coreauth_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if not coreauth_refresh:
        raise HTTPException(status_code=401, detail="Khong tim thay Refresh Session.")

    rotated = _rotate_refresh_session(db, coreauth_refresh, request)
    if rotated is None:
        _clear_auth_cookies(response)
        raise HTTPException(
            status_code=401,
            detail="Refresh token khong hop le hoac da bi thu hoi (Reuse Detection).",
        )

    user, new_sess, access_jwt, new_raw_refresh, claims = rotated
    _set_auth_cookies(response, request, access_jwt, new_raw_refresh, remember=True)
    enqueue_audit_event(app_id="coreauth-hub", event_type="refresh_rotate", user_id=user.id, status_code=200)

    return {
        "ok": True,
        "rotation_num": new_sess.rotation_num,
        "family_id": new_sess.family_id,
        "claims": claims,
    }


@app.post("/api/auth/logout", tags=["Auth"])
def logout_api(
    response: Response,
    coreauth_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    if coreauth_refresh:
        th = hash_opaque_token(coreauth_refresh)
        sess = db.execute(select(RefreshSession).where(RefreshSession.token_hash == th)).scalar_one_or_none()
        if sess:
            db.execute(
                update(RefreshSession)
                .where(RefreshSession.family_id == sess.family_id, RefreshSession.revoked_at.is_(None))
                .values(revoked_at=utcnow())
            )
            db.commit()
    _clear_auth_cookies(response)
    return {"ok": True}


@app.get("/api/auth/me", tags=["Auth"])
def me_api(
    request: Request,
    coreauth_access: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    claims = _get_current_claims(request, db, coreauth_access)
    verify_ms = round((time.perf_counter() - t0) * 1000, 3)
    if not claims:
        return {"authenticated": False, "user": None, "claims": None}
    user = db.get(User, claims["sub"])
    if not user:
        return {"authenticated": False, "user": None, "claims": None}
    key_info = ensure_signing_keys(db)
    return {
        "authenticated": True,
        "verify_ms": verify_ms,
        "kid": key_info["kid"],
        "alg": "RS256",
        "user": _serialize_user(user),
        "claims": claims,
    }


@app.get("/api/auth/sessions", tags=["Auth"])
def list_sessions_api(
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(
            select(RefreshSession)
            .where(RefreshSession.user_id == claims["sub"])
            .order_by(RefreshSession.created_at.desc())
            .limit(20)
        )
        .scalars()
        .all()
    )
    current_fam = claims.get("fam")
    return {
        "sessions": [
            {
                "id": s.id,
                "family_id": s.family_id,
                "rotation_num": s.rotation_num,
                "device_info": s.device_info,
                "ip_address": s.ip_address,
                "is_current_family": s.family_id == current_fam,
                "active": s.revoked_at is None and (_as_utc(s.expires_at) or utcnow()) > utcnow(),
                "created_at": s.created_at.isoformat() if s.created_at else None,
                "expires_at": s.expires_at.isoformat() if s.expires_at else None,
                "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
            }
            for s in rows
        ]
    }


@app.delete("/api/auth/sessions/{session_id}", tags=["Auth"])
def revoke_session_api(
    session_id: str,
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    sess = db.get(RefreshSession, session_id)
    if sess is None or (sess.user_id != claims["sub"] and not has_required_role(claims.get("role", ""), "admin")):
        raise HTTPException(status_code=404, detail="Khong tim thay phien dang nhap.")

    db.execute(
        update(RefreshSession)
        .where(RefreshSession.family_id == sess.family_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    return {"ok": True, "revoked_family": sess.family_id}


def _try_send_reset_email(to_email: str, full_name: str, code: str) -> bool:
    host = (os.getenv("SMTP_HOST") or "").strip()
    user = (os.getenv("SMTP_USER") or "").strip()
    pwd = (os.getenv("SMTP_PASS") or "").strip()
    if not (host and user and pwd):
        return False
    port = int(os.getenv("SMTP_PORT") or "587")
    sender = (os.getenv("SMTP_FROM") or user).strip()
    try:
        msg = EmailMessage()
        msg["Subject"] = "CoreAuth AI — Ma khoi phuc mat khau (15 phut)"
        msg["From"] = sender
        msg["To"] = to_email
        msg.set_content(
            f"Xin chao {full_name},\n\n"
            f"Ma xac nhan dat lai mat khau cua ban la: {code}\n"
            f"Ma co hieu luc trong 15 phut va chi su dung 1 lan.\n\n"
            f"Neu ban khong thuc hien yeu cau nay, hay bo qua email nay."
        )
        with smtplib.SMTP(host, port, timeout=8) as smtp:
            smtp.starttls()
            smtp.login(user, pwd)
            smtp.send_message(msg)
        return True
    except Exception:
        return False


@app.post("/api/auth/forgot-password", tags=["Auth"])
def forgot_password_api(
    payload: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=400, detail="Dia chi email khong hop le.")

    rate_key = f"forgot:{_client_ip(request)}:{email}"
    allowed, retry_after = check_login_rate_limit(rate_key)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Ban yeu cau gui ma qua nhanh. Vui long thu lai sau {retry_after} giay.",
        )

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.is_active:
        record_login_failure(rate_key)
        return {
            "ok": True,
            "email_sent": False,
            "demo_code": None,
            "message": "Neu email ton tai trong he thong, ma khoi phuc 6 so (hieu luc 15 phut) da duoc khoi tao.",
        }

    # Invalidate older unused reset tokens for this user
    now = utcnow()
    db.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=now)
    )

    code = f"{secrets.randbelow(900000) + 100000}"
    token_row = PasswordResetToken(
        id=str(uuid.uuid4()),
        user_id=user.id,
        code_hash=hash_opaque_token(f"{user.id}:{code}"),
        code_preview=code,
        expires_at=now + timedelta(minutes=15),
    )
    db.add(token_row)
    db.commit()

    sent = _try_send_reset_email(user.email, user.full_name, code)
    allow_demo = os.getenv("ALLOW_DEMO_RESET_CODE", "1").strip() != "0"
    # Never expose Admin OTP on public screen; non-admin test accounts get instant OTP when SMTP is unconfigured
    demo_code = code if (not sent and allow_demo and user.role != "admin") else None

    enqueue_audit_event(app_id="coreauth-hub", event_type="forgot_password", user_id=user.id, status_code=200)

    if sent:
        msg = "Da gui ma khoi phuc 6 so toi hop thu email cua ban (hieu luc 15 phut)."
    elif demo_code:
        msg = f"May chu chua cau hinh SMTP: ma khoi phuc dung thu cua ban la {demo_code} (hieu luc 15 phut)."
    else:
        msg = "Da tao ma khoi phuc 6 so (15 phut). Tai khoan Admin can cau hinh SMTP hoac lien he quan tri he thong de nhan ma."

    return {
        "ok": True,
        "email_sent": sent,
        "demo_code": demo_code,
        "message": msg,
    }


@app.post("/api/auth/reset-password", tags=["Auth"])
def reset_password_api(
    payload: ResetPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    code = payload.code.strip()
    rate_key = f"reset:{_client_ip(request)}:{email}"
    allowed, retry_after = check_login_rate_limit(rate_key)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Ban nhap sai ma qua nhieu lan. Vui long thu lai sau {retry_after} giay.",
        )

    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    if user is None or not user.is_active:
        record_login_failure(rate_key)
        raise HTTPException(status_code=400, detail="Email hoac ma khoi phuc khong chinh xac.")

    code_hash = hash_opaque_token(f"{user.id}:{code}")
    row = (
        db.execute(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.code_hash == code_hash,
                PasswordResetToken.used_at.is_(None),
            )
            .order_by(PasswordResetToken.created_at.desc())
        )
        .scalars()
        .first()
    )

    now = utcnow()
    if row is None or (_as_utc(row.expires_at) or now) <= now:
        record_login_failure(rate_key)
        raise HTTPException(status_code=400, detail="Ma xac nhan 6 so khong dung hoac da het han (15 phut).")

    clear_login_failures(rate_key)
    row.used_at = now
    user.password_hash = hash_password(payload.new_password)

    # Security best practice: revoke all previous sessions on password reset
    db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.commit()

    enqueue_audit_event(app_id="coreauth-hub", event_type="password_reset", user_id=user.id, status_code=200)
    return {
        "ok": True,
        "message": "Doi mat khau thanh cong! Moi phien cu da duoc thu hoi, ban co the dang nhap bang mat khau moi.",
    }


# ---------------------------------------------------------------------------
# Cross-Domain SSO (One-Time Ticket Mint & Server-to-Server RS256 Exchange)
# ---------------------------------------------------------------------------


@app.post("/api/sso/launch/{app_id}", tags=["SSO"])
def sso_launch_api(
    app_id: str,
    test_ticket: bool = Query(default=False),
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    target = db.get(OAuthApp, app_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Khong tim thay du an AI nay.")

    if not has_required_role(str(claims.get("role", "user")), target.required_role):
        raise HTTPException(status_code=403, detail=f"Du an nay yeu cau quyen {target.required_role}.")

    raw_ticket = generate_opaque_token(24)
    ticket_row = SsoTicket(
        ticket_hash=hash_opaque_token(raw_ticket),
        user_id=claims["sub"],
        app_id=target.app_id,
        family_id=str(claims.get("fam") or "fam_direct"),
        expires_at=ticket_expiry(),
    )
    db.add(ticket_row)
    db.commit()

    ms = int((time.perf_counter() - t0) * 1000)
    enqueue_audit_event(
        app_id=target.app_id,
        event_type="sso_launch",
        user_id=claims["sub"],
        model_version=target.model_info,
        latency_ms=ms,
        status_code=200,
    )

    use_callback = target.sso_enabled and not test_ticket
    launch_url = f"{target.callback_url}?ticket={raw_ticket}" if use_callback else target.base_url

    return {
        "ok": True,
        "app_id": target.app_id,
        "display_name": target.display_name,
        "sso_enabled": target.sso_enabled,
        "mode": "sso_callback" if use_callback else "direct_with_ticket",
        "launch_url": launch_url,
        "callback_preview": f"{target.callback_url}?ticket={raw_ticket[:10]}...",
        "ticket_ttl_sec": SSO_TICKET_TTL_SECONDS,
        "mint_ms": ms,
    }


@app.post("/api/sso/exchange", tags=["SSO"])
def sso_exchange_api(
    payload: SsoExchangeRequest,
    db: Session = Depends(get_db),
):
    t0 = time.perf_counter()
    app_obj = db.get(OAuthApp, payload.app_id)
    if app_obj is None or not constant_time_equals(app_obj.client_secret, payload.client_secret):
        raise HTTPException(status_code=401, detail="Thong tin ung dung hoac client_secret khong dung.")

    t_hash = hash_opaque_token(payload.ticket)
    ticket_row = db.get(SsoTicket, t_hash)
    if ticket_row is None or ticket_row.app_id != app_obj.app_id:
        raise HTTPException(status_code=401, detail="SSO ticket khong hop le.")

    now = utcnow()
    if ticket_row.used_at is not None:
        raise HTTPException(status_code=401, detail="SSO ticket nay da duoc su dung (chong phat lai).")

    exp = _as_utc(ticket_row.expires_at)
    if exp is None or now >= exp:
        raise HTTPException(status_code=401, detail="SSO ticket da het han (30 giay).")

    user = db.get(User, ticket_row.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=403, detail="Tai khoan khong con hoat dong.")

    ticket_row.used_at = now
    db.commit()

    access_jwt, claims = create_access_token(
        db,
        user,
        family_id=ticket_row.family_id,
        audience=app_obj.app_id,
    )
    ms = int((time.perf_counter() - t0) * 1000)
    enqueue_audit_event(
        app_id=app_obj.app_id,
        event_type="sso_exchange",
        user_id=user.id,
        latency_ms=ms,
        status_code=200,
    )
    return {
        "access_token": access_jwt,
        "token_type": "Bearer",
        "expires_in": ACCESS_TOKEN_TTL_SECONDS,
        "user": _serialize_user(user),
        "claims": claims,
    }


# ---------------------------------------------------------------------------
# Smart Pre-Wake Orchestrator (Zero DB Connection Held During HTTP Pings!)
# ---------------------------------------------------------------------------


@app.get("/api/apps/status", tags=["Pre-Wake"])
def apps_status_api():
    apps = _load_apps_light()
    statuses = {s["app_id"]: s for s in get_statuses([a["app_id"] for a in apps])}
    return {
        "apps": [
            {
                **a,
                "runtime": statuses.get(a["app_id"]),
            }
            for a in apps
        ]
    }


@app.post("/api/apps/prewake", tags=["Pre-Wake"])
def apps_prewake_api(force: bool = Query(default=False)):
    apps = _load_apps_light()
    statuses = {s["app_id"]: s for s in trigger_prewake(apps, force=force)}
    return {
        "ok": True,
        "triggered": len(apps),
        "apps": [{**a, "runtime": statuses.get(a["app_id"])} for a in apps],
    }


# ---------------------------------------------------------------------------
# Cross-Project User Preferences Sync (PostgreSQL auth.user_project_prefs)
# ---------------------------------------------------------------------------


@app.get("/api/prefs", tags=["Preferences"])
def list_prefs_api(
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    rows = (
        db.execute(select(UserProjectPref).where(UserProjectPref.user_id == claims["sub"]))
        .scalars()
        .all()
    )
    out = {}
    for r in rows:
        try:
            parsed = json.loads(r.payload_json or "{}")
        except Exception:
            parsed = {}
        out[r.app_id] = {
            "payload": parsed,
            "updated_at": r.updated_at.isoformat() if r.updated_at else None,
        }
    return {"prefs": out}


@app.put("/api/prefs/{app_id}", tags=["Preferences"])
def save_pref_api(
    app_id: str,
    body: PrefUpdateRequest,
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    if db.get(OAuthApp, app_id) is None:
        raise HTTPException(status_code=404, detail="Khong tim thay du an.")

    raw = json.dumps(body.payload, ensure_ascii=False)
    if len(raw) > 65536:
        raise HTTPException(status_code=400, detail="Du lieu dong bo vuot qua 64 KB.")

    row = db.get(UserProjectPref, (claims["sub"], app_id))
    now = utcnow()
    if row is None:
        row = UserProjectPref(
            user_id=claims["sub"],
            app_id=app_id,
            payload_json=raw,
            updated_at=now,
        )
        db.add(row)
    else:
        row.payload_json = raw
        row.updated_at = now
    db.commit()
    return {"ok": True, "app_id": app_id, "updated_at": now.isoformat()}


# ---------------------------------------------------------------------------
# Batched ML Telemetry Ingestion & Admin Control Center
# ---------------------------------------------------------------------------


@app.post("/api/telemetry/log", tags=["Telemetry"])
def ingest_telemetry_api(payload: TelemetryLogRequest):
    with SessionLocal() as db:
        app_obj = db.get(OAuthApp, payload.app_id)
        if app_obj is None or not constant_time_equals(app_obj.client_secret, payload.client_secret):
            raise HTTPException(status_code=401, detail="App secret khong hop le.")

    enqueue_audit_event(
        app_id=payload.app_id,
        event_type=payload.event_type,
        user_id=payload.user_id,
        model_version=payload.model_version,
        latency_ms=payload.latency_ms,
        cache_hit=payload.cache_hit,
        status_code=payload.status_code,
    )
    return {"queued": True}


@app.get("/api/admin/overview", tags=["Admin"])
def admin_overview_api(
    claims: dict = Depends(require_auth_claims),
    db: Session = Depends(get_db),
):
    is_admin = has_required_role(str(claims.get("role", "user")), "admin")
    is_researcher = has_required_role(str(claims.get("role", "user")), "researcher")
    if not is_researcher:
        raise HTTPException(status_code=403, detail="Can quyen Researcher hoac Admin de xem thong ke.")

    now = utcnow()
    total_users = db.execute(select(func.count(User.id))).scalar() or 0
    active_sessions = (
        db.execute(
            select(func.count(RefreshSession.id)).where(
                RefreshSession.revoked_at.is_(None),
                RefreshSession.expires_at > now,
            )
        ).scalar()
        or 0
    )
    total_events = db.execute(select(func.count(InferenceAuditLog.id))).scalar() or 0
    avg_latency = db.execute(select(func.avg(InferenceAuditLog.latency_ms))).scalar() or 0.0

    recent_logs = (
        db.execute(select(InferenceAuditLog).order_by(InferenceAuditLog.id.desc()).limit(20))
        .scalars()
        .all()
    )
    apps = db.execute(select(OAuthApp).order_by(OAuthApp.sort_order.asc())).scalars().all()
    users = (
        db.execute(select(User).order_by(User.created_at.desc()).limit(100)).scalars().all()
        if is_admin
        else []
    )
    profile = _serialize_profile(db.get(HubProfile, "default"))

    enriched_users = []
    pending_resets = []
    if is_admin:
        sess_rows = db.execute(
            select(RefreshSession.user_id, func.count(RefreshSession.id))
            .where(RefreshSession.revoked_at.is_(None), RefreshSession.expires_at > now)
            .group_by(RefreshSession.user_id)
        ).all()
        sess_by_uid = {uid: int(cnt) for uid, cnt in sess_rows}

        evt_rows = db.execute(
            select(InferenceAuditLog.user_id, func.count(InferenceAuditLog.id))
            .where(InferenceAuditLog.user_id.is_not(None))
            .group_by(InferenceAuditLog.user_id)
        ).all()
        evt_by_uid = {uid: int(cnt) for uid, cnt in evt_rows}

        pref_rows = db.execute(
            select(UserProjectPref.user_id, func.count(UserProjectPref.app_id))
            .group_by(UserProjectPref.user_id)
        ).all()
        pref_by_uid = {uid: int(cnt) for uid, cnt in pref_rows}

        user_map = {}
        for u in users:
            u_dict = _serialize_user(u)
            u_dict["active_sessions"] = sess_by_uid.get(u.id, 0)
            u_dict["total_events"] = evt_by_uid.get(u.id, 0)
            u_dict["synced_apps"] = pref_by_uid.get(u.id, 0)
            enriched_users.append(u_dict)
            user_map[u.id] = u_dict

        reset_rows = (
            db.execute(
                select(PasswordResetToken)
                .where(PasswordResetToken.used_at.is_(None), PasswordResetToken.expires_at > now)
                .order_by(PasswordResetToken.created_at.desc())
                .limit(15)
            )
            .scalars()
            .all()
        )
        for rr in reset_rows:
            u_info = user_map.get(rr.user_id)
            pending_resets.append(
                {
                    "id": rr.id,
                    "user_id": rr.user_id,
                    "email": u_info["email"] if u_info else rr.user_id,
                    "full_name": u_info["full_name"] if u_info else "",
                    "code_preview": rr.code_preview,
                    "expires_at": rr.expires_at.isoformat() if rr.expires_at else None,
                }
            )

    return {
        "is_admin": is_admin,
        "summary": {
            "total_users": int(total_users),
            "active_sessions": int(active_sessions),
            "total_events": int(total_events),
            "avg_latency_ms": round(float(avg_latency), 1),
        },
        "profile": profile,
        "apps": [_serialize_app(a, include_secret=is_admin) for a in apps],
        "users": enriched_users,
        "pending_resets": pending_resets,
        "recent_logs": [
            {
                "id": r.id,
                "app_id": r.app_id,
                "event_type": r.event_type,
                "model_version": r.model_version,
                "latency_ms": r.latency_ms,
                "cache_hit": r.cache_hit,
                "status_code": r.status_code,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in recent_logs
        ],
    }


@app.get("/api/admin/users/{user_id}/detail", tags=["Admin"])
def admin_user_detail_api(
    user_id: str,
    _admin: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Khong tim thay tai khoan nay.")

    now = utcnow()
    sessions = (
        db.execute(
            select(RefreshSession)
            .where(RefreshSession.user_id == target.id)
            .order_by(RefreshSession.created_at.desc())
            .limit(10)
        )
        .scalars()
        .all()
    )
    prefs = (
        db.execute(select(UserProjectPref).where(UserProjectPref.user_id == target.id))
        .scalars()
        .all()
    )
    logs = (
        db.execute(
            select(InferenceAuditLog)
            .where(InferenceAuditLog.user_id == target.id)
            .order_by(InferenceAuditLog.id.desc())
            .limit(12)
        )
        .scalars()
        .all()
    )

    prefs_out = {}
    for p in prefs:
        try:
            prefs_out[p.app_id] = json.loads(p.payload_json or "{}")
        except Exception:
            prefs_out[p.app_id] = {}

    return {
        "user": _serialize_user(target),
        "sessions": [
            {
                "id": s.id,
                "family_id": s.family_id,
                "rotation_num": s.rotation_num,
                "ip_address": s.ip_address,
                "device_info": s.device_info,
                "active": s.revoked_at is None and (_as_utc(s.expires_at) or now) > now,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
            for s in sessions
        ],
        "prefs": prefs_out,
        "project_dbs": get_user_project_db_overview(target.id),
        "recent_logs": [
            {
                "app_id": r.app_id,
                "event_type": r.event_type,
                "latency_ms": r.latency_ms,
                "status_code": r.status_code,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in logs
        ],
    }


@app.post("/api/admin/users/{user_id}/reset-password", tags=["Admin"])
def admin_reset_user_password_api(
    user_id: str,
    body: AdminResetPasswordRequest,
    _admin: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Khong tim thay tai khoan.")

    target.password_hash = hash_password(body.new_password)
    db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == target.id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    enqueue_audit_event(app_id="coreauth-hub", event_type="admin_pwd_reset", user_id=target.id, status_code=200)
    return {"ok": True, "email": target.email}


@app.delete("/api/admin/users/{user_id}", tags=["Admin"])
def admin_delete_user_api(
    user_id: str,
    admin_claims: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Khong tim thay tai khoan.")
    if target.id == admin_claims["sub"]:
        raise HTTPException(status_code=400, detail="Khong the tu xoa tai khoan Admin dang dang nhap.")

    db.execute(delete(PasswordResetToken).where(PasswordResetToken.user_id == target.id))
    db.execute(delete(UserProjectPref).where(UserProjectPref.user_id == target.id))
    db.execute(delete(SsoTicket).where(SsoTicket.user_id == target.id))
    db.execute(delete(RefreshSession).where(RefreshSession.user_id == target.id))
    db.delete(target)
    db.commit()
    delete_user_from_project_dbs(user_id)
    return {"ok": True, "deleted_id": user_id}


@app.patch("/api/admin/apps/{app_id}", tags=["Admin"])
def admin_update_app_api(
    app_id: str,
    body: AppUpdateRequest,
    _admin: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    app_obj = db.get(OAuthApp, app_id)
    if app_obj is None:
        raise HTTPException(status_code=404, detail="Khong tim thay du an.")

    if body.base_url:
        clean_base = body.base_url.strip().rstrip("/")
        app_obj.base_url = clean_base
        app_obj.callback_url = f"{clean_base}/auth/callback"
        mod = get_ml_module(app_id)
        if mod is not None:
            mod.base_url = clean_base
    if body.health_url:
        app_obj.health_url = body.health_url.strip()
    if body.sso_enabled is not None:
        app_obj.sso_enabled = body.sso_enabled
    if body.required_role in ROLE_RANK:
        app_obj.required_role = body.required_role

    db.commit()
    return {"ok": True, "app": _serialize_app(app_obj, include_secret=True)}


@app.patch("/api/admin/users/{user_id}", tags=["Admin"])
def admin_update_user_api(
    user_id: str,
    body: UserRoleUpdateRequest,
    admin_claims: dict = Depends(require_admin_claims),
    db: Session = Depends(get_db),
):
    target = db.get(User, user_id)
    if target is None:
        raise HTTPException(status_code=404, detail="Khong tim thay nguoi dung.")
    if target.id == admin_claims["sub"] and (not body.is_active or body.role != "admin"):
        raise HTTPException(status_code=400, detail="Khong the tu ha quyen hoac tu khoa tai khoan Admin dang dung.")

    target.role = body.role
    target.is_active = body.is_active
    if not body.is_active:
        db.execute(
            update(RefreshSession)
            .where(RefreshSession.user_id == target.id, RefreshSession.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
    db.commit()
    return {"ok": True, "user": _serialize_user(target)}
