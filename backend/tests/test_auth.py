"""Demo login (core/auth.py, api/auth.py): every API route needs a session cookie from POST /api/auth/login."""
import pytest

from backend.app.core import auth
from backend.app.core.config import Settings

USER, PASSWORD = "demo-user@example.com", "demo-pass"


@pytest.fixture
def auth_settings():
    return Settings(DATABASE_URL="sqlite://", ASSISTANT_PRELOAD=False, AUTH_REQUIRED=True,
                    DEMO_USERNAME=USER, DEMO_PASSWORD=PASSWORD)


@pytest.fixture
def anon(make_client, auth_settings):
    return make_client(settings_override=auth_settings)


def login(c, username=USER, password=PASSWORD):
    return c.post("/api/auth/login", json={"username": username, "password": password})


PROTECTED = [("GET", "/api/health"), ("GET", "/api/sessions"), ("POST", "/api/sessions"),
             ("GET", "/api/sessions/00000000-0000-0000-0000-000000000000/messages"),
             ("POST", "/api/sessions/00000000-0000-0000-0000-000000000000/messages"),
             ("POST", "/api/sessions/00000000-0000-0000-0000-000000000000/messages/stream"),
             ("DELETE", "/api/sessions/00000000-0000-0000-0000-000000000000"), ("GET", "/api/activity")]


@pytest.mark.parametrize("method,path", PROTECTED)
def test_every_api_route_rejects_unauthenticated_requests(anon, method, path):
    r = anon.request(method, path, json={"content": "hi"} if method == "POST" else None)
    assert r.status_code == 401 and r.json()["detail"]["code"] == "not_authenticated"


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_require_a_session(anon, path, monkeypatch, auth_settings):
    monkeypatch.setattr("backend.app.main.get_settings", lambda: auth_settings)   # middleware reads settings directly
    assert anon.get(path).status_code == 401
    assert login(anon).status_code == 200
    assert anon.get(path).status_code == 200


def test_login_grants_access_and_logout_ends_it(anon):
    assert anon.get("/api/auth/session").status_code == 401
    r = login(anon)
    assert r.status_code == 200 and r.json() == {"authenticated": True, "username": USER, "auth_required": True}
    cookie = r.headers["set-cookie"].lower()
    assert auth.COOKIE in cookie and "httponly" in cookie and "samesite=lax" in cookie
    assert anon.get("/api/sessions").status_code == 200
    assert anon.post("/api/sessions", json={}).status_code == 201
    assert anon.get("/api/auth/session").json()["username"] == USER
    assert anon.post("/api/auth/logout").status_code == 204
    assert anon.get("/api/sessions").status_code == 401


def test_logged_out_token_cannot_be_replayed(anon):
    token = login(anon).cookies.get(auth.COOKIE)
    anon.post("/api/auth/logout")
    anon.cookies.set(auth.COOKIE, token)
    assert anon.get("/api/sessions").status_code == 401


@pytest.mark.parametrize("username,password", [(USER, "wrong"), ("someone@else.com", PASSWORD), ("", ""), (USER, PASSWORD + " ")])
def test_wrong_credentials_are_rejected_without_a_cookie(anon, username, password):
    r = login(anon, username, password)
    assert r.status_code in (401, 422)
    assert auth.COOKIE not in r.headers.get("set-cookie", "")
    assert anon.get("/api/sessions").status_code == 401


def test_username_is_case_and_whitespace_insensitive_password_is_not(anon):
    assert login(anon, "  " + USER.upper() + " ", PASSWORD).status_code == 200
    assert login(anon, USER, PASSWORD.upper()).status_code == 401


def test_forged_and_expired_tokens_are_rejected(anon, monkeypatch):
    anon.cookies.set(auth.COOKIE, "forged-token")
    assert anon.get("/api/sessions").status_code == 401
    token = auth.store.create(USER, ttl_s=60)
    anon.cookies.set(auth.COOKIE, token)
    assert anon.get("/api/sessions").status_code == 200
    real = auth.time.time
    monkeypatch.setattr(auth.time, "time", lambda: real() + 61)
    assert anon.get("/api/sessions").status_code == 401


def test_fails_closed_when_credentials_are_not_configured(make_client):
    c = make_client(settings_override=Settings(DATABASE_URL="sqlite://", ASSISTANT_PRELOAD=False, AUTH_REQUIRED=True,
                                               DEMO_USERNAME="", DEMO_PASSWORD=""))
    assert c.get("/api/sessions").status_code == 503
    assert login(c, "", "x").status_code in (422, 503)
    assert login(c, "anyone", "anything").status_code == 503


def test_credentials_are_read_from_the_generic_environment_variables(monkeypatch):
    monkeypatch.setenv("DEMO_USERNAME", USER)
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    s = Settings(_env_file=None)
    assert (s.auth_username, s.auth_password) == (USER, PASSWORD) and auth.configured(s)
    assert PASSWORD not in repr(s)


@pytest.mark.parametrize("prefix", ["POC_AUTH_", "DEMO_AUTH_"])   # earlier names: no longer read
def test_old_variable_names_are_ignored(monkeypatch, make_client, prefix):
    for name in ("DEMO_USERNAME", "DEMO_PASSWORD"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv(prefix + "USERNAME", USER)
    monkeypatch.setenv(prefix + "PASSWORD", PASSWORD)
    s = Settings(_env_file=None, DATABASE_URL="sqlite://", ASSISTANT_PRELOAD=False, AUTH_REQUIRED=True)
    assert not auth.configured(s)
    assert login(make_client(settings_override=s)).status_code == 503   # fails closed, never falls back


def test_credentials_are_not_in_the_source_code():
    import pathlib
    root = pathlib.Path(__file__).resolve().parents[2]
    for p in list((root / "backend" / "app").rglob("*.py")) + list((root / "frontend" / "src").rglob("*.ts*")):
        text = p.read_text(encoding="utf-8")
        assert "money2020" not in text.lower(), p
