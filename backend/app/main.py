"""FastAPI application. Run from the project root:

    python -m uvicorn backend.app.main:app --port 8000

OpenAPI docs: http://127.0.0.1:8000/docs (after signing in). Demo login only (core/auth.py): one shared username and
password from the environment; not production authentication.
"""
import threading
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api import activity, auth as auth_api, health, messages, sessions
from .core import auth
from .core.config import get_settings
from .services.assistant_service import get_assistant_service


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.assistant_preload:
        # load the index + embedding model in the background so the server starts immediately; /api/health shows progress
        threading.Thread(target=_safe_preload, daemon=True).start()
    yield


def _safe_preload():
    try:
        get_assistant_service().preload()
    except Exception:
        pass  # recorded in service.load_error and reported by /api/health


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title="Pismo Assistant API", version="0.1.0", lifespan=lifespan,
                  description="Conversation persistence around the existing Pismo AI pipeline. "
                              "Demo login: sign in with POST /api/auth/login; every other route needs the session cookie.")

    @app.middleware("http")
    async def protect_docs(request: Request, call_next):
        # the interactive API docs are not routers, so the require_auth dependency does not reach them
        if request.url.path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"):
            s = get_settings()
            if s.auth_required and auth.current_user(request, s) is None:
                return JSONResponse(status_code=401, content={"detail": {"code": "not_authenticated", "message": "Please sign in."}})
        return await call_next(request)

    @app.middleware("http")
    async def limit_body_size(request: Request, call_next):
        length = request.headers.get("content-length")
        if length is not None and length.isdigit() and int(length) > settings.max_request_bytes:
            return JSONResponse(status_code=413, content={"detail": {"code": "request_too_large",
                                "message": f"request body exceeds {settings.max_request_bytes} bytes"}})
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST", "DELETE"],
                       allow_headers=["Content-Type"])
    app.include_router(auth_api.router)                                  # public: login, session check, logout
    for r in (health.router, sessions.router, messages.router, activity.router):
        app.include_router(r, dependencies=[Depends(auth.require_auth)])  # everything else needs a session
    return app


app = create_app()
