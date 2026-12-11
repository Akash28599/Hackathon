# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

MetaMate: an AI product-demo agent that runs a live call with a prospect, drives the real product in a Playwright browser streamed into the call, answers in Nigerian English, Pidgin, Yorùbá, Hausa, Igbo, and Hindi, hands off to human teammates, and produces post-call analytics and Naira proposals. It was built for a 24-hour hackathon.

`AGENTS.md` is the original build spec. It covers product rules, agent roles, guardrails, the data model, and milestones. Its "Repository structure" section is out of date: the code lives in `frontend/` and `backend/`, not `apps/` and `services/`. The rules it sets still apply:
- Never invent features, prices, discounts, customers, or statistics. Answer only from the product map and approved FAQ, and route discounts, contracts, legal questions, and roadmap dates to a human.
- `DEMO_PASS` and other secrets must never reach an LLM prompt, a log, a transcript, or the UI. Only `NEXT_PUBLIC_*` values may reach the browser. Keep `.env.example` in sync with `.env`, names only.
- Keep `docs/DISCLOSURE.md` updated when adding an external library or API.
- Never block on a missing key (see `MOCK_MODE` below).

## Commands

Run all commands from the repo root on Windows/PowerShell, using the root `.venv`. The `.env` file is in the repo root, and both Python packages load it from there.

```powershell
# Services (each in its own terminal)
cd frontend\orbit-crm; npm run dev                      # demo target product, :3001
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend\api --reload --loop app.loop:proactor_loop --port 8000   # keep --loop: without it Playwright cannot launch Chromium on Windows
cd frontend\web; npm run dev                            # MetaMate UI, :3000
.\.venv\Scripts\python.exe backend\agent\main.py dev    # optional LiveKit worker (needs LiveKit keys)

# Checks
.\.venv\Scripts\ruff.exe check backend\api backend\agent
.\.venv\Scripts\mypy.exe backend\api backend\agent      # strict mode
.\.venv\Scripts\pytest.exe -v
.\.venv\Scripts\pytest.exe backend\agent\tests\test_agent_and_tools.py::test_guardrail_blocks_destructive_actions
.\.venv\Scripts\python.exe backend\agent\eval\run_eval.py   # 25-scenario eval (docs/EVAL.md)

# Frontend (inside frontend\web or frontend\orbit-crm)
npm run typecheck
npm run lint
```

`pyproject.toml` configures ruff, mypy, and pytest (`pythonpath = backend/api, backend`, `asyncio_mode = auto`). Python dependencies are pinned in `backend/api/requirements*.txt` and `backend/agent/requirements.txt`.

## Architecture

### Two Python packages, two import roots
- `backend/api` → package `app` (FastAPI + SQLModel async, Supabase Postgres).
- `backend/agent` → package `agent` (LLM router, agents, Playwright browser, speech, crawler).

The API imports agent code directly (`from agent...`). `app/runtime.py`, `agent/main.py`, and `agent/eval/run_eval.py` each insert `backend/` into `sys.path` so this works without packaging. Keep `app` and `agent` as separate top-level names, because isort treats both as first-party.

### Two call runtimes share one conversation core
`agent/agents/session_runner.py:ConversationSession` is the turn engine. It handles a prospect message, routes it to MetaMate or Ava, runs the LLM with tools, executes those tools on the browser, runs Coach in the background, and synthesizes TTS. Three callers use it:
1. **In-process WebSocket path, the main demo path.** `app/runtime.py:CallRuntimeManager`, created in `app/main.py:create_app()`, owns one `ConversationSession` per call. The browser call room (`frontend/web/src/app/call/[id]/page.tsx`) connects to `/ws/call/{call_id}` (the dispatch is in `app/routers/calls.py`) and sends `prospect.message`, `language.set`, `voice.set`, `interpreter.toggle`, `turn.cancel`, `voice.played`, `prospect.speaking`, `remote.click` (buyer co-browsing clicks), and `human.request`. It receives events, screen frames (base64), and TTS audio. Mic audio goes separately to `/ws/stt` or `/api/stt/transcribe` (`app/routers/stt.py`). `end_call_session()` writes the report (`agents/analyst.py`) and the proposal (`agents/deal_desk.py`) and resets the demo sandbox.
2. **LiveKit worker.** `agent/main.py` uses the LiveKit Agents `AgentSession` with `MetaMateLiveKitAgent`/`AvaLiveKitAgent`, publishes the Playwright screencast as the video track `metamate-screen`, and fetches setup from the API's `/api/setup`. Events go out on the data topic `metamate.events`, and human commands come in on `metamate.commands`.
3. **The eval suite** (`agent/eval/run_eval.py`).

A change to turn behavior usually belongs in `ConversationSession` or `tools/demo_tools.py`, so that every caller gets it.

`agent/demo_progress.py` tracks what the prospect actually *heard* for each product-map feature, separately from the chat history, so an interrupted walkthrough resumes from where it was cut off. On the WebSocket path, a line counts as heard only when the browser sends `voice.played`; a `turn.cancel` marks every unacknowledged line as cut off. Callers with no browser (the eval, LiveKit, runs without TTS) mark lines heard as soon as they are sent.

**Human handoff and Interpreter Mode.** Once a teammate joins (`state.active_agent == "human"`), the AI stays silent unless addressed ("MetaMate, …", "Hey Ava"). If the prospect then speaks a non-English language, Interpreter Mode turns on automatically and `_interpret_turn` translates between the prospect's language and `state.team_language`. It turns off again whenever the AI takes back the lead. Team Console commands (`show_feature`, `transfer_to_*`, `interpreter_toggle`, `say`) go through `ConversationSession.handle_human_command`.

