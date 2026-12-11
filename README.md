# MetaMate — Contextual Conversational Human-in-Loop AI Demo Agent

MetaMate joins live customer video calls, drives the real product via Playwright Chromium with glowing on-screen highlights, converses in Indian English (default), Nigerian English, Nigerian Pidgin, Yorùbá, Hausa, Igbo, and Hindi, escalates commercial/legal/complex questions to human specialists in the same room, and produces instant post-call analytics and Naira (₦) proposals.

## Architecture (Frontend & Backend Split)

### Frontend (`frontend/`)
- **`frontend/web`** — Next.js App Router UI:
  - Routes (`src/app/`): `/` landing + 3D orb, `/call/[id]` live call room, `/team` handoff & whisper console, `/setup` live 3D knowledge graph crawler, `/analytics` dashboard, and `/proposal/[callId]`.
  - Modular Call Room (`src/hooks/` & `src/components/call/`): `useCallVoice`, `useContinuousMic`, `CallHeader`, `CallStage`, `BrainViewPanel`, `CallControlsBar`, and `LiveKitRoomBridge`.
- **`frontend/orbit-crm`** — Fictional Nigerian B2B CRM demo target (`:3001`) with `data-testid` instrumentation and `/api/demo/reset`.

### Backend (`backend/`)
- **`backend/api`** — FastAPI + SQLModel async REST API (`calls`, `team`, `setup`, `analytics`), WebSocket runtime bridge (`runtime.py`), and Supabase Postgres integration (`db.py` with pooler fallback & `seed.py`).
- **`backend/agent`** — LiveKit Agents 1.9.1 worker, provider-agnostic LLM router (`groq` → `gemini` → `openrouter` → `anthropic` → `mock`), Playwright browser controller + CDP screencast + guardrails, Scout crawler, Spitch/Sarvam/Deepgram speech wrappers, Coach/Analyst/Deal Desk, and 25-scenario eval suite.

## Local Quickstart

1. **Ensure `.env` is in the repo root** (`MOCK_MODE=auto` works immediately with zero external LLM/LiveKit keys, and automatically upgrades to real services as keys are added).

2. **Start Orbit CRM Demo Target (`:3001`):**
   ```powershell
   cd frontend\orbit-crm
   npm run dev
   ```

3. **Start MetaMate FastAPI Backend (`:8000` or `:8001` if `:8000` is occupied):**
   ```powershell
   .\.venv\Scripts\python.exe backend\api\run_dev.py 8000
   ```
   This restarts the server when backend code changes. Don't use `uvicorn --reload` on Windows: after the first change it fails with `WinError 87` and stops accepting connections.

4. **Start MetaMate Web App (`:3000`):**
   ```powershell
   cd frontend\web
   npm run dev
   ```

5. *(Optional, when LiveKit + Speech/LLM keys are populated)* **Start LiveKit Worker:**
   ```powershell
   .\.venv\Scripts\python.exe backend\agent\main.py dev
   ```

## Meeting Scheduling

When a prospect asks to schedule a call, the agent offers open times and books the one they pick (`check_availability` → `schedule_call`).

- **Availability** = the teammate's weekly roster (`/setup`: work days, start, end, timezone) − busy times on their Google Calendar − meetings already booked in `meeting_bookings`, plus earlier bookings in `scheduled_meetings` and `followup_meetings` (read only; drafts and cancelled entries are ignored).
- **Google Calendar** is read with `GOOGLE_CALENDAR_API_KEY` (no service account). Each teammate's calendar must be public with at least "See only free/busy". An API key cannot create events, so the booking is stored in Postgres and an `.ics` invite is emailed via Resend or SMTP.
- Booked meetings are listed, and can be cancelled, on `/team`.

## Verification & Evaluation
```powershell
.\.venv\Scripts\mypy.exe backend\api backend\agent
.\.venv\Scripts\ruff.exe check backend\api backend\agent
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe backend\agent\eval\run_eval.py
```
