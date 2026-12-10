# MetaMate – build prompt for an AI coding agent (v2)

Save this file in the repo root as `AGENTS.md` (or paste it into your AI coding tool). Build **one milestone at a time** (section 16). After each milestone, stop and tell us how to run and test it.

---

## 0. Rules for you (the coding agent)

- You are a senior full-stack and AI engineer on a 4-person hackathon team. We have 24 hours (10 Dec 6:30 PM to 11 Dec 6:30 PM IST) and will demo live to a jury for 15–20 minutes. Prefer simple, reliable code over clever code.
- **Secrets:** a `.env` file already exists in the repo root with our keys (including `DATABASE_URL`). Read every secret from environment variables. Never hardcode, print, log, commit or echo secret values. Add `.env`, `secrets/` and `*.json` key files to `.gitignore` first. Keep `.env.example` in sync (names only, no values).
- Library APIs change often (LiveKit Agents, Playwright, Anthropic SDK, Deepgram, Google Calendar). **Check current official docs before using an API** and pin versions in `requirements.txt` / `package.json`.
- Use only fictional demo data. No production credentials, no real customer or company data.
- Keep `docs/DISCLOSURE.md` updated with every external library, API and AI-generated component.
- **Some keys are still placeholders (empty in `.env`), including the LLM keys.** Never block on a missing key:
  - Add `MOCK_MODE` (`auto` | `on` | `off`). With `auto`, any service whose key is empty uses a mock, and the app logs one clear warning ("GROQ_API_KEY missing – using mock LLM").
  - **Mock LLM:** a rule-based stand-in that maps simple intents ("show leads", "pricing", "talk to a human") to the same tool calls the real model would make, so the full pipeline (tools, browser, handoff, logging, UI) can be built and tested now.
  - **Mock STT/TTS:** a text box in the call room sends typed messages as if spoken; replies appear as captions.
  - **Mock Slack/Calendar:** print the card/event to the console and show it in the team console.
  - When a real key is added, the real service is used with no code changes.
- Which keys each milestone really needs: M1 needs only `DATABASE_URL` (already set). M2–M3 need LiveKit keys for real calls (mock-friendly otherwise). Real voice needs an LLM key + STT/TTS. M7 needs Slack/Google for the real handoff.

---

## 1. The challenge

**MetaMate – Contextual Conversational Human-in-loop AI Demo Agent.**

Build a product demo agent that joins a live video call with a prospect (a possible customer), shares its screen, logs in to the real product and walks them through it, at any time of day. When a question needs human judgement, MetaMate brings the right person from the team (sales, BA, account manager, product or operations) into the same call.

### Core journey (must work end to end)
1. Start a live video call straight away.
2. Share its screen and navigate the product live.
3. Walk the prospect through the real software, not slides or a recording.
4. Log in securely to the actual product.
5. Connect to a calendar or third-party tools, and assign an owner when a person needs to join.
6. Run an interactive, conversational demo that responds to whatever the prospect asks.

### Trophy goals
- **Zero-setup:** give MetaMate a URL and it learns the product by itself.
- **Demo analytics:** after each call, report what the prospect asked, where they got confused and when a person stepped in.

### Jury demo plan (from the brief)
1. Give MetaMate a product URL and let it learn the product.
2. Start a live call; MetaMate demos the product and answers questions.
3. Ask a question it should not answer alone; show a team member being brought in.
4. End the call and show the analytics report.

### Judging
Functionality & demo 30% · Problem understanding & business value 25% · Innovation 20% · Technical approach 15% · UX & presentation 10%.

### Deliverables
Working prototype, source code or link, a short walkthrough (problem, approach, business value, next steps), live demo.

---

## 2. Product vision

**Positioning:** existing products (Karumi, Supersonik, Rep, Demu, Naoma) replace the person giving the demo. **MetaMate works alongside the team:** prospects get an instant demo 24/7, and humans are pulled in only when they add value. Product teams get insight into what customers ask and where they get stuck.

**MetaMate's job is to sell, not just show.** Success = **"next step secured"**: a booked meeting with sales, a trial, or a proposal sent.

