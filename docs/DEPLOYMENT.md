# NEWSINTEL PRO — Production Deployment Plan (Part 20)

**Status: prepared, NOT executed.** Nothing below has been run against
the existing installation. Wait for explicit operator approval before
switching. All commands run from the workspace root unless noted.

Shorthand used below:

```bash
DC="docker compose -p newsintel --env-file .env.production -f docker-compose.yml -f docker-compose.prod.yml"
```

## 0. Preconditions / operator checklist

- [ ] Real domain decided; DNS pointed at the host (operator action).
- [ ] TLS certificates obtained and placed at `./certs/fullchain.pem`
      and `./certs/privkey.pem` (outside git; mode 0600 on the key).
- [ ] `.env.production` created from `.env.production.example` with
      every `CHANGE_ME_*` replaced by `openssl rand -hex 32` (secret
      key) / `openssl rand -hex 24` (passwords). Never commit it.
- [ ] `BACKEND_CORS_ORIGINS` = `["https://<real-domain>"]`.
- [ ] `infrastructure/nginx.production.conf`: replace
      `newsintel.example.com` with the real domain (2 server blocks).
- [ ] Verified backup taken: `scripts/pg-backup.sh ./backups newsintel`.
- [ ] Decide `ENABLE_SCHEDULER` in `.env.production`.

Note on data: the production override reuses the existing volumes
`newsintel_postgres_data` / `newsintel_redis_data` and networks are new
(`newsintel_edge`, internal `newsintel_data`). The current dev
containers (`newsintel_db`, `newsintel_redis` on the `newsintel`
project) must be stopped before the production containers with the
same names start — Compose will refuse duplicate container names.

## 1. Build production images

```bash
$DC build backend frontend
docker images newsintel-pro-backend newsintel-pro-frontend   # record sizes/IDs
# Tag the release for rollback (fill in the release name):
docker tag newsintel-pro-backend  newsintel-pro-backend:RELEASE
docker tag newsintel-pro-frontend newsintel-pro-frontend:RELEASE
```

## 2. Validate configs before starting anything

```bash
$DC config -q
docker run --rm --add-host backend:127.0.0.1 --add-host frontend:127.0.0.1 \
  -v "$PWD/infrastructure/nginx.production.conf:/etc/nginx/conf.d/default.conf:ro" \
  -v "$PWD/certs:/etc/nginx/tls:ro" nginx:1.27-alpine nginx -t
```

## 3. Stop development stack (operator approval required)

```bash
docker compose -p newsintel stop backend frontend nginx db redis
# (backend/frontend/nginx are not running today; db/redis are — data
#  stays in the named volumes, nothing is deleted)
```

## 4. Apply migrations

```bash
$DC up -d db redis
$DC run --rm backend alembic upgrade head
$DC run --rm backend alembic current     # expect: p7idx001 (head)
```

## 5. Start services

```bash
$DC up -d backend frontend nginx
$DC ps                                   # db/redis have NO host ports;
                                         # backend/frontend/nginx loopback only
```

## 6. Health checks

```bash
curl -fsS http://127.0.0.1:8000/api/v1/health
curl -fsS http://127.0.0.1:8000/api/v1/health/ready
curl -fsS http://127.0.0.1:3000/ >/dev/null   # redirects to /dashboard
curl -kfsS https://<real-domain>/api/v1/health  # via Nginx TLS (adjust -k only for self-signed tests)
```

## 7. Logs

```bash
$DC logs -f backend
$DC logs -f nginx frontend
$DC logs --tail=100 db redis
```

## 8. Stop safely (preserves all data volumes)

```bash
$DC stop                                 # graceful stop, data kept
$DC stop backend frontend nginx          # keep db/redis running
# NEVER: docker compose down -v  (deletes database volumes)
```

## 9. Rollback application images

```bash
# 1) point the services back at the previous release images:
docker tag newsintel-pro-backend:RELEASE newsintel-pro-backend:latest
docker tag newsintel-pro-frontend:RELEASE newsintel-pro-frontend:latest
# 2) recreate app containers only (database untouched):
$DC up -d --force-recreate backend frontend
# 3) if the release also migrated the DB schema, restore from the
#    pre-deploy backup instead — see docs/BACKUP.md (operator only).
```

## 10. After go-live verification

- Register a fresh admin user, verify login, map, alerts, reports, exports.
- Confirm `HSTS_ENABLED=true` is set (only post-TLS) and HTTPS redirect works.
- Schedule `scripts/pg-backup.sh` (cron/systemd timer) + off-host copy.
- Rotate any development credentials that were ever shared.
