# Docker Compose — canonical map

Five compose files live in the repo root because they serve distinct
deployment scenarios. This is the one canonical guide to which file to
use when; new setups must follow it instead of copying a random file.

| File | Scenario | Command |
|---|---|---|
| `docker-compose.yml` | Local development base (builds images, publishes ports) | `docker compose up -d --build` |
| `docker-compose.local-prod.yml` | Local production-like run (no domain), **layered on the base** | `docker compose -p newsintel --env-file .env.production.local -f docker-compose.yml -f docker-compose.local-prod.yml up -d` |
| `docker-compose.prod.yml` | HTTPS production overrides for a future domain setup, **layered on the base** | `docker compose -p newsintel --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml up -d` |
| `docker-compose.production.yml` | Standalone VPS stack (Nginx + certbot only public surface) used by `deploy.sh` | `./deploy.sh` |
| `docker-compose.local.yml` | OA-07 unified local stack using prebuilt candidate images (no rebuild) | `docker compose -p newsintel -f docker-compose.local.yml up -d` |

Rules of thumb:

- **Never overlay `docker-compose.production.yml` on the base file**:
  compose unions `ports:`, which would publish backend/frontend on the
  host and defeat the Nginx-only exposure `deploy.sh` relies on.
- Pick exactly one row per environment. If you are setting up a new
  environment, start from the matching `.env.*.example` file.
- `ENABLE_SCHEDULER=true` is required in the env file for all
  production-like rows, otherwise scheduled collection/monitoring/AI
  jobs never run. A Redis leader lock now guards the scheduler tick, so
  multiple backend replicas are safe.
- `docker-compose.local.yml` and `candidates` under OA-06/OA-07 are
  kept for image-validation workflows; day-to-day local production use
  is the layered base + `local-prod` override.
