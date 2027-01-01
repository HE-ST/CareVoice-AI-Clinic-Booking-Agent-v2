# CareVoice AI – Clinic Appointment Booking Agent

CareVoice AI is an AI-powered clinic appointment booking system that helps patients interact with a virtual receptionist through voice conversations. It supports doctor discovery, appointment availability checks, booking, cancellation and rescheduling.

The project combines LiveKit Agents, Python, PostgreSQL, Google Calendar and a React-based dashboard to simplify clinic appointment management.

## Features

- **AI Voice Receptionist:** Conversational voice assistant for clinic-related queries.
- **Doctor Search:** Find doctors by name and specialty.
- **Appointment Availability:** Check available appointment slots.
- **Appointment Booking:** Book appointments through voice interaction.
- **Appointment Cancellation:** Cancel existing appointments.
- **Appointment Rescheduling:** Change an existing appointment.
- **Google Calendar Integration:** Synchronize appointments with Google Calendar.
- **Patient Management:** View and manage patient information.
- **One Login Page:** Patients sign up and log in with their phone number; staff use the shared clinic password.
- **Staff Dashboard:** Manage all appointments and patients.
- **Patient Dashboard:** Patients see, book, move and cancel only their own appointments.
- **Doctor Timing:** Staff set each doctor's weekly hours and days off. Voice and website bookings both follow them. A new doctor cannot be booked until their hours are set.
- **Call Popup:** Start a voice call from either dashboard. The receptionist knows which patient is logged in.
- **Hindi and English Calls:** The receptionist speaks Hinglish by default and switches to English when the caller does.
- **REST API:** Backend endpoints for appointment and clinic operations.

## Technology Stack

| Component | Technology |
|---|---|
| AI Voice Agent | LiveKit Agents |
| Backend | Python, FastAPI |
| Frontend | React, TypeScript, Vite |
| Database | PostgreSQL |
| Voice Communication | LiveKit |
| Speech-to-Text | AssemblyAI |
| Text-to-Speech | Cartesia (Hindi and English) |
| Language Model | Google Gemma |
| Calendar Integration | Google Calendar API |
| Icons | Lucide React |

## Project Structure

```text
CareVoice-AI-Clinic-Booking-Agent/
│
├── api/                    # FastAPI backend
├── database/               # Database schema and scripts
├── frontend/               # React frontend
├── services/               # Business logic and integrations
├── src/
│   └── agent.py             # LiveKit voice agent
│
├── tests/                   # Tests
├── .env.example             # Environment variable template
├── .gitignore
├── pyproject.toml
├── uv.lock
└── README.md
```

## System Architecture

1. Patient interacts with the voice assistant through the web interface.
2. LiveKit handles real-time voice communication.
3. The AI agent processes the conversation and identifies the patient's request.
4. Python backend services communicate with PostgreSQL.
5. Appointment operations are synchronized with Google Calendar.
6. The React dashboard displays relevant clinic and appointment information.

## Prerequisites

- Python and `uv`
- Node.js and npm
- PostgreSQL
- LiveKit account and API credentials
- Google Cloud project with Google Calendar API enabled
- Required speech and AI service credentials

## Installation and Setup

### 1. Clone the repository

```bash
git clone https://github.com/HE-ST/CareVoice-AI-Clinic-Booking-Agent.git
cd CareVoice-AI-Clinic-Booking-Agent
```

### 2. Configure environment variables

Create your local environment file using the example:

```bash
copy .env.example .env.local
```

Add your actual credentials to the local environment file. Never commit API keys, passwords, OAuth tokens or private credentials.

### 3. Set up the Python environment

```bash
uv sync
```

### 4. Configure PostgreSQL

Create the PostgreSQL database and execute the database schema scripts provided in the `database/` directory.

Configure the database connection using the environment variables required by the backend.

If your database is older than the patient login or doctor timing features, add their tables. Existing doctors start with Monday to Saturday, 9 to 12 and 1 to 7. This is safe to run more than once:

```bash
uv run python database/migrate.py
```

### 5. Set the staff password and start the backend API

Set a shared staff password (at least 12 characters). Patient logins need this step too:

```bash
uv run python set_staff_password.py
```

Run it again to change the password, which also logs everyone out. Restart the API afterwards.

```bash
uv run uvicorn api.main:app --host 127.0.0.1 --port 8000 --reload
```


### 6. Start the frontend

Create `frontend/.env`:

```text
VITE_API_BASE=/api
VITE_TOKEN_URL=/api/token
```

The Vite dev server forwards `/api` to `http://127.0.0.1:8000`. If you host the built site elsewhere, set up the same forwarding there.

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Open the local URL displayed by Vite in your browser.

### 7. Start the LiveKit voice agent

Open another terminal in the project root:

```bash
uv run python src/agent.py dev
```

Configure the required LiveKit, AI model and speech service credentials before starting the agent.

## API Endpoints

| Endpoint | Purpose | Access |
|---|---|---|
| `GET /health` | Check API health | Public |
| `POST /auth/login` | Staff login | Public |
| `POST /auth/patient/login`, `/signup`, `/redeem` | Patient login, new account, clinic code | Public |
| `POST /auth/logout`, `GET /auth/me` | Session | Public |
| `GET /doctors`, `GET /slots`, `POST /availability` | Doctors, their hours and free times | Any login |
| `GET /schedule`, `POST /doctors/{id}/hours` | See and change doctors' hours | Staff |
| `POST /leave`, `POST /leave/{id}/remove` | Add and remove days off | Staff |
| `POST /token` | Start a voice call (10 a minute, 60 an hour) | Any login |
| `GET /me/appointments`, `POST /me/appointments` | See and book own appointments | Patient |
| `POST /me/appointments/{id}/cancel`, `/reschedule` | Change own appointments | Patient |
| `GET /appointments/all`, `GET /patients` | All appointments and patients | Staff |
| `GET /appointments`, `POST /appointments` | Find or book for a patient | Staff |
| `POST /appointments/{id}/cancel`, `/reschedule` | Change any appointment | Staff |
| `POST /patients/{id}/login-code` | One-time login code for a patient | Staff |

New endpoints need a staff login unless they are listed in `PUBLIC_ROUTES` or `SHARED_ROUTES` in `api/auth.py`, or start with `/me/`.

A patient the clinic already knows cannot sign up with their phone number alone. Staff create a login code for them on the Patients page, after checking who they are. The same code resets a forgotten password.

## Tests

```bash
uv run pytest
```

Set `TEST_DATABASE_URL` to an empty, throwaway PostgreSQL database to also run the database tests. They erase it first.

Only `tests/` is collected. The `test_*.py` scripts in the project root write to the real database and Google Calendar.

## Security Notes

- Never upload `.env` or `.env.local`.
- Never commit Google OAuth credentials or token files.
- Keep LiveKit API secrets private.
- Use HTTPS for any public deployment so the staff password and session cookie are encrypted.
- New phone numbers are not verified by SMS. Add that before using real patient data, so nobody can register a number that is not theirs.

## Project Purpose

CareVoice AI demonstrates how conversational AI, real-time voice communication, database management and calendar integration can be combined to automate clinic appointment workflows.

## Author

**Hemant Gehlot**

GitHub: https://github.com/HE-ST
