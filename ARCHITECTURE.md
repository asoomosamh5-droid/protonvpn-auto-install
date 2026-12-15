# NEWSINTEL PRO — Architecture

## Overview

NEWSINTEL PRO is a modular, scalable news and social media intelligence platform
with primary focus on the Middle East. Phase 1 establishes the stable foundation:
project structure, backend (FastAPI), frontend (Next.js), PostgreSQL + Redis,
Docker Compose, health endpoints, and authentication.

## Modular Architecture

### Backend Modules

| Module | Directory | Responsibility |
|---|---|---|
| Authentication | `app/api/v1/auth.py` | Register, login, JWT access/refresh tokens, password hashing |
| News Management | `app/api/v1/news.py` | List/filter news articles with pagination |
| Source Connectors | `app/connectors/base.py` | Base classes for source connectors (fetch/normalize/health/collect) |
| Media Management | `app/db/models/__init__.py` | MediaAsset model (type, URL, thumbnails, metadata) |
| AI Services | `app/services/` | (placeholder) AI analysis: summarization, NER, sentiment, dedup |
| Search | `app/api/` | (placeholder) Global search |
| Event Detection | `app/services/` | (placeholder) Breaking news / event detection |
| Notifications | `app/api/` | (placeholder) In-app + browser notifications |
| Reporting | `app/api/` | (placeholder) PDF/CSV reports |
| Administration | `app/api/v1/sources.py` | Source enable/disable/configuration |

### Frontend Modules

| Module | Directory | Responsibility |
|---|---|---|
| Dashboard | `src/app/page.tsx` | Stats cards, navigation |
| News | `src/app/page.tsx` | News feed (placeholder data) |
| Social Media | (placeholder) | Social posts monitor |
| Media Center | (placeholder) | Image / video galleries |
| World Map | (placeholder) | Leaflet map |
| AI Analysis | (placeholder) | AI insights |
| Search | (placeholder) | Global search |
| Notifications | (placeholder) | Alert management |
| Reports | (placeholder) | Report generation |
| Administration | (placeholder) | System settings |

## Database Design

PostgreSQL 16 managed via SQLAlchemy 2.0 and Alembic migrations. Core tables:

- users, roles, permissions, user_roles, role_permissions — RBAC
- news_sources, news_articles — source management + articles
- social_posts — social media posts
- media_assets — images/videos
- countries, locations — geographic reference
- categories — news categories
- entities, news_entities — named entities linked to articles
- events, event_sources — detected events + article references
- bookmarks, saved_searches — user collections
- notifications — user notifications
- source_integrations — connector credentials/config
- collection_jobs — background job tracking
- audit_logs — audit trail

Note: SQLAlchemy reserves `metadata` as a declarative attribute name. Columns named
`metadata` in the DB are mapped to Python attributes `article_metadata`,
`media_metadata`, `entity_metadata`, and `search_criteria` (column `query`).

## Caching & Messaging

Redis 7: caching, session state, and WebSocket broadcast coordination (production).

## Security

- JWT (HS256) access + refresh tokens
- bcrypt password hashing
- CORS configured for frontend origin
- Pydantic v2 input validation (EmailStr, field constraints)
- SQLAlchemy ORM — SQL injection protection by default
- Audit logging model ready
- API keys never exposed to frontend (server-side env)

## Deployment

Docker Compose services: db (PostgreSQL 16), redis (7), backend (FastAPI + uvicorn),
frontend (Next.js), nginx (reverse proxy on port 8080).

Health endpoints: `GET /api/v1/health` and `GET /api/v1/health/ready`.

## Data Flow (Phase 1)

```
Client <-> Nginx (80) <-> Backend (8000) <-> PostgreSQL + Redis
                     <-> Frontend (3000)
```

External connectors fetch from public RSS/API sources, normalize into internal
schema, and persist to PostgreSQL. WebSocket `/ws/news` broadcasts live updates.

## Arabic RTL / English LTR

Frontend uses `rtl:text-right ltr:text-left` classes and theme-aware CSS variables
in `globals.css` to support both writing directions.
