import base64
import hashlib
import hmac
import os
import secrets
import threading
import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import SigningKey, User

ACCESS_TOKEN_TTL_SECONDS = 900  # 15 minutes
REFRESH_TOKEN_TTL_DAYS = 7
SSO_TICKET_TTL_SECONDS = 30

ROLE_RANK = {"user": 1, "researcher": 2, "admin": 3}
ROLE_RPM = {"user": 30, "researcher": 120, "admin": 300}
ROLE_SCOPES = {
    "user": ["ml:predict", "prefs:sync"],
    "researcher": ["ml:predict", "ml:metrics", "prefs:sync"],
    "admin": ["ml:predict", "ml:metrics", "prefs:sync", "admin:users", "admin:apps"],
}

# Tuned Argon2id parameters safe for Render Free 512 MB RAM
_PH = PasswordHasher(time_cost=2, memory_cost=65536, parallelism=2, hash_len=32, salt_len=16)

_KEY_LOCK = threading.Lock()
_ACTIVE_KEY: dict | None = None
_ALL_PUBLIC_KEYS: dict[str, str] = {}

_LOGIN_FAILS: defaultdict[str, deque[float]] = defaultdict(deque)
_LOGIN_LOCK = threading.Lock()
LOGIN_MAX_FAILS = 8
LOGIN_WINDOW_SEC = 300


def get_issuer() -> str:
    return (os.getenv("AUTH_ISSUER") or "https://coreauth-hub.onrender.com").rstrip("/")


def hash_password(plain_password: str) -> str:
    return _PH.hash(plain_password)


def verify_password(plain_password: str, password_hash: str) -> bool:
    try:
        return _PH.verify(password_hash, plain_password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def hash_opaque_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode("utf-8"), b.encode("utf-8"))


def has_required_role(user_role: str, required_role: str) -> bool:
    return ROLE_RANK.get(user_role, 0) >= ROLE_RANK.get(required_role, 1)


def _b64url_uint(val: int) -> str:
    byte_len = max(1, (val.bit_length() + 7) // 8)
    raw = val.to_bytes(byte_len, "big")
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _pem_to_jwk(kid: str, public_pem: str) -> dict:
    pub_key = serialization.load_pem_public_key(public_pem.encode("utf-8"))
    nums = pub_key.public_numbers()
    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _b64url_uint(nums.n),
        "e": _b64url_uint(nums.e),
    }


def ensure_signing_keys(db: Session) -> dict:
    global _ACTIVE_KEY
    with _KEY_LOCK:
        if _ACTIVE_KEY is not None:
            return _ACTIVE_KEY

        env_pem = (os.getenv("AUTH_PRIVATE_KEY_PEM") or "").strip()
        if env_pem:
            priv = serialization.load_pem_private_key(env_pem.encode("utf-8"), password=None)
            pub_pem = (
                priv.public_key()
                .public_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PublicFormat.SubjectPublicKeyInfo,
                )
                .decode("utf-8")
            )
            kid = (os.getenv("AUTH_KEY_ID") or "coreauth-env-01").strip()
            _ALL_PUBLIC_KEYS[kid] = pub_pem
            _ACTIVE_KEY = {
                "kid": kid,
                "private_pem": env_pem,
                "public_pem": pub_pem,
                "jwk": _pem_to_jwk(kid, pub_pem),
            }
            return _ACTIVE_KEY

        rows = db.execute(select(SigningKey).order_by(SigningKey.created_at.desc())).scalars().all()
        active_row = None
        for row in rows:
            _ALL_PUBLIC_KEYS[row.kid] = row.public_pem
            if row.is_active and active_row is None:
                active_row = row

        if active_row is None:
            priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            private_pem = priv.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            ).decode("utf-8")
            public_pem = priv.public_key().public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            ).decode("utf-8")
            kid = f"coreauth-{datetime.now(timezone.utc).strftime('%Y%m')}-{secrets.token_hex(3)}"
            active_row = SigningKey(
                kid=kid,
                private_pem=private_pem,
                public_pem=public_pem,
                is_active=True,
            )
            db.add(active_row)
            db.commit()
            _ALL_PUBLIC_KEYS[kid] = public_pem

        _ACTIVE_KEY = {
            "kid": active_row.kid,
            "private_pem": active_row.private_pem,
            "public_pem": active_row.public_pem,
            "jwk": _pem_to_jwk(active_row.kid, active_row.public_pem),
        }
        return _ACTIVE_KEY


def get_jwks_document(db: Session) -> dict:
    ensure_signing_keys(db)
    with _KEY_LOCK:
        keys = [_pem_to_jwk(kid, pem) for kid, pem in _ALL_PUBLIC_KEYS.items()]
    return {"keys": keys}


def create_access_token(
    db: Session,
    user: User,
    family_id: str,
    rotation_num: int = 1,
    audience: str = "coreauth-suite",
    allowed_apps: list[str] | None = None,
) -> tuple[str, dict]:
    key_info = ensure_signing_keys(db)
    now = int(time.time())
    role = user.role if user.role in ROLE_RANK else "user"
    payload = {
        "iss": get_issuer(),
        "aud": audience,
        "sub": user.id,
        "email": user.email,
        "name": user.full_name,
        "role": role,
        "rpm": ROLE_RPM.get(role, 30),
        "scopes": ROLE_SCOPES.get(role, ["ml:predict"]),
        "apps": allowed_apps or ["iris", "breast-cancer", "air-quality", "moviematch"],
        "fam": family_id,
        "rot": rotation_num,
        "jti": str(uuid.uuid4()),
        "iat": now,
        "exp": now + ACCESS_TOKEN_TTL_SECONDS,
    }
    token = jwt.encode(
        payload,
        key_info["private_pem"],
        algorithm="RS256",
        headers={"kid": key_info["kid"], "typ": "JWT"},
    )
    return token, payload


def verify_access_token(db: Session, token: str) -> dict | None:
    if not token:
        return None
    ensure_signing_keys(db)
    try:
        header = jwt.get_unverified_header(token)
        kid = header.get("kid")
        pub_pem = _ALL_PUBLIC_KEYS.get(kid) if kid else (_ACTIVE_KEY["public_pem"] if _ACTIVE_KEY else None)
        if not pub_pem:
            return None
        return jwt.decode(
            token,
            pub_pem,
            algorithms=["RS256"],
            options={"verify_aud": False},
        )
    except Exception:
        return None


def check_login_rate_limit(key: str) -> tuple[bool, int]:
    now = time.time()
    with _LOGIN_LOCK:
        q = _LOGIN_FAILS[key]
        while q and (now - q[0]) > LOGIN_WINDOW_SEC:
            q.popleft()
        if len(q) >= LOGIN_MAX_FAILS:
            retry_after = max(1, int(LOGIN_WINDOW_SEC - (now - q[0])))
            return False, retry_after
        return True, 0


def record_login_failure(key: str) -> None:
    now = time.time()
    with _LOGIN_LOCK:
        _LOGIN_FAILS[key].append(now)


def clear_login_failures(key: str) -> None:
    with _LOGIN_LOCK:
        _LOGIN_FAILS.pop(key, None)


def refresh_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(days=REFRESH_TOKEN_TTL_DAYS)


def ticket_expiry() -> datetime:
    return datetime.now(timezone.utc) + timedelta(seconds=SSO_TICKET_TTL_SECONDS)