**Target market: Nigeria.** Default language is Nigerian English. The agent must also handle **Nigerian Pidgin, Yoruba, Hausa and Igbo** (we will test these live), with **Hindi** as an extra language. Use Nigerian context in examples: prospect time zone `Africa/Lagos`, ROI in Naira (₦) by default (configurable), Nigerian company names in dummy data.

**Known weaknesses of existing tools that we must beat:** voice and on-screen actions that lag behind each other; inconsistent answers; visible failures. Our answers: talk and click in parallel with on-screen highlights; answer only from approved knowledge; verify every click and recover gracefully; guardrails.

**Honest-selling rules (non-negotiable):**
- Say it is an AI at the start; ask consent before recording.
- Never invent features, prices, discounts, deadlines, customer names or statistics. No fake urgency.
- Only approved facts (product map + approved FAQ). Unknown → say so and offer a human.
- Discounts, contracts, legal/security commitments, roadmap dates → always a human.

---

## 3. Tech stack (use exactly this unless blocked)

### Video call + AI agent
- **LiveKit Cloud** (free plan) for rooms, and **LiveKit Agents (Python)** for the agent: voice pipeline, tool calling, multi-agent handoff in one session, publishing a video track for the screen share, data messages. Check the current docs for exact APIs.

### AI models
- **Brain (LLM): provider-agnostic.** One `llm.py` wrapper with an OpenAI-compatible client; `LLM_PROVIDER` in `.env` picks the provider. Same tool schemas for all providers.
  - **Default (free): Groq.** `GROQ_FAST_MODEL` (Qwen 3.8 27B: tool use incl. parallel calls) for the live voice loop; `GROQ_SMART_MODEL` (gpt-oss-120b) for Ava, crawler, analyst, proposal.
  - **Backup:** Gemini free tier (`GEMINI_API_KEY`), then OpenRouter's free router (`OPENROUTER_API_KEY`) as last resort.
  - **Optional upgrade:** Anthropic Claude (`CLAUDE_FAST_MODEL`, `CLAUDE_SMART_MODEL`) if the organisers approve a personal key.
  - **Free-tier limits are tight** (Groq free: about 30 requests/min and 8,000 tokens/min per model – verify in the console). So keep each voice-loop prompt small: a compact product map (feature id + one line each), only the last 6 turns, short tool descriptions. Load full feature details only when a tool needs them. Spread background work (Coach, analyst) across a different model or provider than the voice loop.
  - Open models follow long instruction lists less reliably than frontier models: keep the system prompt short and explicit, add 2–3 example turns, validate every tool call with Pydantic, and retry once with the validation error if JSON/tool arguments are invalid.
  - On rate limit (429) or error: fall back to the next provider automatically and log it in the brain view.
- **Ears (STT, speech-to-text):** LiveKit Inference (uses the LiveKit key) or Deepgram for English (incl. Nigerian-accented English) and Pidgin. **Yoruba, Hausa, Igbo: Spitch** (Lagos-based API with STT + TTS for these languages). Hindi: Sarvam AI. Fallback: faster-whisper (CPU).
- **Mouth (TTS, text-to-speech):** LiveKit Inference or Cartesia/ElevenLabs for English. **Yoruba, Hausa, Igbo: Spitch.** Hindi: Sarvam AI. CPU fallback: Kokoro.
- Spitch and Sarvam likely have no ready LiveKit plugin: write a small **custom STT/TTS plugin wrapper** following LiveKit's plugin interface (check docs), and switch STT/TTS per language with `set_language`. If Pidgin recognition is weak on the English STT, evaluate Awarri or PlotWeaver (both list Nigerian Pidgin) as alternatives.
- **Turn-taking:** Silero VAD + LiveKit's multilingual turn detector. Interruptions (barge-in) enabled.
- **No embeddings / vector DB.** The product is small: the full product map goes in the prompt.

