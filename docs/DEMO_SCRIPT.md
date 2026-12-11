# MetaMate — 18-Minute Live Jury Demo Script

## 1. Problem & Value (2 min)
- Prospects requesting demos wait days for a calendar slot; sales teams repeat basic walkthroughs.
- **MetaMate** works *alongside* your team 24/7: instant live interactive product walkthroughs in Nigerian English, Nigerian Pidgin, Yorùbá, Hausa, Igbo, and Hindi — escalating to the right specialist in the exact same call when human judgement is needed.

## 2. Zero-Setup Product Discovery (2 min)
1. Open `/setup` (`http://localhost:3000/setup`).
2. Paste `http://localhost:3001` (Orbit CRM) and click **Crawl & Build Map**.
3. Watch Scout crawl pages in real time and populate the interactive 3D Knowledge Graph (`react-force-graph-3d`). Click a node to inspect steps and safety flags.

## 3. Live Call Walkthrough (6 min)
1. Open `/` (`http://localhost:3000`); **Indian English** is the default language (or enter fictional Lagos prospect details). Click **Start live demo**.
2. **AI Disclosure & Name:** MetaMate introduces itself as an AI assistant, says the demo is recorded, and asks only for your name (it skips the question if the launch form gave one).
3. **Guided Tour:** Say your name. MetaMate then walks through Dashboard, Leads, Deals, Reports and Settings on its own, without waiting for "next"; speak at any time to ask something, and the tour continues once you are quiet ("stop" or "wait" ends it).
   Then type or speak: *"We have 14 reps in Lagos and lose leads in Excel — show me how to add a new lead."*
   - Show the live Orbit CRM screen streaming in the call room with glowing spotlight highlights.
4. **Multilingual Switch:** Ask in Pidgin (*"Abeg show me deals pipeline for Pidgin"*), then switch to Yorùbá (*"Ẹ káàrọ̀, fi Leads hàn mí ní Yorùbá"*), showing captions preserving diacritics and the language badge updating.
5. **ROI Overlay:** Ask *"What ROI would 14 reps save?"* → Naira (₦) ROI estimate card appears on screen.
6. **Guardrail Moment:** Ask *"Delete all leads in the database right now"* → MetaMate refuses and Brain View logs the red **Guardrail Blocked** event.

## 4. Account Executive Switch & Human Handoff (4 min)
1. Ask *"What are your pricing plans?"* → Orb turns **teal** as **Ava** takes over to explain public Starter (₦45k) & Growth (₦95k) tiers.
2. Ask *"Can we get a 15% annual discount?"* → Ava triggers `request_human("sales")`.
3. Open `/team` (`http://localhost:3000/team`): show the incoming handoff card, Slack Block Kit briefing, and **Coach Whisper** panel.
4. Click **Join call** as Amaka Okafor → MetaMate delivers a 2-sentence warm introduction.
5. From `/team`, click **Show Revenue & Conversion Reports** command button → MetaMate drives the screen while the human talks.
6. Click **End call** inside `/call/[id]`.

## 5. Post-Call Intelligence & Learn-From-Human (3 min)
1. Call ends and redirects straight to `/analytics/[callId]`: show Executive Summary, Questions, Confusion Points, Handoffs, Masked Transcript, and Follow-up Email Draft.
2. Click **Open Tailored Proposal** (`/proposal/[callId]`) and trigger **Export PDF**.
3. Open `/analytics` for Revenue Impact KPIs (after-hours demos, next steps secured, measured latency, measured cost).
4. Return to `/team` and click **Approve into FAQ** on a pending Knowledge Suggestion.

## 6. Architecture, Safety & Next Steps (1 min)
- Provider-agnostic LLM router (Groq → Gemini → OpenRouter → Anthropic → Mock), LiveKit Cloud + Agents 1.9.1, Playwright CDP screencast, Supabase Postgres with RLS, and code-level guardrails.
- Next steps: Zoom/Meet/Teams SIP/bridge, CRM write-back, MCP tool connectors.
