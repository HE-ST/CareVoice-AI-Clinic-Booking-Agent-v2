import logging
import os
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Annotated

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from livekit import api as livekit_api
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from api.auth import (
    CODE_VALID_FOR,
    CurrentPatient,
    RateLimiter,
    check_access,
    current_patient,
    hash_login_code,
    new_login_code,
    read_session,
)
from api.auth import router as auth_router
from services.account_service import save_login_code
from services.booking_service import (
    book_appointment,
    cancel_appointment,
    check_appointment_availability,
    get_all_appointments,
    get_all_patients,
    get_available_doctors,
    get_patient_appointments,
    get_upcoming_appointments,
    reschedule_appointment,
)
from services.schedule_service import (
    add_leave,
    get_schedule,
    get_slots,
    remove_leave,
    set_hours,
)

# Load environment variables from the project root.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env.local")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("clinic-api")

app = FastAPI(
    title="Clinic AI Booking API",
    version="1.0.0",
    # Staff only, except for the routes listed in api/auth.py.
    dependencies=[Depends(check_access)],
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)
app.include_router(auth_router)

# Each voice call can use paid AI services, so limit how many can be started.
AGENT_NAME = "my-agent"
call_burst_limiter = RateLimiter(limit=10, window_seconds=60)
call_hourly_limiter = RateLimiter(limit=60, window_seconds=60 * 60)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://192.168.1.30:5173",
        "https://technical-cargo-texas-hung.trycloudflare.com",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- Request models ----------


class AvailabilityRequest(BaseModel):
    doctor_id: int
    start_time: datetime
    exclude_appointment_id: int | None = None


class BookingRequest(BaseModel):
    patient_name: str = Field(min_length=1, max_length=150)
    patient_phone: str = Field(min_length=5, max_length=20)
    doctor_id: int
    start_time: datetime


class PatientRequest(BaseModel):
    patient_phone: str = Field(min_length=5, max_length=20)


class CancelRequest(BaseModel):
    patient_phone: str = Field(min_length=5, max_length=20)


class RescheduleRequest(BaseModel):
    patient_phone: str = Field(min_length=5, max_length=20)
    new_start_time: datetime


class MyBookingRequest(BaseModel):
    doctor_id: int
    start_time: datetime


class MyRescheduleRequest(BaseModel):
    new_start_time: datetime


class Sitting(BaseModel):
    weekday: int = Field(ge=1, le=7)
    opens: time
    closes: time


class HoursRequest(BaseModel):
    hours: list[Sitting] = Field(max_length=28)


class LeaveRequest(BaseModel):
    # Leave empty for every doctor.
    doctor_id: int | None = None
    first_day: date
    last_day: date


def require_timezone(value: datetime):
    if value.tzinfo is None or value.utcoffset() is None:
        raise HTTPException(
            status_code=400,
            detail="Appointment time must include a timezone.",
        )
    return value


# ---------- Health ----------


@app.get("/")
async def root():
    return {
        "success": True,
        "message": "Clinic AI Booking API is running.",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}


# ---------- Doctors ----------


@app.get("/doctors")
async def doctors(specialty: str | None = None):
    try:
        result = await run_in_threadpool(
            get_available_doctors,
            specialty,
        )
        return result
    except Exception:
        logger.exception("Could not fetch doctors")
        raise HTTPException(
            status_code=500,
            detail="Could not fetch doctors.",
        ) from None


# ---------- Availability ----------


@app.post("/availability")
async def availability(data: AvailabilityRequest):
    start_time = require_timezone(data.start_time)

    try:
        result = await run_in_threadpool(
            check_appointment_availability,
            data.doctor_id,
            start_time,
            data.exclude_appointment_id,
        )
        return result
    except Exception:
        logger.exception("Availability check failed")
        raise HTTPException(
            status_code=500,
            detail="Could not check appointment availability.",
        ) from None


@app.get("/slots")
async def slots(
    doctor_id: int,
    first_day: date,
    days: Annotated[int, Query(ge=1, le=14)] = 7,
    exclude_appointment_id: int | None = None,
):
    """Free start times for each day, from the doctor's hours and bookings."""
    return await run_in_threadpool(
        get_slots, doctor_id, first_day, days, exclude_appointment_id
    )


# ---------- Doctors' hours and days off (staff) ----------


@app.get("/schedule")
async def schedule():
    return await run_in_threadpool(get_schedule)


@app.post("/doctors/{doctor_id}/hours")
async def save_hours(doctor_id: int, data: HoursRequest):
    sittings = [(s.weekday, s.opens, s.closes) for s in data.hours]
    return await run_in_threadpool(set_hours, doctor_id, sittings)


@app.post("/leave")
async def create_leave(data: LeaveRequest):
    return await run_in_threadpool(
        add_leave, data.doctor_id, data.first_day, data.last_day
    )


@app.post("/leave/{leave_id}/remove")
async def delete_leave(leave_id: int):
    return await run_in_threadpool(remove_leave, leave_id)


# ---------- Book appointment ----------


@app.post("/appointments")
async def create_appointment(data: BookingRequest):
    start_time = require_timezone(data.start_time)

    try:
        result = await run_in_threadpool(
            book_appointment,
            data.patient_name.strip(),
            data.patient_phone.strip(),
            data.doctor_id,
            start_time,
        )
        return result
    except Exception:
        logger.exception("Appointment booking failed")
        raise HTTPException(
            status_code=500,
            detail="Could not book appointment.",
        ) from None


# ---------- Find appointments ----------


@app.get("/appointments")
async def appointments(patient_phone: str):
    try:
        result = await run_in_threadpool(
            get_upcoming_appointments,
            patient_phone.strip(),
        )
        return result
    except Exception:
        logger.exception("Could not fetch appointments")
        raise HTTPException(
            status_code=500,
            detail="Could not fetch appointments.",
        ) from None