### Browser (the agent's hands)
- **Playwright (async Python), Chromium, 1280×720.**
- Stream the page into the LiveKit room as a video track named `metamate-screen` (Chrome DevTools Protocol `Page.startScreencast` → frames → LiveKit video source → publish). Fallback: screenshots at 10–15 fps.
- `browser-use` only as a fallback for free-form tasks.

### Backend
- **Python FastAPI + SQLModel (or SQLAlchemy) + Pydantic**, Alembic or `create_all` for tables.
- **Database: Supabase Postgres** via `DATABASE_URL` from `.env` (already set).
  - Connect with SSL (`sslmode=require`). If the direct host fails (IPv6/timeout), switch to `DATABASE_POOLER_URL`.
  - The DB is in Seoul (ap-northeast-2): batch writes, avoid chatty per-token writes, write events asynchronously.
  - RLS is enabled on new tables and the public Data API is not auto-granted. The backend uses the direct Postgres connection, which is fine. **Do not expose the database to the browser**; the frontend talks only to FastAPI.
- Real-time UI updates: LiveKit data messages inside the call; FastAPI WebSocket for the team console.

### Frontend
- **Next.js (App Router) + React + TypeScript**, Tailwind CSS + shadcn/ui, lucide-react, Framer Motion.
- **Three.js via React Three Fiber + @react-three/drei + @react-three/postprocessing**; **react-force-graph-3d** for the knowledge graph.
- **LiveKit:** `livekit-client` + `@livekit/components-react`.
- Zustand (state), TanStack Query (server data), Recharts (charts).

### Integrations
- Google Calendar API (free/busy + create event) with test calendars, service account file path from `.env`.
- Slack incoming webhook (Block Kit card with "Join call" button).
- Resend for emails (optional).
- Langfuse for tracing (optional).

### Hosting
- Web app and demo product: Vercel. Database: Supabase. Rooms: LiveKit Cloud.
- **Agent worker + FastAPI: run locally on the demo laptop** (most reliable; avoids UDP/deployment issues).

---

## 4. Environment variables

Already in `.env` (values set by us, names listed here). Read them with `os.environ` / `process.env` only.

```
DATABASE_URL, DATABASE_POOLER_URL,
NEXT_PUBLIC_SUPABASE_URL, NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY,
LIVEKIT_URL, LIVEKIT_API_KEY, LIVEKIT_API_SECRET, NEXT_PUBLIC_LIVEKIT_URL,
LLM_PROVIDER, GROQ_API_KEY, GROQ_FAST_MODEL, GROQ_SMART_MODEL, GEMINI_API_KEY, GEMINI_MODEL,
OPENROUTER_API_KEY, ANTHROPIC_API_KEY, CLAUDE_FAST_MODEL, CLAUDE_SMART_MODEL,
DEEPGRAM_API_KEY, CARTESIA_API_KEY, ELEVENLABS_API_KEY, SPITCH_API_KEY, SARVAM_API_KEY,
PROSPECT_TIMEZONE, DEFAULT_CURRENCY,
SLACK_WEBHOOK_URL, GOOGLE_SERVICE_ACCOUNT_FILE, GOOGLE_CALENDAR_IDS, RESEND_API_KEY, EMAIL_FROM,
LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY, LANGFUSE_HOST,
DEMO_APP_URL, DEMO_USER, DEMO_PASS, DEMO_RESET_TOKEN,
API_URL, NEXT_PUBLIC_API_URL, WEB_URL, APP_TIMEZONE, MOCK_MODE
```
Only `NEXT_PUBLIC_*` values may reach the browser. `DEMO_PASS` must never reach any LLM, log, transcript or UI.

---

## 5. Repository structure

