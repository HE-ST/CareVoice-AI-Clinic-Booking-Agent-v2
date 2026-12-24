"""Shared staff login: password hashing, signed session cookies and rate limits."""

import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import deque

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

PASSWORD_HASH_VAR = "STAFF_PASSWORD_HASH"
SESSION_SECRET_VAR = "STAFF_SESSION_SECRET"
MIN_PASSWORD_LENGTH = 12

COOKIE_NAME = "staff_session"
SESSION_SECONDS = 8 * 60 * 60

# Every other route needs a staff session, so new routes are locked by default.
PUBLIC_ROUTES = {
    ("GET", "/"),
    ("GET", "/health"),
    ("POST", "/token"),
    ("GET", "/auth/me"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
}


class RateLimiter:
    """Allow a number of events per time window, across all callers.

    It is not per IP address: behind a tunnel or proxy every caller shares one
    address, and forwarded-address headers can be faked.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: deque[float] = deque()

    def hit(self) -> None:
        """Record an event, or raise 429 if the limit is reached."""
        now = time.monotonic()
        while self._events and self._events[0] <= now - self.window_seconds:
            self._events.popleft()

        if len(self._events) >= self.limit:
            retry_after = int(self._events[0] + self.window_seconds - now) + 1
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Please wait and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        self._events.append(now)

    def reset(self) -> None:
        self._events.clear()


login_limiter = RateLimiter(limit=10, window_seconds=5 * 60)


def _scrypt(password: str, salt: bytes) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=5)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    encoded = [base64.b64encode(p).decode() for p in (salt, _scrypt(password, salt))]
    return ":".join(encoded)


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, expected = (base64.b64decode(part) for part in stored.split(":"))
    except ValueError:
        return False
    return hmac.compare_digest(_scrypt(password, salt), expected)


def _sign(payload: str, secret: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def create_session(secret: str) -> str:
    expires = str(int(time.time()) + SESSION_SECONDS)
    return f"{expires}.{_sign(expires, secret)}"


def has_staff_session(request: Request) -> bool:
    secret = os.getenv(SESSION_SECRET_VAR)
    expires, _, signature = request.cookies.get(COOKIE_NAME, "").partition(".")
    if not secret or not hmac.compare_digest(
        _sign(expires, secret).encode(), signature.encode()
    ):
        return False
    # The signature matched, so this is a timestamp the server wrote.
    return int(expires) > time.time()


async def require_staff(request: Request) -> None:
    """App-wide dependency that rejects non-public routes without a session."""
    if (request.method, request.scope["path"]) in PUBLIC_ROUTES:
        return
    if not has_staff_session(request):
        raise HTTPException(status_code=401, detail="Staff login required.")


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


router = APIRouter(prefix="/auth")


@router.post("/login")
async def login(data: LoginRequest, request: Request, response: Response):
    stored_hash = os.getenv(PASSWORD_HASH_VAR)
    secret = os.getenv(SESSION_SECRET_VAR)
    if not stored_hash or not secret:
        raise HTTPException(
            status_code=503,
            detail="Staff login is not set up. Run set_staff_password.py.",
        )

    # Count the attempt first so parallel guesses cannot slip past the limit.
    login_limiter.hit()
    if not await run_in_threadpool(verify_password, data.password, stored_hash):
        raise HTTPException(status_code=401, detail="Incorrect password.")
    login_limiter.reset()

    forwarded_proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        COOKIE_NAME,
        create_session(secret),
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=forwarded_proto == "https",
    )
    return {"authenticated": True}


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="strict")
    return {"authenticated": False}


@router.get("/me")
async def me(request: Request):
    return {"authenticated": has_staff_session(request)}
