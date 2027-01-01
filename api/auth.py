"""Staff and patient logins: passwords, signed session cookies and rate limits."""

import base64
import hashlib
import hmac
import os
import secrets
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from starlette.concurrency import run_in_threadpool

from services import account_service

PASSWORD_HASH_VAR = "STAFF_PASSWORD_HASH"
SESSION_SECRET_VAR = "STAFF_SESSION_SECRET"
MIN_PASSWORD_LENGTH = 12

COOKIE_NAME = "clinic_session"
SESSION_SECONDS = 8 * 60 * 60

# Easy to read aloud: no 0/O, 1/I/L or U/V mix-ups.
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTWXYZ23456789"
CODE_LENGTH = 8
CODE_VALID_FOR = timedelta(hours=24)

# Every route not listed here needs a staff session, so new routes are locked
# by default.
PUBLIC_ROUTES = {
    ("GET", "/"),
    ("GET", "/health"),
    ("GET", "/auth/me"),
    ("POST", "/auth/login"),
    ("POST", "/auth/logout"),
    ("POST", "/auth/patient/login"),
    ("POST", "/auth/patient/signup"),
    ("POST", "/auth/patient/redeem"),
}
SHARED_ROUTES = {
    ("GET", "/doctors"),
    ("GET", "/slots"),
    ("POST", "/availability"),
    ("POST", "/token"),
}
PATIENT_PREFIX = "/me/"