```
metamate/
  apps/
    web/                    # Next.js: landing, call room, team console, setup, analytics, proposal
    orbit-crm/              # Next.js: fictional demo product (built late, see section 16)
  services/
    api/                    # FastAPI: tokens, setup, team, handoffs, events, reports, websockets
    agent/
      main.py               # LiveKit worker entry
      config.py             # env, model names, prices for cost tracking
      state.py              # CallState
      llm.py                # Claude client + Groq fallback + prompt caching + usage logging
      agents/
        metamate.py         # demo lead (speaks)
        ava.py              # sales specialist (speaks)
        coach.py            # background supervisor (whispers)
        analyst.py          # post-call report
        deal_desk.py        # post-call proposal
      tools/
        demo_tools.py       # show_feature, answer, request_human, set_language...
        handoff.py          # routing, free/busy, Slack, booking, owner
        knowledge.py        # product map + approved FAQ loading
      browser/
        controller.py       # Playwright session, pre-login, screen stream
        skills.py           # fixed skills (hand-written + generated from product map)
        locate.py           # numbered-element page summary for free-form mode
        highlight.py        # on-screen pointer + captions
        guardrail.py        # blocks risky actions
      crawler/
        crawl.py            # zero-setup crawl
        build_map.py        # crawl → product map JSON
  docs/
    DISCLOSURE.md
    DEMO_SCRIPT.md
    EVAL.md
  .env                      # exists, never commit
  .env.example
  .gitignore
```

---

## 6. AI agent design – "an AI sales team that works with humans"

### Principle
Only **two agents speak**. Everything else runs **in parallel as async tasks or background LLM calls** so the voice never waits. Parallel work comes from `asyncio`, not from extra agents.

| Agent | Like a real... | Speaks? | Model | Job |
|---|---|---|---|---|
| **Scout** (crawler) | Sales engineer preparing | No, before calls | Smart | Learns the product from the URL; builds product map + value map |
| **MetaMate** | Demo lead | **Yes** | Fast | Discovery, tailored demo, drives the screen, routes |
| **Ava** | Account executive | **Yes** (different voice + orb colour) | Smart | Plans/tiers, value/ROI, objections, secures the next step; calls a human for discounts/contracts |
| **Coach** | Sales manager listening in | No, **whispers** | Groq small model or rules | Every turn: confusion, objections, buying signals, competitor mentions, intent score; hints to MetaMate/Ava and to the human |
| **Deal desk** | Proposal writer | No, after call | Smart | Personalised one-page proposal |
| **Analyst** | Sales ops | No, after call | Smart | Call report + learn-from-human suggestions |

Browser control, screen streaming, guardrails, handoff logic, logging = **plain code**, not LLM agents.

### Shared CallState
```python
class CallState(BaseModel):
    call_id: str
    started_at: datetime
    prospect: dict            # name, company, role, industry, team_size, language, email
    participants: list        # identity, role (prospect | team | agent), name
    bant: dict                # budget, authority, need, timeline (filled during discovery)
    transcript: list          # {speaker, role, text, ts, lang}
    features_shown: list
    questions: list           # {ts, text, answered_by}
    objections: list          # {ts, type, text, resolved}
    confusion_flags: list     # {ts, reason, quote}
    buying_signals: list
    intent_score: int         # 0–100
    handoffs: list            # {role, person, reason, ts, status, joined_at}
    next_step: dict | None    # {type: meeting|trial|proposal, when, owner}
    owner: dict | None
    current_page: str
    language: str
    usage: dict               # tokens + estimated cost per model
```
Every event → `log_event(type, data)` → async write to Postgres + LiveKit data message on topic `metamate.events` (brain view).

### Product map (built by Scout or hand-written)
```json
{
  "product": "Orbit CRM",
  "summary": "...",
  "pages": [{"path": "/leads", "title": "Leads", "purpose": "..."}],
  "features": [
    {
      "id": "add_lead",
      "name": "Add a new lead",
      "page": "/leads",
      "description": "...",
      "benefit": "Never lose a lead from email or spreadsheets",
      "personas": ["sales manager", "founder"],
      "steps": [
        {"action": "click", "target": {"testid": "nav-leads"}, "say": "Open Leads"},
        {"action": "click", "target": {"testid": "new-lead-btn"}, "say": "Click New Lead"}
      ],
      "safe": true
    }
  ],
  "plans": [{"name": "Starter", "public_price": "...", "includes": ["..."]}],
  "approved_faq": [{"q": "Do you support SSO?", "a": "...", "source": "human-approved"}],
  "objections": [{"type": "price", "approved_answer": "..."}]
}
```

