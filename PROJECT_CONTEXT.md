# PROJECT CONTEXT — NEWSINTEL PRO (ABBAD INTEL)

## Overview
Global News & Social Media Intelligence Platform (Middle East focus). Full-stack: Next.js 14 frontend + FastAPI backend, PostgreSQL 16, Redis 7. Deployed on Render (free tier) via Docker. Repo: https://github.com/asoomosamh5-droid/protonvpn-auto-install (branch main).

## Stack
- Frontend: Next.js 14.2.35, React 18, TypeScript, Tailwind, shadcn/ui, TanStack Query, Leaflet/MapLibre.
- Backend: Python 3.10, FastAPI, Pydantic v2, SQLAlchemy 2.0 async, Alembic, WebSockets, structlog.
- DB: PostgreSQL (Render managed, free), Redis (Render Key Value).
- Infra: Docker, Nginx (VPS), Render blueprints (render.yaml).

## Key Paths
- frontend/next.config.js — rewrites /api/* and /ws/* to NEXT_PUBLIC_API_URL_INTERNAL.
- frontend/src/lib/use-live.ts — WebSocket URL logic.
- frontend/src/app/dashboard/page.tsx — dashboard; conditional useEffect was fixed to top-level.
- backend/app/main.py — FastAPI app, routers under /api/v1.
- backend/app/core/config.py — settings (api_v1_str=/api/v1).
- render.yaml — Render blueprint (services, env, DB).
- backend/Dockerfile — runs alembic upgrade head + seeds + uvicorn.

## Deploy (Render)
- Frontend: https://newsintel-frontend-dc8y.onrender.com
- Backend: https://newsintel-backend-dc8y.onrender.com
- AutoDeploy on push to main. Manual deploy via Render API with key.
- Frontend env: NEXT_PUBLIC_API_URL=https://newsintel-backend-dc8y.onrender.com (direct calls), NEXT_PUBLIC_API_URL_INTERNAL=same.

## Current Issues
- React #310/#185 client-side errors (hooks order) in some components; dashboard fixed.
- Stale bundle in browser cache (2117-5f54) persists; service live on a13d1d5.
- 401 on /api/v1/news?is_breaking=true despite optional auth (possible stale bundle sending bad token).

## How to Fix Client Errors
1. Incognito/new browser to bypass cache.
2. DevTools → find component in stack (React #310).
3. Move all hooks (useState/useEffect/useMemo) to top-level, before any return/if.
4. npm run build → commit/push → deploy (clear cache).

## Commands
- Frontend build: cd frontend && npm run build
- Backend run: cd backend && uvicorn app.main:app --reload
- Backend tests: cd backend && pytest
- Deploy frontend: Render API POST /v1/services/srv-dcgtpi2vcj2c7395ihg0/deploys with clearCache.

## Notes
- Do not delete DB/Redis.
- Keep NEXT_PUBLIC_API_URL pointing to backend for WS direct connection.
- render.yaml env changes require redeploy.
