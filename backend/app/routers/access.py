"""Login, logout and the trusted-device cookie.

Left open by the auth gate (see `auth.OPEN_PREFIXES`) — otherwise you could
never log in.
"""

from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..auth import (
    SESSION_COOKIE,
    cookie_max_age,
    hash_password,
    issue_token,
    token_is_valid,
    verify_password,
)
from ..db import get_db, get_settings
from ..schemas import PasswordIn

router = APIRouter(prefix="/api/auth", tags=["auth"])

#: Crude in-process throttle. Enough to make guessing a household password
#: over a LAN pointless without dragging in a dependency.
_ATTEMPTS: dict[str, list[float]] = {}
_WINDOW_SECONDS = 300
_MAX_ATTEMPTS = 10


class LoginIn(BaseModel):
    password: str
    trust_device: bool = False


class AuthState(BaseModel):
    password_required: bool
    authenticated: bool


def _throttle(client: str) -> None:
    now = time.time()
    recent = [stamp for stamp in _ATTEMPTS.get(client, []) if now - stamp < _WINDOW_SECONDS]
    if len(recent) >= _MAX_ATTEMPTS:
        raise HTTPException(429, "Too many attempts; wait a few minutes and try again")
    recent.append(now)
    _ATTEMPTS[client] = recent


@router.get("/state", response_model=AuthState)
def auth_state(request: Request, session: Session = Depends(get_db)) -> AuthState:
    settings = get_settings(session)
    required = bool(settings.app_password_hash)
    return AuthState(
        password_required=required,
        authenticated=not required or token_is_valid(request.cookies.get(SESSION_COOKIE)),
    )


@router.post("/login", response_model=AuthState)
def login(
    payload: LoginIn,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> AuthState:
    settings = get_settings(session)
    if not settings.app_password_hash:
        return AuthState(password_required=False, authenticated=True)

    _throttle(request.client.host if request.client else "unknown")
    if not verify_password(payload.password, settings.app_password_hash):
        raise HTTPException(401, "Incorrect password")

    response.set_cookie(
        SESSION_COOKIE,
        issue_token(trusted=payload.trust_device),
        max_age=cookie_max_age(payload.trust_device),
        httponly=True,
        samesite="lax",
        path="/",
    )
    return AuthState(password_required=True, authenticated=True)


@router.post("/logout", response_model=AuthState)
def logout(response: Response, session: Session = Depends(get_db)) -> AuthState:
    response.delete_cookie(SESSION_COOKIE, path="/")
    settings = get_settings(session)
    return AuthState(password_required=bool(settings.app_password_hash), authenticated=False)


@router.post("/password", response_model=AuthState)
def set_password(
    payload: PasswordIn, response: Response, session: Session = Depends(get_db)
) -> AuthState:
    """Set or clear the shared password.

    Setting one immediately issues a session for the caller, so the admin who
    just turned the gate on isn't locked out by their own change.
    """
    settings = get_settings(session)
    if payload.password:
        settings.app_password_hash = hash_password(payload.password)
        session.commit()
        response.set_cookie(
            SESSION_COOKIE,
            issue_token(trusted=False),
            max_age=cookie_max_age(False),
            httponly=True,
            samesite="lax",
            path="/",
        )
        return AuthState(password_required=True, authenticated=True)

    settings.app_password_hash = None
    session.commit()
    return AuthState(password_required=False, authenticated=True)