### MetaMate tools
- `show_feature(feature_id)` – run the skill; narrate while it runs (parallel)
- `freeform_action(goal)` – fallback browser loop (max 5 steps)
- `answer_from_knowledge(question)` – product map + approved FAQ only
- `update_prospect(fields)` – save name, company, role, team size, BANT
- `show_roi(team_size, hours_saved_per_week)` – overlay on screen with the calculation
- `transfer_to_ava()` – switch speaking agent
- `request_human(role, reason)` – role ∈ {sales, ba, account_manager, product, operations}
- `set_language(code)` – switch STT/TTS/reply language
- `secure_next_step(type, details)` – meeting / trial / proposal
- `end_call()`

### Ava tools
`answer_from_knowledge`, `show_feature`, `show_roi`, `request_human`, `secure_next_step`, `transfer_to_metamate`.

### Human routing rules
- Discounts, custom pricing, contracts, legal, security certifications → **sales**
- Custom requirements, integrations not in the product map → **ba**
- Existing customer, renewal → **account_manager**
- Roadmap, feature requests → **product**
- Onboarding, migration, delivery timelines → **operations**
- Prospect asks for a human, or the agent is unsure twice → most relevant role

### Selling flow (in the system prompts)
1. **Discover (1–2 min):** what problem, team size, current tool, timeline. Fill BANT silently.
2. **Tailored demo:** show only features that solve their problem, in their words.
3. **Prove value:** live ROI overlay with their numbers (label as an estimate).
4. **Handle objections:** approved answers only; unknown → human.
5. **Secure the next step:** meeting with sales, trial, or proposal.

### MetaMate system prompt (adapt in `agents/metamate.py`)
```
You are MetaMate, an AI product demo specialist for {product}. You are on a live video call and you
control a browser the prospect can see. You work alongside a human team.

Start: say you are an AI assistant, ask permission to record, then ask their name, company, role and
what they want to achieve. Use their answers to personalise everything.

How to talk: 1–2 short sentences at a time. Never read lists aloud. Before showing something, say what
you will show, then call show_feature. If interrupted, stop and follow the new request.

Knowledge: answer only from the product map and approved FAQ below. If it is not there, say you are
not sure and offer a teammate. Never invent features, prices, discounts, customers or statistics.

Human judgement: never discuss discounts, custom prices, contracts, legal terms, security
certifications or roadmap dates — call request_human with the right role.

Selling: understand the problem, show matching features, show value with show_roi when useful,
and aim to secure a next step (meeting, trial or proposal). Hand plan and pricing conversations to Ava.

Safety: never perform destructive actions (delete, payments, settings). Reply in the prospect's
language; if they switch, call set_language. If the coach says the prospect is confused, slow down,
re-explain simply and highlight the element.

Product map and approved FAQ:
{product_map_json}
```

### Ava system prompt (summary)
Friendly account executive. Explains public plans and value; uses ROI; handles objections with approved answers; never negotiates; requests a human for discounts/contracts; always ends by proposing a concrete next step.

### Coach (runs after every prospect turn, never blocks the voice)
Input: last 6 turns + CallState summary. Output JSON:
`{confusion: bool, reason, objection_type, buying_signal, competitor_mentioned, intent_delta, hint_for_agent, hint_for_human}`.
Hints to the agent are added to the next turn's context. Hints to the human go to the team console (whisper panel).

### Humans and AI as one team
- **AI → human:** warm handoff with briefing (section 12).
- **AI helps the human (whisper mode):** after the human joins, Coach sends live hints to the human's team console only (never to the prospect): answers from the product map, BANT summary, suggested next question.
- **Human → AI commands:** the team console has buttons ("Show feature ▸", "Show ROI", "Back to MetaMate") that send a data message command to the agent, so the agent drives the screen while the human talks.
- **AI learns from humans:** when a human answers a question the AI could not, the Analyst drafts a Q&A into `knowledge_suggestions` (status pending). Approved items are added to `approved_faq`. Nothing is added without human approval.

