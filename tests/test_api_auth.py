"""Staff login tests. The database, calendar and LiveKit are never contacted."""

import re
import time

import pytest
from fastapi.testclient import TestClient

from api import auth, main

PASSWORD = "test-only-password"
FAKE_SECRET = "test-only-secret"
# Hashing is slow on purpose, so do it once for all tests.
PASSWORD_HASH = auth.hash_password(PASSWORD)
STAFF_ROUTES = [
    (
        method,
        re.sub(r"\{\w+\}", "1", route.path),
    )
    for route in main.app.routes
    if hasattr(route, "methods")
    for method in route.methods
    if (method, route.path) not in auth.PUBLIC_ROUTES | auth.SHARED_ROUTES
    and not route.path.startswith(auth.PATIENT_PREFIX)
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
    "save_login_code",
    "get_schedule",
    "get_slots",
    "set_hours",
    "add_leave",
    "remove_leave",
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
        ("GET", "/appointments"),
        ("POST", "/appointments"),
        ("GET", "/appointments/all"),
        ("GET", "/patients"),
        ("POST", "/patients/1/login-code"),
        ("POST", "/appointments/1/cancel"),
        ("POST", "/appointments/1/reschedule"),
        ("GET", "/schedule"),
        ("POST", "/doctors/1/hours"),
        ("POST", "/leave"),
        ("POST", "/leave/1/remove"),
    } <= set(STAFF_ROUTES)


@pytest.mark.parametrize(("method", "path"), STAFF_ROUTES)
def test_staff_routes_refuse_visitors(client, service_calls, method, path):
    assert client.request(method, path).status_code == 401
    assert service_calls == []


@pytest.mark.parametrize(("method", "path"), sorted(auth.SHARED_ROUTES))
def test_shared_routes_refuse_visitors(client, service_calls, method, path):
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
    assert client.get("/auth/me").json() == {"role": None}

    response = log_in(client)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie
    assert "samesite=strict" in cookie

    assert client.get("/auth/me").json() == {"role": "staff"}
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
    now = int(time.time())
    valid = auth.create_session(FAKE_SECRET, auth.Session("staff"))
    past = f"staff.0.0.{now - 1}"
    future = f"staff.0.0.{now + 1000}"
    patient = auth.create_session(FAKE_SECRET, auth.Session("patient", 1, "tag"))
    bad_cookies = [
        f"{past}.{auth._sign(past, FAKE_SECRET)}",
        f"{future}.{auth._sign(future, 'other-secret')}",
        f"{valid}x",
        patient.replace("patient", "staff"),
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
    payload = "staff.0.0.9999999999"
    forged = f"{payload}.{auth._sign(payload, '')}"
    headers = {"Cookie": f"{auth.COOKIE_NAME}={forged}"}
    assert client.get("/patients", headers=headers).status_code == 401