class RateLimiter:
    """Allow a number of events per time window for each key.

    Keys are never IP addresses: behind a tunnel or proxy every caller shares
    one address, and forwarded-address headers can be faked.
    """

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._events: defaultdict[str, deque[float]] = defaultdict(deque)

    def hit(self, key: str = "") -> None:
        """Record an event, or raise 429 if the limit is reached."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        if len(self._events) > 1000:
            for old in [k for k, e in self._events.items() if not e or e[-1] <= cutoff]:
                del self._events[old]

        events = self._events[key]
        while events and events[0] <= cutoff:
            events.popleft()
        if len(events) >= self.limit:
            retry_after = int(events[0] + self.window_seconds - now) + 1
            raise HTTPException(
                status_code=429,
                detail="Too many attempts. Please wait and try again.",
                headers={"Retry-After": str(retry_after)},
            )
        events.append(now)

    def reset(self, key: str = "") -> None:
        self._events.pop(key, None)


login_limiter = RateLimiter(limit=10, window_seconds=5 * 60)
# Per phone number, so one patient cannot lock out the others.
patient_phone_limiter = RateLimiter(limit=10, window_seconds=15 * 60)
patient_total_limiter = RateLimiter(limit=100, window_seconds=5 * 60)
signup_limiter = RateLimiter(limit=30, window_seconds=60 * 60)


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


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()[:16]


@dataclass(frozen=True)
class Session:
    role: str
    patient_id: int = 0
    # Ties a patient session to their password, so a reset ends old sessions.
    password_tag: str = "0"


@dataclass(frozen=True)
class Patient:
    patient_id: int
    name: str
    phone: str


def create_session(secret: str, session: Session) -> str:
    expires = int(time.time()) + SESSION_SECONDS
    payload = f"{session.role}.{session.patient_id}.{session.password_tag}.{expires}"
    return f"{payload}.{_sign(payload, secret)}"


def read_session(request: Request) -> Session | None:
    secret = os.getenv(SESSION_SECRET_VAR)
    payload, _, signature = request.cookies.get(COOKIE_NAME, "").rpartition(".")
    if not secret or not hmac.compare_digest(
        _sign(payload, secret).encode(), signature.encode()
    ):
        return None
    # The signature matched, so the server wrote this payload.
    role, patient_id, password_tag, expires = payload.split(".")
    if int(expires) <= time.time():
        return None
    return Session(role, int(patient_id), password_tag)


async def check_access(request: Request) -> None:
    """App-wide dependency that decides who may use each route."""
    path = request.scope["path"]
    route = (request.method, path)
    if route in PUBLIC_ROUTES:
        return
    session = read_session(request)
    if session is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    if route in SHARED_ROUTES:
        return
    needed = "patient" if path.startswith(PATIENT_PREFIX) else "staff"
    if session.role != needed:
        raise HTTPException(status_code=403, detail="This login cannot do that.")


async def load_patient(session: Session | None) -> Patient | None:
    if session is None or session.role != "patient":
        return None
    account = await run_in_threadpool(account_service.get_account, session.patient_id)
    if account is None or _digest(account["password_hash"]) != session.password_tag:
        return None
    return Patient(account["patient_id"], account["name"], account["phone"])


async def current_patient(request: Request) -> Patient:
    patient = await load_patient(read_session(request))
    if patient is None:
        raise HTTPException(status_code=401, detail="Please log in.")
    return patient


CurrentPatient = Annotated[Patient, Depends(current_patient)]


def get_secret() -> str:
    secret = os.getenv(SESSION_SECRET_VAR)
    if not secret:
        raise HTTPException(
            status_code=503,
            detail="Login is not set up. Run set_staff_password.py.",
        )
    return secret


def set_session_cookie(request: Request, response: Response, session: Session) -> None:
    forwarded_proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    response.set_cookie(
        COOKIE_NAME,
        create_session(get_secret(), session),
        max_age=SESSION_SECONDS,
        httponly=True,
        samesite="strict",
        secure=forwarded_proto == "https",
    )


router = APIRouter(prefix="/auth")


# ---------- Staff ----------


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=200)


@router.post("/login")
async def login(data: LoginRequest, request: Request, response: Response):
    get_secret()
    stored_hash = os.getenv(PASSWORD_HASH_VAR)
    if not stored_hash:
        raise HTTPException(
            status_code=503,
            detail="Staff login is not set up. Run set_staff_password.py.",
        )

    # Count the attempt first so parallel guesses cannot slip past the limit.
    login_limiter.hit()
    if not await run_in_threadpool(verify_password, data.password, stored_hash):
        raise HTTPException(status_code=401, detail="Incorrect password.")
    login_limiter.reset()

    set_session_cookie(request, response, Session("staff"))
    return {"role": "staff"}


# ---------- Patients ----------

Phone = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[6-9][0-9]{9}$")
]
PersonName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=2,
        max_length=100,
        pattern=r"^[^\W\d_][^\d_<>{}\[\]\n\r]*$",
    ),
]
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=200)]


class PatientLoginRequest(BaseModel):
    phone: Phone
    password: str = Field(min_length=1, max_length=200)


class SignupRequest(BaseModel):
    name: PersonName
    phone: Phone
    password: NewPassword


class RedeemRequest(BaseModel):
    phone: Phone
    code: str = Field(min_length=1, max_length=20)
    password: NewPassword


def _start_patient_session(request: Request, response: Response, account: dict) -> dict:
    set_session_cookie(
        request,
        response,
        Session("patient", account["patient_id"], _digest(account["password_hash"])),
    )
    return {"role": "patient", "name": account["name"], "phone": account["phone"]}


# Checked when a phone number has no account, so both cases take equally long.
_UNUSED_HASH = ":".join([base64.b64encode(b"0" * n).decode() for n in (16, 64)])


@router.post("/patient/login")
async def patient_login(
    data: PatientLoginRequest, request: Request, response: Response
):
    get_secret()
    patient_total_limiter.hit()
    patient_phone_limiter.hit(data.phone)
    account = await run_in_threadpool(account_service.get_account_by_phone, data.phone)
    stored_hash = account["password_hash"] if account else _UNUSED_HASH
    matches = await run_in_threadpool(verify_password, data.password, stored_hash)
    if account is None or not matches:
        raise HTTPException(
            status_code=401, detail="Phone number or password is incorrect."
        )
    patient_phone_limiter.reset(data.phone)
    return _start_patient_session(request, response, account)


@router.post("/patient/signup")
async def patient_signup(data: SignupRequest, request: Request, response: Response):
    get_secret()
    signup_limiter.hit()
    password_hash = await run_in_threadpool(hash_password, data.password)
    name = " ".join(data.name.split())
    account = await run_in_threadpool(
        account_service.create_account, name, data.phone, password_hash
    )
    if account is None:
        raise HTTPException(
            status_code=409,
            detail=(
                "The clinic already has this phone number. Log in, or ask "
                "reception for a login code."
            ),
        )
    return _start_patient_session(request, response, account)


def hash_login_code(code: str) -> str:
    cleaned = "".join(c for c in code.upper() if c.isalnum())
    return _sign(f"login-code:{cleaned}", get_secret())


def new_login_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


@router.post("/patient/redeem")
async def patient_redeem(data: RedeemRequest, request: Request, response: Response):
    code_hash = hash_login_code(data.code)
    patient_total_limiter.hit()
    patient_phone_limiter.hit(data.phone)
    password_hash = await run_in_threadpool(hash_password, data.password)
    account = await run_in_threadpool(
        account_service.redeem_login_code, data.phone, code_hash, password_hash
    )
    if account is None:
        raise HTTPException(
            status_code=401,
            detail="That code is wrong or has expired. Ask reception for a new one.",
        )
    patient_phone_limiter.reset(data.phone)
    return _start_patient_session(request, response, account)


# ---------- Both ----------


@router.post("/logout")
async def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, httponly=True, samesite="strict")
    return {"role": None}


@router.get("/me")
async def me(request: Request):
    session = read_session(request)
    if session and session.role == "staff":
        return {"role": "staff"}
    patient = await load_patient(session)
    if patient:
        return {"role": "patient", "name": patient.name, "phone": patient.phone}
    return {"role": None}