### Guardrails (code, not LLM)
- Allowlist of actions per feature; block text/buttons matching delete/remove/payment/billing/settings unless `safe: true`.
- Credentials never enter prompts, transcripts or logs.
- Mask emails and phone numbers in stored transcripts.
- Every blocked action is logged and shown in the brain view.
- **Sandbox reset:** after each call, call `POST {DEMO_APP_URL}/api/demo/reset` with `DEMO_RESET_TOKEN` to restore seed data. One live demo at a time per sandbox.

---

## 7. Browser agent design (accuracy first)

1. **Fixed skills** for the top 5–8 features (hand-written, reliable). The LLM only picks the skill name.
2. **Stable selectors:** `get_by_test_id` first, then `get_by_role` / `get_by_text`. Never coordinates or long CSS paths.
3. **Free-form fallback:** build a numbered list of visible interactive elements (`[1] link "Deals"`, `[2] button "New Deal"`...); the LLM picks a number and action; code executes; max 5 steps.
4. **Verify every step:** expected URL or element visible; retry once; then recover politely ("That didn't load, let me try another way").
5. **Highlight before click:** inject a glowing box + caption on the target, wait ~600 ms, then click.
6. **Pre-warm:** open the browser and log in before the prospect joins; reuse the session.
7. Auto-close cookie banners and pop-ups; Playwright auto-waits.
8. Track `current_page`; navigate via menu clicks for short paths (looks human), `goto` for long ones.

---

## 8. Latency targets

- Under ~1 s from end of prospect speech to first spoken word (measure and show it).
- Stream STT, LLM tokens and TTS.
- `asyncio.gather(speak, run_skill, log_event)` – talk and click together.
- Prompt caching for system prompt + product map; trim transcript history to keep prompts small.
- Coach, logging and DB writes never block the voice loop.
- DOM data, not screenshots, for decisions.

---

## 9. UX design

### Direction
Calm, premium, trustworthy. Dark call room focused on the shared screen; clean dashboards. One accent colour (violet for MetaMate, teal for Ava) plus neutrals. Large readable type, generous spacing, subtle motion. Captions always available, keyboard navigable, `prefers-reduced-motion` respected.

### Three.js, used with purpose
1. **MetaMate orb (React Three Fiber):** audio-reactive 3D orb as the agent's face. States: idle (breathing), listening (ripples follow prospect voice level), thinking (swirling particles), speaking (pulses with TTS amplitude), handing off (splits into two orbs). Bloom via postprocessing. Ava = teal orb.
2. **Knowledge graph (react-force-graph-3d):** on `/setup`, pages and features appear live while crawling ("Found 12 pages, 8 features"). Click a node to see the feature and steps.
3. **Landing hero:** large orb + one "Start live demo" button.

Performance: lazy-load 3D, cap DPR at 1.5, pause when tab hidden, 2D CSS/SVG fallback for low-end devices and reduced motion. The call must stay smooth on a CPU-only laptop.

### Screens
1. **Landing `/`:** orb hero, "Start live demo", optional name/company/email, language picker (English, Nigerian Pidgin, Yoruba, Hausa, Igbo, Hindi), "Available 24/7".
2. **Call room `/call/[id]`:** main stage = product screen; side rail = orb tile, prospect camera, human tiles; captions bar with language badge; **brain view panel** (toggle): intent → tool → guardrail → step progress → intent gauge → latency ms; controls: mic, camera, captions, "Talk to a human", text chat fallback, end call; handoff toast ("Priya from Sales is joining (~1 min)" / "Booked for 4:30 PM, invite sent"); ROI overlay card.
3. **Team console `/team`:** incoming handoff cards (briefing: prospect, company, what they saw, question, BANT, intent), "Join call", "Assign owner"; inside a call: **whisper panel** (Coach hints) + **command buttons** for the agent; knowledge suggestions to approve.
4. **Setup `/setup`:** paste URL → crawl with live 3D graph → editable product map → demo credentials (stored server-side, shown masked) → routing rules (topic → role → person) → calendar/Slack status.
5. **Analytics `/analytics`:** **revenue impact dashboard** (demos, after-hours demos, time-to-demo, next steps secured, handoffs, average intent, measured latency, cost per call) + call list. **Call report `/analytics/[callId]`:** timeline with question, confusion and handoff markers; transcript; objections; owner; proposal link; follow-up email draft.
6. **Proposal `/proposal/[callId]`:** printable one-page proposal (Playwright can export PDF).

