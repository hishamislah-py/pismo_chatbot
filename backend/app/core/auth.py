"""Demo login for the POC: one shared username/password (POC_AUTH_USERNAME / POC_AUTH_PASSWORD in the environment),
exchanged for a random session token in an HttpOnly cookie. Not production authentication: no users, roles or
password reset. Sessions live in this process's memory, so a backend restart signs everyone out."""
import hmac
import secrets
import threading
import time

from fastapi import Depends, HTTPException, Request

from .config import Settings, get_settings

COOKIE = "pa_session"


class SessionStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._sessions: dict[str, tuple[str, float]] = {}     # token -> (username, expiry)

    def create(self, username: str, ttl_s: float) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            now = time.time()
            self._sessions = {t: v for t, v in self._sessions.items() if v[1] > now}   # drop expired
            self._sessions[token] = (username, now + ttl_s)
        return token

    def get(self, token: str | None) -> str | None:
        if not token:
            return None
        with self._lock:
            v = self._sessions.get(token)
            if not v or v[1] <= time.time():
                self._sessions.pop(token, None)
                return None
            return v[0]

    def revoke(self, token: str | None) -> None:
        if token:
            with self._lock:
                self._sessions.pop(token, None)


store = SessionStore()


def configured(settings: Settings) -> bool:
    return bool((settings.auth_username or "").strip() and settings.auth_password)


def credentials_match(settings: Settings, username: str, password: str) -> bool:
    """Constant-time comparison of both fields (no early exit that would reveal which one was wrong)."""
    if not configured(settings):
        return False
    u = hmac.compare_digest(username.strip().lower().encode(), settings.auth_username.strip().lower().encode())
    p = hmac.compare_digest(password.encode(), settings.auth_password.encode())
    return u and p


def current_user(request: Request, settings: Settings) -> str | None:
    return store.get(request.cookies.get(COOKIE))


def require_auth(request: Request, settings: Settings = Depends(get_settings)) -> None:
    """Dependency on every protected router. 401 without a valid session; 503 if login is required but not configured."""
    if not settings.auth_required:
        return
    if not configured(settings):
        raise HTTPException(status_code=503, detail={"code": "auth_not_configured",
                            "message": "Login is required but no credentials are configured on the server."})
    if current_user(request, settings) is None:
        raise HTTPException(status_code=401, detail={"code": "not_authenticated", "message": "Please sign in."})
