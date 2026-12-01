"""Demo login endpoints (core/auth.py): sign in, check the session, sign out. The only API routes that are public."""
import asyncio

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from ..core import auth
from ..core.config import Settings, get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])

FAILED_LOGIN_DELAY_S = 0.5   # slows password guessing; enough for a shared demo login


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=200)
    password: str = Field(min_length=1, max_length=200)


class SessionInfo(BaseModel):
    authenticated: bool
    username: str | None = None
    auth_required: bool = True


@router.post("/login", response_model=SessionInfo)
async def login(body: LoginIn, response: Response, settings: Settings = Depends(get_settings)):
    if settings.auth_required and not auth.configured(settings):
        raise HTTPException(status_code=503, detail={"code": "auth_not_configured",
                            "message": "Login is required but no credentials are configured on the server."})
    if not auth.credentials_match(settings, body.username, body.password):
        await asyncio.sleep(FAILED_LOGIN_DELAY_S)
        raise HTTPException(status_code=401, detail={"code": "invalid_credentials", "message": "Incorrect username or password."})
    ttl = settings.auth_session_hours * 3600
    token = auth.store.create(settings.auth_username.strip(), ttl)
    response.set_cookie(auth.COOKIE, token, max_age=int(ttl), httponly=True, samesite="lax",
                        secure=settings.auth_cookie_secure, path="/")
    return SessionInfo(authenticated=True, username=settings.auth_username.strip())


@router.get("/session", response_model=SessionInfo)
def session(request: Request, settings: Settings = Depends(get_settings)):
    if not settings.auth_required:
        return SessionInfo(authenticated=True, auth_required=False)
    user = auth.current_user(request, settings)
    if user is None:
        raise HTTPException(status_code=401, detail={"code": "not_authenticated", "message": "Please sign in."})
    return SessionInfo(authenticated=True, username=user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response):
    auth.store.revoke(request.cookies.get(auth.COOKIE))
    response.delete_cookie(auth.COOKIE, path="/")
    response.status_code = 204
    return response