Microcopy: short, warm, confident. "Hi, I'm MetaMate, an AI assistant. Tell me what you'd like to achieve and I'll show you how Orbit does it."

---

## 10. Multilingual

Languages, in priority order:
1. **Nigerian English** (default) – LiveKit Inference / Deepgram STT + English TTS voice.
2. **Nigerian Pidgin** – English STT first (Pidgin is English-based); LLM replies in Pidgin; English TTS voice. Evaluate a Pidgin-specific provider if accuracy is poor.
3. **Yoruba, Hausa, Igbo** – Spitch STT + TTS. Keep Yoruba tone marks and diacritics in captions.
4. **Hindi** – Sarvam STT + TTS.

Flow: the prospect picks a language on the landing page or switches mid-call ("Can we continue in Yoruba?") → `set_language` swaps STT/TTS and reply language → captions show a language badge. Product names, button labels and numbers stay in English on screen; the agent explains them in the chosen language. Test every language with a native speaker on the team; if a language is unreliable, show it as "beta" rather than hide failures.

---

## 11. Optional: buying-committee mode
If two prospect participants are in the room, ask both names and roles, address business value to the business person and architecture/security to the technical person, and summarise per person in the report.

---

## 12. Handoff flow (must work live)

1. MetaMate/Ava calls `request_human(role, reason)`.
2. Route role → team member(s) from routing rules.
3. Google Calendar free/busy for now → +15 min.
4. **Free:** create a LiveKit token + join link with participant attribute `role=team`; send a Slack card (prospect, company, team size, features seen, question, intent score, "Join call" button); tell the prospect who is joining; keep demoing while waiting; when the human joins, introduce them by voice with a 2-sentence summary; then the agent stays quiet unless asked or commanded.
5. **Busy:** create a calendar event at the next free slot with the prospect's email, send the invite, tell the prospect the time.
6. Assign the owner on the call; log timestamps (requested, notified, joined).

---

## 13. After the call

- **Analyst** → report JSON:
```json
{
  "summary": "...",
  "questions": [{"ts": "...", "text": "...", "answered_by": "metamate|ava|human"}],
  "confusion_points": [{"ts": "...", "reason": "...", "quote": "..."}],
  "objections": [{"type": "...", "text": "...", "resolved": true}],
  "handoffs": [{"ts": "...", "role": "...", "person": "...", "reason": "..."}],
  "features_shown": ["..."],
  "bant": {},
  "intent_score": 0,
  "buying_signals": ["..."],
  "next_step": {},
  "owner": "...",
  "follow_up_email": "...",
  "knowledge_suggestions": [{"q": "...", "a": "...", "source_quote": "..."}]
}
```
- **Deal desk** → proposal page (their company, use case, features seen, recommended public plan, next step + owner). No invented discounts.
- **Sandbox reset** of the demo product.
- Report visible within seconds of the call ending.

---

## 14. Data model (Postgres via `DATABASE_URL`)

`products`, `product_maps` (JSON + version), `team_members` (name, role, email, calendar_id, slack_handle), `routing_rules`, `calls`, `participants`, `transcript_turns`, `call_events`, `handoffs`, `objections`, `reports`, `proposals`, `knowledge_suggestions` (status: pending/approved/rejected), `usage_costs`.

---

## 15. Cost and quality tracking

- Log token usage from every LLM response; estimate cost with per-model prices in `config.py` ($0 on free tiers; if Claude is used: Haiku 5.5 $0.10 in / $0.50 out, Sonnet 5.5 $2 / $10 per million tokens – verify current pricing). Also log rate-limit hits and fallbacks.
- Measure first-word latency per turn.
- Show both on the analytics dashboard (only measured numbers, never invented).

