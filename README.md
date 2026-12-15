# NEWSINTEL PRO

Global News & Social Media Intelligence Platform — Phases 1–7 (Phase 7: production hardening)

A production-ready intelligence platform focused on the Middle East and global news
collection, monitoring, analysis, and visualization.

## Technology Stack

**Frontend:** Next.js 14, React 18, TypeScript, Tailwind CSS, shadcn/ui,
Lucide Icons, Framer Motion, Recharts, TanStack Query, Leaflet

**Backend:** Python 3.10, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic,
WebSockets, structlog

**Database:** PostgreSQL 16, Redis 7

**Infrastructure:** Docker, Docker Compose, Nginx

## Project Structure

```
NEWSINTEL PRO/
├── backend/                 # FastAPI application
│   ├── app/
│   │   ├── api/v1/         # REST API routers (auth, news, sources, health)
│   │   ├── core/           # config, database, redis, security, logging
│   │   ├── db/models/      # SQLAlchemy models
│   │   ├── schemas/        # Pydantic schemas
│   │   ├── connectors/     # Source connector base classes
│   │   ├── crud/           # Data access layer (empty, ready for phase 2+)
│   │   └── services/       # Business logic layer (empty, ready for phase 2+)
│   ├── alembic/            # DB migrations
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/               # Next.js application
│   ├── src/app/            # App router pages
│   └── src/components/ui/  # shadcn-style UI components
├── infrastructure/         # Nginx config
├── tests/                  # Test suite
├── docker-compose.yml
├── .env.example
├── README.md
└── ARCHITECTURE.md
```

## Environment Configuration

Copy `.env.example` to `.env` and adjust:

```
cp .env.example .env
```

External API credentials (required for live news/social collection) go in `.env`:
- NewsAPI key — https://newsapi.org
- X (Twitter) bearer token — requires developer access
- Reddit client id/secret — https://www.reddit.com/prefs/apps
- YouTube Data API key — https://console.cloud.google.com
- OpenAI-compatible API key (AI summaries)
- Ollama (local AI) — optional

GDELT is free and requires no key.

## Quick Start (Local Development)

### 1. Start infrastructure (PostgreSQL + Redis)

Docker and Docker Compose must be installed and running.

```bash
docker compose -p newsintel up -d db redis
```

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install --no-cache-dir -r requirements.txt
cp ../.env.example .env   # then set POSTGRES_HOST=localhost POSTGRES_PORT=5433
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 3. Database migrations

```bash
cd backend
source .venv/bin/activate
alembic revision --autogenerate -m "initial"
alembic upgrade head
```

### 4. Frontend

```bash
cd frontend
npm install
npm run dev      # dev server on http://localhost:3000
# or
npm run build && npm run start  # production build on http://localhost:3000
```

### 5. Verify

- Backend health: http://127.0.0.1:8000/api/v1/health
- Backend readiness: http://127.0.0.1:8000/api/v1/health/ready (ready when DB+Redis reachable)
- Frontend: http://localhost:3000

## Docker Compose (Full Stack)

```bash
docker compose -p newsintel up -d
```

This starts PostgreSQL, Redis, backend, frontend, and Nginx (port 8080).

_Note: Because the directory name contains non-ASCII characters, use `-p newsintel` to set an explicit project name._

## API Credentials

See `.env.example` for the complete list. Without credentials, the platform still runs
using free sources (e.g. GDELT); paid/licensed connectors (Reuters, AP, NewsAPI, X,
YouTube, etc.) require credentials and explicit enablement via the source admin UI
(not yet implemented in Phase 1).

## Tests

Backend (102 tests, Phases 1–7):
```bash
cd backend
source .venv/bin/activate
.venv/bin/python -m pytest tests -q
```

Frontend:
```bash
cd frontend
npx tsc --noEmit
npm run build
npm test
```

## Next Steps (Phases 2+)

- Data seeding (countries, categories, sources, default roles/permissions)
- News collection connectors (RSS, GDELT, NewsAPI, X, Reddit, YouTube)
- Data normalization engine
- Breaking news detection
- AI analysis engine (summarization, NER, sentiment, duplicate detection)
- Interactive world map (Leaflet/MapLibre)
- Social media monitoring module
- Image and video centers
- Search, notifications, reporting
- Role-based access control and admin dashboard
- PDF/CSV export

## Phase 7 — Production Hardening

Implemented and verified (see `docs/SECURITY.md` for the full threat model
and limitations):

- **RBAC** — role/permission enforcement on all mutation endpoints; audited denials.
- **Security headers + body limits** — `nosniff`, `frame-ancestors 'none'`, CSP
  `default-src 'none'`, referrer policy, optional HSTS; 1 MiB request-body cap (413).
- **Rate limiting** — fixed-window per IP + category (login/register/expensive/default),
  Redis-backed with in-memory fallback, 429 + `Retry-After`.
- **SSRF protection** — user-configured RSS/feed URLs validated per redirect hop
  (scheme, credentials, DNS → every resolved IP must be public); stored configs
  validated at create/update time; response size capped.
- **CSV injection protection** — formula/DDE-leading cells neutralized in report exports.
- **Fail-closed production startup** — with `ENVIRONMENT=production`, default/short
  `SECRET_KEY`, default DB password, wildcard CORS, or `DEBUG=true` refuse to start.
- **Audit logging** — login/register/refresh (success + failure), permission denials,
  user/source/report/alert/AI/collection mutations. No passwords or tokens are logged.
- **Indexes** — migration `p7idx001` adds composite indexes for map/timeline/report
  and scheduler query paths (current Alembic head).
- **Docker** — backend runs as non-root with a healthcheck; frontend has a
  multi-stage non-root Dockerfile; DB/Redis host ports bind to loopback by default.

Note: `docker compose` needs an explicit project name in this workspace
(`-p newsintel`); the file now also sets `name: newsintel-pro`.

## License

Internal — NEWSINTEL PRO
