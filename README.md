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
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend\api --reload --loop app.loop:proactor_loop --port 8000
   ```
   Keep `--loop app.loop:proactor_loop` on Windows: with `--reload`, uvicorn otherwise uses an event loop that cannot launch Chromium, and calls show no product screen.

4. **Start MetaMate Web App (`:3000`):**
   ```powershell
   cd frontend\web
   npm run dev
   ```

5. *(Optional, when LiveKit + Speech/LLM keys are populated)* **Start LiveKit Worker:**
   ```powershell
   .\.venv\Scripts\python.exe backend\agent\main.py dev
   ```

## Verification & Evaluation
```powershell
.\.venv\Scripts\mypy.exe backend\api backend\agent
.\.venv\Scripts\ruff.exe check backend\api backend\agent
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\python.exe backend\agent\eval\run_eval.py
```