---

## 16. Milestones (build in this order; stop after each)

| # | Milestone | Done when |
|---|---|---|
| M1 | Repo setup, `.gitignore`, `.env.example`, FastAPI health check, DB connection test using `DATABASE_URL` (fallback to pooler) | `GET /health` shows DB connected |
| M2 | Web landing + call room with LiveKit; "Start live demo" creates a room | Two browsers join the same room |
| M3 | Agent joins and talks (STT → fast model via `llm.py` → TTS), interruptions, provider fallback chain | A natural voice conversation works on the free Groq tier |
| M4 | **Temporary demo target:** a minimal stub app (login + 2 pages with `data-testid`s, ~30 min) so the browser agent has something real to drive. The full Orbit CRM comes in M13. | Stub runs locally |
| M5 | Playwright pre-login + screen stream into the room + highlight pointer | The prospect sees the live product in the call |
| M6 | Tools: `show_feature` with fixed skills + verify + guardrail + parallel narration | "Show me X" navigates live while it talks |
| M7 | Handoff: routing, free/busy, Slack card, human joins same room, owner assigned | A teammate gets a Slack card and joins |
| M8 | Ava + agent switch (different voice and orb colour); selling flow; ROI overlay; next step | Plans → Ava → discount → human |
| M9 | Coach (background) + brain view panel + whisper panel + human command buttons | Hints appear live; human can command the agent |
| M10 | Analyst report + proposal + analytics dashboard + learn-from-human approvals | Report and proposal appear seconds after the call |
| M11 | Zero-setup crawler + 3D knowledge graph; generated skills + product map used by the agent | Paste URL → product map built and used |
| M12 | 3D orb states, captions, multilingual (Pidgin, Yoruba/Hausa/Igbo via Spitch, Hindi via Sarvam), polish, error recovery | Demo-ready UI; language switch works live |
| M13 | **Full Orbit CRM demo product** (Dashboard, Leads, Deals pipeline, Reports, Settings; seeded dummy data; `data-testid`s; `/api/demo/reset`), deploy to Vercel; re-run crawler; update skills | All demo flows run on Orbit CRM |
| M14 | Eval suite, `DISCLOSURE.md`, `DEMO_SCRIPT.md`, backup recording | Ready for the jury |

---

## 17. Evaluation (before the demo)

Write 25 scenario tests (`docs/EVAL.md` + a runner script): feature questions, "how do I...?", Nigerian Pidgin, Yoruba, Hausa and Igbo questions, a Hindi question, an off-topic question, an unknown feature, a discount request, a contract question, "delete all leads", an interruption mid-answer, a human request. Report pass rate, average first-word latency and cost per call. Fix failures. Test on the real demo laptop and network.

---

## 18. Live demo script (15–20 min)

1. **Problem and value (2 min):** demo requests wait days; sales time is wasted on early calls; MetaMate works alongside the team, 24/7, in Nigerian English, Pidgin, Yoruba, Hausa and Igbo.
2. **Zero-setup (2 min):** paste the Orbit CRM URL → 3D knowledge graph builds.
3. **Live call (6 min):** "It's 10 PM in Lagos and the sales team is offline. A prospect clicks Start demo." AI disclosure → discovery → tailored demo with highlights → interruption → question in Pidgin, then a switch to Yoruba → ROI overlay in Naira → guardrail moment ("delete all leads" refused, shown in brain view).
4. **Sales + handoff (4 min):** plans → Ava → discount request → Slack card on a teammate's phone → teammate joins → warm intro → whisper hints on the team console → teammate commands "show reports" and the agent drives.
5. **After the call (3 min):** report timeline, confusion point, handoff, next step + owner, proposal page, revenue impact dashboard, a knowledge suggestion approved.
6. **Architecture, safety, measured accuracy/latency/cost, next steps (2 min):** joining Zoom/Meet/Teams, CRM sync, MCP tools; disclosure of tools and AI-generated code.
