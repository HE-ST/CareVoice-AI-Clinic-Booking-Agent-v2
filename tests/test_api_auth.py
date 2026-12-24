"""Staff login tests. The database, calendar and LiveKit are never contacted."""

import time

import pytest
from fastapi.testclient import TestClient

from api import auth, main

PASSWORD = "test-only-password"
FAKE_SECRET = "test-only-secret"
# Hashing is slow on purpose, so do it once for all tests.
PASSWORD_HASH = auth.hash_password(PASSWORD)
STAFF_ROUTES = [
    (method, route.path.replace("{appointment_id}", "1"))
    for route in main.app.routes
    if hasattr(route, "methods")
    for method in route.methods
    if (method, route.path) not in auth.PUBLIC_ROUTES
]
SERVICE_FUNCTIONS = [
    "get_available_doctors",
    "check_appointment_availability",
    "book_appointment",
    "get_upcoming_appointments",
    "cancel_appointment",
    "reschedule_appointment",
    "get_all_appointments",
    "get_all_patients",
]


@pytest.fixture
def service_calls(monkeypatch):
    calls = []
    for name in SERVICE_FUNCTIONS:
        monkeypatch.setattr(
            main, name, lambda *args, _name=name: calls.append(_name) or []
        )
    return calls


@pytest.fixture
def client(monkeypatch, service_calls):
    monkeypatch.setenv(auth.PASSWORD_HASH_VAR, PASSWORD_HASH)
    monkeypatch.setenv(auth.SESSION_SECRET_VAR, FAKE_SECRET)
    limiters = (auth.login_limiter, main.call_burst_limiter, main.call_hourly_limiter)
    for limiter in limiters:
        limiter.reset()
    yield TestClient(main.app)
    for limiter in limiters:
        limiter.reset()


def log_in(client, password=PASSWORD):
    return client.post("/auth/login", json={"password": password})


def test_expected_staff_routes_are_covered():
    assert {
        ("GET", "/doctors"),
        ("POST", "/availability"),
        ("GET", "/appointments"),
        ("POST", "/appointments"),
        ("GET", "/appointments/all"),
        ("GET", "/patients"),
        ("POST", "/appointments/1/cancel"),
        ("POST", "/appointments/1/reschedule"),
    } <= set(STAFF_ROUTES)


@pytest.mark.parametrize(("method", "path"), STAFF_ROUTES)
def test_staff_routes_refuse_visitors(client, service_calls, method, path):
    assert client.request(method, path).status_code == 401
    assert service_calls == []


def test_new_routes_are_locked_by_default(client):
    main.app.add_api_route("/new-route", lambda: "secret")
    try:
        assert client.get("/new-route").status_code == 401
    finally:
        main.app.router.routes.pop()


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_off(client, path):
    assert client.get(path).status_code == 404


def test_login_opens_staff_routes_and_logout_closes_them(client, service_calls):
    assert client.get("/auth/me").json() == {"authenticated": False}

    response = log_in(client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie

    assert client.get("/auth/me").json() == {"authenticated": True}
    assert client.get("/patients").status_code == 200
    assert service_calls == ["get_all_patients"]

    client.post("/auth/logout")
    assert client.get("/patients").status_code == 401


def test_cookie_is_https_only_behind_https(client):
    response = client.post(
        "/auth/login",
        json={"password": PASSWORD},
        headers={"X-Forwarded-Proto": "https"},
    )
    assert "; secure" in response.headers["set-cookie"].lower()


def test_wrong_password_is_refused(client):
    response = log_in(client, "wrong")
    assert response.status_code == 401
    assert "set-cookie" not in response.headers


def test_repeated_wrong_passwords_are_blocked(client, monkeypatch):
    monkeypatch.setattr(auth, "verify_password", lambda password, _: False)
    for _ in range(auth.login_limiter.limit):
        assert log_in(client, "wrong").status_code == 401
    response = log_in(client)
    assert response.status_code == 429
    assert int(response.headers["retry-after"]) > 0


def test_expired_and_forged_sessions_are_refused(client, monkeypatch):
    future = str(int(time.time()) + 1000)
    past = str(int(time.time()) - 1)
    valid = auth.create_session(FAKE_SECRET)
    bad_cookies = [
        f"{past}.{auth._sign(past, FAKE_SECRET)}",
        f"{future}.{auth._sign(future, 'other-secret')}",
        f"{future}.{valid.split('.')[1]}x",
        future,
        "garbage",
        ".",
    ]
    for cookie in bad_cookies:
        headers = {"Cookie": f"{auth.COOKIE_NAME}={cookie}"}
        assert client.get("/patients", headers=headers).status_code == 401, cookie

    # Changing the password also changes the secret, which ends old sessions.
    headers = {"Cookie": f"{auth.COOKIE_NAME}={valid}"}
    assert client.get("/patients", headers=headers).status_code == 200
    monkeypatch.setenv(auth.SESSION_SECRET_VAR, "changed")
    assert client.get("/patients", headers=headers).status_code == 401


def test_everything_stays_locked_when_login_is_not_set_up(client, monkeypatch):
    monkeypatch.delenv(auth.PASSWORD_HASH_VAR)
    monkeypatch.delenv(auth.SESSION_SECRET_VAR)
    assert log_in(client).status_code == 503
    forged = f"9999999999.{auth._sign('9999999999', '')}"
    headers = {"Cookie": f"{auth.COOKIE_NAME}={forged}"}
    assert client.get("/patients", headers=headers).status_code == 401


def test_voice_calls_are_public_but_limited(client, monkeypatch):
    for name in ("LIVEKIT_API_KEY", "LIVEKIT_API_SECRET", "LIVEKIT_URL"):
        monkeypatch.setenv(name, "fake-value-long-enough-to-sign-tokens")

    started = []

    class FakeService:
        async def create_room(self, request):
            started.append(request.name)

        async def create_dispatch(self, request):
            assert request.agent_name == main.AGENT_NAME

    class FakeAPI:
        def __init__(self, **kwargs):
            self.room = self.agent_dispatch = FakeService()

        async def aclose(self):
            pass

    monkeypatch.setattr(main.livekit_api, "LiveKitAPI", FakeAPI)
    limit = main.call_burst_limiter.limit
    for _ in range(limit):
        body = {"agent_name": "some-other-agent"}
        assert client.post("/token", json=body).status_code == 200
    assert client.post("/token", json={}).status_code == 429
    assert len(started) == limit
