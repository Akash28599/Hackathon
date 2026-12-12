# MetaMate — External Libraries, APIs, and AI-Generated Components Disclosure

This document tracks all external libraries, third-party APIs/services, and AI-assisted/generated components used in MetaMate.

## External Services & APIs

| Service / API | Purpose | Milestone | Notes |
|---|---|---|---|
| Supabase Postgres (`ap-northeast-2`) | Primary PostgreSQL database (14 tables, RLS enabled, direct/pooler fallback) | M1–M14 | Backend-only connection; never exposed to browser |
| LiveKit Cloud & LiveKit Agents | Real-time WebRTC rooms, voice pipeline, data channels, screen-share video track | M2–M14 | Automatic local WebSocket bridge when `LIVEKIT_*` keys are empty (`MOCK_MODE=auto`) |
| Groq / Gemini / OpenRouter / Anthropic (incl. Azure AI Foundry) | Provider-agnostic LLM brain with automatic fallback chain | M3–M14 | Supports Azure AI Foundry `/anthropic` (`claude-haiku-5-5`, `claude-sonnet-5-5`) plus `MockLLM` fallback |
| Deepgram / Cartesia / ElevenLabs | English & Pidgin STT/TTS | M3–M14 | Optional; captions/browser Web Speech fallback when empty |
| Spitch API | Yoruba (`yo`), Hausa (`ha`), Igbo (`ig`) STT & TTS | M12 | Custom LiveKit plugin wrapper + `livekit-plugins-spitch` |
| Sarvam AI | Hindi (`hi-IN`) STT & TTS | M12 | Custom LiveKit plugin wrapper + `livekit-plugins-sarvam` |
| Google Calendar API (API key) | Read-only `freeBusy` / `events.list` on teammates' public calendars; bookings are stored in Postgres and invites sent by email (.ics) | M7 | Team roster hours + booked meetings when no key is set |
| Slack Incoming Webhooks | Block Kit handoff briefing cards with "Join call" action | M7 | Mock card logged & displayed in `/team` when webhook empty |
| Resend / Langfuse (optional) | Transactional follow-up email & LLM observability | M10 | Configured via env vars |

## Python Libraries (`backend/api` & `backend/agent`)

| Package | Version | Purpose |
|---|---|---|
| `fastapi` | `0.166.0` | HTTP & WebSocket API server |
| `uvicorn[standard]` | `0.56.0` | ASGI server |
| `sqlmodel` | `0.0.50` | ORM models |
| `sqlalchemy[asyncio]` | `2.1.10` | Async Postgres engine and pooling |
| `asyncpg` | `0.32.0` | Async PostgreSQL driver |
| `pydantic-settings` | `2.16.4` | Typed `.env` settings |
| `python-dotenv` | `1.2.4` | Environment loading |
| `httpx` | `0.29.0` | Async HTTP client & FastAPI ASGI tests |
| `livekit` | `1.2.1` | LiveKit RTC SDK (`VideoSource`, `VideoFrame`, `Room`) |
| `livekit-api` | `2.0.1` | Signed LiveKit JWT access token generation |
| `livekit-agents` | `1.9.1` | Voice agent runtime (`AgentServer`, `AgentSession`, `Agent`, `@function_tool`) |
| `livekit-plugins-silero` | `1.9.1` | Silero VAD turn-taking |
| `livekit-plugins-turn-detector` | `1.9.1` | Turn detection |
| `livekit-plugins-openai` / `groq` / `anthropic` / `google` | `1.9.1` | LLM plugins |
| `livekit-plugins-deepgram` / `cartesia` / `elevenlabs` / `spitch` / `sarvam` | `1.9.1` | Speech plugins |
| `playwright` | `1.65.3` | Chromium headless automation, CDP screencast, PDF export, and Scout crawler |
| `openai` | `3.66.0` | OpenAI-compatible client for Groq / OpenRouter / Gemini |
| `anthropic` | `1.17.0` | Anthropic SDK with prompt caching |
| `google-genai` | `3.9.0` | Gemini client |
| `google-auth` | `2.63.4` | Dependency of the Gemini client (no Google service account is used) |
| `spitch` | `1.54.0` | Spitch West African speech SDK |
| `beautifulsoup4` | `4.15.0` | HTML parsing helper |
| `pillow` / `numpy` | `13.0.0` / `2.4.6` | Screencast JPEG-to-RGBA frame conversion |
| `pytest` / `pytest-asyncio` / `ruff` / `mypy` | `9.2.0` / `1.5.0` / `0.17.6` / `2.4.1` | Verification, linting, and strict type checking |

## JavaScript / TypeScript Libraries (`frontend/web` & `frontend/orbit-crm`)

| Package | Version | Purpose |
|---|---|---|
| `next` / `react` / `react-dom` | `16.5.1` / `19.3.1` | App Router web applications |
| `three` / `@react-three/fiber` / `@react-three/drei` / `@react-three/postprocessing` / `postprocessing` | `0.187.0` / `9.8.2` / `10.7.9` / `3.2.2` / `6.39.6` | Audio-reactive 3D MetaMate/Ava orb with bloom |
| `react-force-graph-3d` | `1.29.3` | Interactive 3D knowledge graph on `/setup` |
| `livekit-client` / `@livekit/components-react` | `2.26.3` / `2.9.26` | WebRTC live call client |
| `recharts` | `3.11.3` | Revenue impact & intent charts on `/analytics` |
| `zustand` / `@tanstack/react-query` | `5.1.0` / `5.108.7` | Client & server state |
| `framer-motion` / `lucide-react` / `tailwindcss` | `15.0.2` / `1.89.0` / `4.3.5` | UI motion, icons, and styling |

## AI-Generated Components

| Component | Description |
|---|---|
| `backend/api/app/*` | FastAPI backend, 14-table SQLModel schema, WebSocket runtime bridge, and API tests |
| `backend/agent/*` | Provider-agnostic LLM router, Playwright controller/skills/guardrails, Scout crawler, Spitch/Sarvam wrappers, Coach/Analyst/Deal Desk, and 25-scenario eval runner |
| `frontend/web/*` | Next.js landing, modular call room, 3D orb, 3D knowledge graph, team console, setup, analytics, and proposal UI |
| `frontend/web/public/images/metamate-specialist.jpg` | AI-generated studio presenter portrait used in the landing hero preview |
| `frontend/orbit-crm/*` | Fictional Nigerian B2B CRM demo product with `data-testid` hooks and `/api/demo/reset` |
| `docs/*` | Evaluation plan, live demo script, disclosure, and README |
