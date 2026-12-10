# Deploying MetaMate (Railway or Hostinger VPS)

MetaMate runs four services sharing your Supabase PostgreSQL database and LiveKit Cloud project:

| Service | Dockerfile | Port | Purpose |
|---|---|---|---|
| `api` | `Dockerfile.api` | `8000` | FastAPI API, WebSockets, Playwright shared browser, STT proxy |
| `agent` | `Dockerfile.agent` | `—` | LiveKit Agents Python voice worker (`metamate-agent`) |
| `web` | `Dockerfile.web` | `3000` | MetaMate Next.js UI (landing, live call room, team console, setup, analytics) |
| `orbit-crm` | `Dockerfile.orbit-crm` | `3001` | Standalone Orbit CRM sandbox backed by FastAPI Postgres API |

---

## Option A — Railway (Multi-Service GitHub Deploy, Recommended for Zero-Ops)

Create one Railway project from your GitHub repository and add **4 services** pointing to the same repo, setting each service's **Dockerfile Path** in **Settings -> Build**:

1. **`api` service (`Dockerfile.api`)**
   - Generate a public domain (e.g. `https://metamate-api.up.railway.app`).
   - Healthcheck path: `/health`.
   - Copy `.env` variables plus:
     - `WEB_URL=https://metamate-web.up.railway.app`
     - `DEMO_APP_URL=https://orbit-crm.up.railway.app`

2. **`orbit-crm` service (`Dockerfile.orbit-crm`)**
   - Generate a public domain (e.g. `https://orbit-crm.up.railway.app`).
   - Set env vars:
     - `API_URL=https://metamate-api.up.railway.app`
     - `DEMO_USER=demo@orbitcrm.test`
     - `DEMO_PASS=<your demo pass>`
     - `DEMO_RESET_TOKEN=<your reset token>`

3. **`web` service (`Dockerfile.web`)**
   - Generate a public domain (e.g. `https://metamate-web.up.railway.app`).
   - Set env vars (these are needed at Next.js build time on Railway):
     - `NEXT_PUBLIC_API_URL=https://metamate-api.up.railway.app`
     - `NEXT_PUBLIC_LIVEKIT_URL=<your livekit wss url>`
     - `NEXT_PUBLIC_SUPABASE_URL=<your supabase url>`
     - `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=<your supabase publishable key>`

4. **`agent` service (`Dockerfile.agent`)**
   - No public HTTP domain needed (connects outbound to LiveKit Cloud).
   - Copy the same `.env` variables plus `API_URL`, `WEB_URL`, `DEMO_APP_URL`.

*(Note: `Dockerfile.api` and `Dockerfile.agent` install Chromium + Playwright OS libs, so recommend at least 1–2 GB RAM on those two Railway services — note Railway's Free/Trial tier may be tight on RAM for Playwright Chromium, in which case Hostinger KVM Docker VPS >= 4 GB RAM or a Railway Hobby upgrade handles Chromium cleanly.)*

---

## Option B — Hostinger VPS (Docker Compose)

Hostinger's KVM VPS (Ubuntu + Docker template, >= 4 GB RAM recommended for Chromium) runs the full stack cleanly:

1. SSH into your Hostinger VPS and clone the repository:
   ```bash
   git clone https://github.com/Akash28599/Hackathon.git
   cd Hackathon
   ```
2. Copy your `.env` onto the server with your public domain/IP in `NEXT_PUBLIC_API_URL`, `WEB_URL`, and `DEMO_APP_URL`.
3. Build and start all 4 containers:
   ```bash
   docker compose up -d --build
   ```
4. Point a reverse proxy (Nginx / Caddy with HTTPS for mic/camera permissions in Chrome) at:
   - `yourdomain.com` -> `127.0.0.1:3000` (`web`)
   - `api.yourdomain.com` -> `127.0.0.1:8000` (`api`, WebSocket upgrade enabled!)
   - `crm.yourdomain.com` -> `127.0.0.1:3001` (`orbit-crm`)