@app.get("/appointments/all")
async def all_appointments():
    try:
        result = await run_in_threadpool(
            get_all_appointments,
        )
        return result
    except Exception:
        logger.exception("Could not fetch all appointments")
        raise HTTPException(
            status_code=500,
            detail="Could not fetch all appointments.",
        ) from None


# ---------- Patients ----------


@app.get("/patients")
async def all_patients():
    try:
        result = await run_in_threadpool(
            get_all_patients,
        )
        return result
    except Exception:
        logger.exception("Could not fetch all patients")
        raise HTTPException(
            status_code=500,
            detail="Could not fetch patients.",
        ) from None


@app.post("/patients/{patient_id}/login-code")
async def create_login_code(patient_id: int):
    """Give staff a one-time code to pass on to a patient they have identified."""
    code = new_login_code()
    saved = await run_in_threadpool(
        save_login_code, patient_id, hash_login_code(code), CODE_VALID_FOR
    )
    if not saved:
        raise HTTPException(status_code=404, detail="Patient not found.")
    hours = int(CODE_VALID_FOR.total_seconds() // 3600)
    return {"code": code, "valid_hours": hours}


# ---------- A patient's own appointments ----------
# The patient always comes from the session, never from the request.


@app.get("/me/appointments")
async def my_appointments(patient: CurrentPatient):
    return await run_in_threadpool(get_patient_appointments, patient.patient_id)


@app.post("/me/appointments")
async def book_my_appointment(data: MyBookingRequest, patient: CurrentPatient):
    return await run_in_threadpool(
        book_appointment,
        patient.name,
        patient.phone,
        data.doctor_id,
        require_timezone(data.start_time),
    )


@app.post("/me/appointments/{appointment_id}/cancel")
async def cancel_my_appointment(appointment_id: int, patient: CurrentPatient):
    return await run_in_threadpool(cancel_appointment, appointment_id, patient.phone)


@app.post("/me/appointments/{appointment_id}/reschedule")
async def reschedule_my_appointment(
    appointment_id: int, data: MyRescheduleRequest, patient: CurrentPatient
):
    return await run_in_threadpool(
        reschedule_appointment,
        appointment_id,
        patient.phone,
        require_timezone(data.new_start_time),
    )


# ---------- Cancel appointment ----------


@app.post("/appointments/{appointment_id}/cancel")
async def cancel(
    appointment_id: int,
    data: CancelRequest,
):
    try:
        result = await run_in_threadpool(
            cancel_appointment,
            appointment_id,
            data.patient_phone.strip(),
        )
        return result
    except Exception:
        logger.exception("Appointment cancellation failed")
        raise HTTPException(
            status_code=500,
            detail="Could not cancel appointment.",
        ) from None


# ---------- Reschedule appointment ----------


@app.post("/appointments/{appointment_id}/reschedule")
async def reschedule(
    appointment_id: int,
    data: RescheduleRequest,
):
    new_start_time = require_timezone(data.new_start_time)

    try:
        result = await run_in_threadpool(
            reschedule_appointment,
            appointment_id,
            data.patient_phone.strip(),
            new_start_time,
        )
        return result
    except Exception:
        logger.exception("Appointment rescheduling failed")
        raise HTTPException(
            status_code=500,
            detail="Could not reschedule appointment.",
        ) from None


# ---------- LiveKit token and agent dispatch ----------


@app.post("/token")
async def create_token(request: Request):
    # The voice agent trusts these attributes, so they come from the session.
    if read_session(request).role == "patient":
        patient = await current_patient(request)
        participant_name = patient.name
        attributes = {
            "role": "patient",
            "patient_name": patient.name,
            "patient_phone": patient.phone,
        }
    else:
        participant_name = "Clinic staff"
        attributes = {"role": "staff"}

    api_key = os.getenv("LIVEKIT_API_KEY")
    api_secret = os.getenv("LIVEKIT_API_SECRET")
    livekit_url = os.getenv("LIVEKIT_URL")

    if not api_key or not api_secret or not livekit_url:
        raise HTTPException(
            status_code=500,
            detail="LiveKit environment configuration is incomplete.",
        )

    call_burst_limiter.hit()
    call_hourly_limiter.hit()

    room_name = f"clinic-call-{uuid.uuid4().hex[:12]}"
    identity = f"{attributes['role']}-{uuid.uuid4().hex[:8]}"

    lkapi = livekit_api.LiveKitAPI(
        url=livekit_url,
        api_key=api_key,
        api_secret=api_secret,
    )

    try:
        # Create a room for this browser call.
        await lkapi.room.create_room(
            livekit_api.CreateRoomRequest(
                name=room_name,
                empty_timeout=300,
                max_participants=5,
            )
        )

        # Dispatch the registered AI receptionist.
        await lkapi.agent_dispatch.create_dispatch(
            livekit_api.CreateAgentDispatchRequest(
                agent_name=AGENT_NAME,
                room=room_name,
            )
        )

        # Generate a token for the browser participant.
        token = (
            livekit_api.AccessToken(api_key, api_secret)
            .with_identity(identity)
            .with_name(participant_name)
            .with_attributes(attributes)
            .with_grants(
                livekit_api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                    can_update_own_metadata=False,
                )
            )
            .with_ttl(timedelta(hours=1))
            .to_jwt()
        )

        return {
            "token": token,
            "url": livekit_url,
            "room": room_name,
            "identity": identity,
        }

    except Exception:
        logger.exception("LiveKit room or agent dispatch failed")
        raise HTTPException(
            status_code=502,
            detail="Could not start the AI voice session.",
        ) from None

    finally:
        await lkapi.aclose()