### LLM and mock mode
`agent/llm.py:LLMRouter.complete_turn()` tries providers in this order: `LLM_PROVIDER`, then groq, gemini, openrouter, and anthropic. It skips any provider without a key, and on an error or 429 it falls through to the next one. Groq, Gemini, and OpenRouter use the OpenAI-compatible client. Anthropic uses its own SDK, with optional Azure Foundry. The provider order comes from `agent/config.py:AgentConfig.available_llm_providers()`. `NVIDIA_API_KEY`/`NVIDIA_LLM_MODEL` are read into `AgentConfig`, but no NVIDIA provider is wired into `LLMRouter`. `STT_PROVIDER=nvidia` still uses Deepgram for WebSocket STT, and the code logs a warning about it.

`MOCK_MODE` takes `auto`, `on`, or `off`:
- `auto` appends the rule-based `MockLLM` as the last provider, and mocks any service whose key is empty (speech, Slack, calendar, LiveKit).
- `on` mocks everything.

This is why the whole app runs with no external keys. When adding a service, keep that property: give it a mock and one startup warning. The API has a parallel `Settings` in `app/config.py`, with `mocked_services()` shown at `/health`.

### Agents and tools
- **Speaking agents:** MetaMate (demo lead) and Ava (sales/pricing). Prompt builders are in `agents/metamate.py` and `agents/ava.py`.
- **Silent agents:**
  - Coach (`coach.py`) runs per turn and sends hints to the agent and to the team console.
  - Analyst and Deal Desk run after the call.
- **Tools:** schemas and the executor are in `tools/demo_tools.py`, with Pydantic validation and `TOOL_SCHEMAS`. Handoff routing is in `tools/handoff.py` and covers routing rules, calendar free/busy across multiple calendars, Slack, Microsoft Teams (an Adaptive Card with a "Join Live Call" button, sent to `TEAMS_WEBHOOK_URL`), and LiveKit tokens/invite codes. Product-map lookup is in `tools/knowledge.py`.
- **Browser:**
  - `browser/controller.py` runs Chromium at 1280×720 with a CDP screencast.
  - `skills.py` holds fixed feature skills driven by `data-testid`.
  - `locate.py` builds a numbered element list for free-form actions.
  - `dynamic_planner.py` is the text-to-UI planner.
  - `guardrail.py` blocks destructive actions in code, not in the LLM.
  - `highlight.py` draws the on-page glow and captions.
- **Shared state:** `agent/state.py` holds `CallState`, plus `EventBus` (pub/sub that fans out to the WebSocket, LiveKit data, and the DB) and `mask_pii`.
- **Crawler:** `crawler/crawl.py` and `build_map.py` implement zero-setup product learning. The flow is URL → product map JSON, which is used by `/api/setup/crawl` and `/ws/setup/crawl` and visualized on `/setup`.
- **Speech:** `speech/language_router.py` picks STT/TTS per language: Deepgram/Cartesia/ElevenLabs for English, Spitch for Yoruba/Hausa/Igbo, and Sarvam for Hindi.

### Database
`app/db.py:DatabaseManager` connects to `DATABASE_URL` and falls back to `DATABASE_POOLER_URL`. On startup it runs `ensure_schema` (create_all plus seeding from `app/seed.py`, which also holds `ORBIT_PRODUCT_MAP`). The models are in `app/models.py`. The DB is remote (Seoul), so writes are batched or async and must never block the voice loop. The browser never talks to the DB directly. The test fixture `sample_settings` in `backend/api/tests/conftest.py` uses `.invalid` DB hosts, so tests never reach Supabase. Build new API tests on it.

### Admin auth
`app/auth.py` guards the admin console (Setup, Team Console, Analytics, the call list) using `ADMIN_EMAIL`/`ADMIN_PASSWORD`. `POST /api/admin/login` returns a stateless HMAC-signed bearer token that expires after `ADMIN_SESSION_HOURS`. Protect a route with `Depends(require_admin)`. The `setup` and `team` routers apply it to the whole router, and `analytics` applies it per route. In `calls`, only the `GET /api/calls` list is protected. Every other call route, and the call socket `/ws/call/{id}`, stays open, because prospects and invited teammates use them. WebSockets take the token from the `?token=` query parameter, because browsers cannot set headers on them. On the frontend, `apiFetch` adds the header and `adminWsUrl` adds the query parameter. The LiveKit worker logs in itself before fetching `/api/setup`. After a call, `app/report_email.py` emails the report to `ADMIN_REPORT_EMAILS`, or to `ADMIN_EMAIL` if that is empty. It sends through Resend if configured, otherwise through SMTP, and otherwise only logs it.

### Frontends (Next.js 16, React 19, Tailwind 4)
`frontend/web/AGENTS.md` warns that this Next.js version has breaking changes. Read `node_modules/next/dist/docs/` before writing Next.js code, and leave the auto-generated block in that file alone.
- **`frontend/web`** is the MetaMate UI. API access goes through `src/lib/api.ts` (`apiFetch`, `wsUrl`, and `NEXT_PUBLIC_API_URL`, which defaults to `:8000`). The `LANGUAGES` list is in that file too. Call-room logic is in `src/hooks/useCallVoice.ts` (TTS playback queue with a browser `speechSynthesis` fallback) and `useContinuousMic.ts` (mic → STT).
- **`frontend/orbit-crm`** is the fictional demo product that the agent drives. Its own `src/app/api/*` routes proxy to the FastAPI `/api/crm/*` router through `src/lib/backend-proxy.ts`. The proxy tries `ORBIT_API_URL`, then `API_URL`, then `:8001`, then `:8000`. Leads and deals are persisted in Postgres, and `/api/demo/reset` restores the seed data. Browser skills locate elements by `data-testid`, so keep those attributes stable when editing the UI.
