"""Optional shared-password gate.

Off by default: on a home network behind a kiosk, asking someone to type a
password before they can say "I fed the dog" is friction with no benefit. When
the app is exposed beyond the LAN, setting a password turns the gate on for
every route except the ones that must stay open (health, status, and the
no-login walk check-in confirm link).

This is deliberately *not* per-person identity. Who fed the dog is recorded by
tapping a name; the password only controls who can reach the app at all.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from pathlib import Path

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from .config import get_config
from .db import get_db, get_settings

SESSION_COOKIE = "pawgress_session"
SESSION_TTL = 60 * 60 * 24 * 30  # 30 days for a normal login
TRUSTED_TTL = 60 * 60 * 24 * 365  # a year for the kitchen tablet

_PBKDF2_ROUNDS = 200_000
_secret_cache: bytes | None = None


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, _PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${_PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algorithm, rounds, salt_hex, digest_hex = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode(), bytes.fromhex(salt_hex), int(rounds)
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(digest.hex(), digest_hex)


def _instance_secret() -> bytes:
    """Per-install key for signing session cookies.

    Persisted so a restart doesn't log the kitchen tablet out.
    """
    global _secret_cache
    if _secret_cache is not None:
        return _secret_cache
    path: Path = get_config().data_dir / "instance_secret"
    try:
        if path.exists():
            _secret_cache = path.read_bytes().strip()
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            _secret_cache = secrets.token_bytes(32).hex().encode()
            path.write_bytes(_secret_cache)
            path.chmod(0o600)
    except OSError:
        # Read-only data dir: fall back to an ephemeral secret. Sessions then
        # end at restart, which is inconvenient but not insecure.
        _secret_cache = secrets.token_bytes(32).hex().encode()
    return _secret_cache


def reset_secret_cache() -> None:
    global _secret_cache
    _secret_cache = None


def issue_token(trusted: bool = False) -> str:
    ttl = TRUSTED_TTL if trusted else SESSION_TTL
    payload = json.dumps({"exp": int(time.time()) + ttl, "trusted": trusted}).encode()
    body = base64.urlsafe_b64encode(payload).decode().rstrip("=")
    signature = hmac.new(_instance_secret(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def token_is_valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    body, _, signature = token.rpartition(".")
    expected = hmac.new(_instance_secret(), body.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(signature, expected):
        return False
    try:
        padding = "=" * (-len(body) % 4)
        payload = json.loads(base64.urlsafe_b64decode(body + padding))
    except (ValueError, TypeError):
        return False
    return int(payload.get("exp", 0)) > time.time()


def cookie_max_age(trusted: bool) -> int:
    return TRUSTED_TTL if trusted else SESSION_TTL


def require_access(request: Request, session: Session = Depends(get_db)) -> None:
    """Dependency applied to the protected routers."""
    settings = get_settings(session)
    if not settings.app_password_hash:
        return
    if token_is_valid(request.cookies.get(SESSION_COOKIE)):
        return
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="This Pawgress instance is password protected.",
    )
