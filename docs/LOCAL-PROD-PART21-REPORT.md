# NEWSINTEL PRO — Part 21: Local-only production preparation report

Date: 2026-12-09 · Scope: loopback only (`127.0.0.1:8080`), no domain, no TLS.
Status: **prepared, validated, and DEPLOYED locally (§10).** The running
dev stack was replaced by the local-production stack on existing volumes;
no data was lost (row counts identical before/after).

## 1. Local Nginx status — PASS

- File: `infrastructure/nginx.local.conf` (separate from the HTTPS
  `infrastructure/nginx.production.conf`, which is untouched).
- `listen 80`, `server_name localhost 127.0.0.1`, bound by Compose to host
  `127.0.0.1:8080` only.
- Routes: `/ws/` → `backend:8000` (Upgrade, 3600s read timeout),
  `/api/` → `backend:8000`, `/` → `frontend:3000`.
- `X-Forwarded-For` is **overwritten** with `$remote_addr` (never appended);
  `X-Forwarded-Proto` set from `$scheme` (http). This is what makes
  `TRUST_PROXY_HEADERS=true` safe in this topology.
- Headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`. **No HSTS** (correct for HTTP).
- `client_max_body_size 2m`, edge rate zone 10r/s burst 40 → 429.
- Validation: `nginx -t` with `nginx:1.27-alpine` (nginx 1.27.5) and
  `--add-host backend/frontend` → *syntax is ok / test is successful*.

## 2. Compose status — PASS (render only, nothing started)

- File: `docker-compose.local-prod.yml`, layered over `docker-compose.yml`:
  `docker compose -p newsintel --env-file .env.production.local -f docker-compose.yml -f docker-compose.local-prod.yml …`
  (the HTTPS `docker-compose.prod.yml` remains separate).
- Rendered with a throwaway env file (created, rendered, deleted — verified
  absent afterwards): `config --quiet` OK, 5 services
  (`db, redis, backend, frontend, nginx`).
- **Only published port in the whole render: `127.0.0.1:8080 → nginx:80`.**
  db/redis/backend/frontend publish nothing (`ports: !override []`).
- Networks: `edge` (nginx↔frontend↔backend) and `data` (`internal: true`,
  db↔redis↔backend). Backend is on both; db/redis are not on `edge`.
- Redis gets `--requirepass ${REDIS_PASSWORD:?…}` + matching healthcheck;
  `depends_on: service_healthy` chain db/redis → backend → frontend → nginx
  (image HEALTHCHECKs verified present: backend `/api/v1/health` as
  `appuser`, frontend `/` as `nextjs`).
- Port 8080 was free on the host at preparation time (host-native
  PostgreSQL/Redis on 5432/6379 are unrelated and unused by this stack).

## 3. Volume identity — VERIFIED, reuse guaranteed

| Volume | Mount in container |
|---|---|
| `newsintel_postgres_data` | `newsintel_db:/var/lib/postgresql/data` |
| `newsintel_redis_data` | `newsintel_redis:/data` |

Compose override pins these exact names (`name:` per volume) and the top
level `name: newsintel`, so data is reused regardless of the base file's
`newsintel-pro` project name. **Never `docker compose down -v`.**

## 4. Backup — EXECUTED and VERIFIED

- `scripts/pg-backup.sh` fixed: Compose files are now explicit via
  `NEWSINTEL_COMPOSE_FILES` (default `docker-compose.yml` only — the old
  script auto-appended the HTTPS prod override and failed on
  `${REDIS_PASSWORD:?}` interpolation against the running dev stack).
- Result: `backups/newsintel-20261209-072516.dump`, **151,871 bytes**, mode
  `0600` in a `0700` directory, refuses overwrite.
- SHA-256: `26eae7d5d956d37fb993b70c9617e1b1d3bbb75e7b71400e03fe31b8c90cc249`
- Verified independently: `pg_restore --list` → 407 TOC entries, dbname
  `newsintel`. `backups/` and `.env.production.local` added to `.gitignore`.

## 5. PostgreSQL compatibility — PASS

- Server: **16.16**; image `postgres:16-alpine` (same major line) — the
  existing data directory is compatible with the production image.
- Identity: database `newsintel`, user `newsintel`, `SELECT 1` healthy.
- Alembic: DB `alembic_version = p7idx001` = script head
  `p7idx001_phase7_indexes.py` (down_revision `p6map001`) — no migration
  pending at cutover.
- Data present: users=2, news_articles=10, events=1, audit_logs=82
  (social_posts/notifications/reports=0).

## 6. Production env readiness — TEMPLATE READY, secrets pending (by design)

- `.env.local-prod.example` created with placeholders only:
  `ENVIRONMENT=production`, `DEBUG=false`, `HSTS_ENABLED=false`,
  `TRUST_PROXY_HEADERS=true`, CORS limited to
  `http://127.0.0.1:8080` + `http://localhost:8080`, same-origin
  (`NEXT_PUBLIC_API_URL=` empty, `FRONTEND_URL=http://127.0.0.1:8080`),
  rate limits/body caps/hardening defaults, scheduler off by default.
- **No real `.env.production.local` exists** (throwaway render copies were
  deleted and verified gone). Operator must create it at cutover:
  `cp .env.local-prod.example .env.production.local && chmod 600 …`, then
  generate `SECRET_KEY`/`REDIS_PASSWORD` with `openssl rand -hex`.
- PostgreSQL password: the existing volume was initialized with the dev
  `.env` password. Either (A, interim local-only) reuse that same password
  in the new file, or (B, recommended) change it inside PostgreSQL in the
  same maintenance window *before* starting the prod backend — see §9.
  A new password in the file alone will (correctly, fail-closed) not
  authenticate against the old volume.

## 7. Local URL

After cutover: **http://127.0.0.1:8080** (also `http://localhost:8080`).
Loopback only — unreachable from LAN/internet, no certificate needed.

## 8. Remaining risks / operator decisions

1. **DB password migration (§6):** Option A works instantly but keeps the
   weak dev password (acceptable interim only because db has no host port
   and sits on an internal network). Option B is the secure path.
2. **Frontend rebuild required:** `NEXT_PUBLIC_API_URL` is build-time. The
   current frontend image was built for dev (`localhost:8000`); cutover
   must rebuild frontend with the empty (same-origin) value (§9 step 4).
3. **Redis auth at cutover:** recreating Redis with `--requirepass` keeps
   volume data but requires `REDIS_PASSWORD` set in `.env.production.local`
   *and* supplied via `--env-file` for Compose interpolation (render fails
   fast otherwise — intentional).
4. **Project name discipline:** always `-p newsintel` + both `-f` files.
   Wrong project name or `down -v` would orphan/recreate volumes.
5. **Scheduler:** `ENABLE_SCHEDULER=false` in template — operator decides
   when collection/alert jobs may run in production.
6. HTTP-only by design: fine on loopback; do not expose 8080 beyond the
   host without switching to the HTTPS production setup.

## 9. Exact cutover steps (operator-approved, not yet executed)

```bash
# 0. Fresh verified backup of the CURRENT stack first
NEWSINTEL_COMPOSE_FILES="docker-compose.yml" ./scripts/pg-backup.sh ./backups newsintel
sha256sum backups/newsintel-*.dump   # record; pg_restore --list must pass

# 1. Create the production env from the template (never commit/print it)
cp .env.local-prod.example .env.production.local && chmod 600 .env.production.local
#    Fill: SECRET_KEY + REDIS_PASSWORD via `openssl rand -hex 32|24`.
#    POSTGRES_PASSWORD: Option A = same value as current dev .env;
#    Option B = pick new strong value, then do step 2 before step 5.

# 2. (Option B only) Change DB password inside PostgreSQL, backend down.
#    Use an interactive psql session / prompt so the secret is not in
#    shell history, e.g.:
docker exec -it newsintel_db psql -U newsintel -d newsintel
#    ALTER USER newsintel PASSWORD '<new-value-from-.env.production.local>';

# 3. Validate the render (must pass, only 127.0.0.1:8080 published)
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml config --quiet

# 4. Rebuild frontend same-origin (empty NEXT_PUBLIC_API_URL)
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml build frontend backend

# 5. Start local production (reuses newsintel_postgres_data/newsintel_redis_data)
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml up -d

# 6. Verify
curl -fsS http://127.0.0.1:8080/api/v1/health
curl -fsS http://127.0.0.1:8080/ | head   # login/app shell loads
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml ps
#    Log in at http://127.0.0.1:8080 ; check /ws live feed + alerts.

# Rollback (data volume preserved either way; NEVER down -v):
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml down
# NOTE (Option B executed, §10): the DB password inside PostgreSQL is now
# the strong production one; the old dev .env password no longer
# authenticates. Before restarting the dev stack, set POSTGRES_PASSWORD
# in dev .env to the SAME value as .env.production.local (one line).
docker compose up -d   # back to the development stack
```

## 10. Cutover executed (2026-12-09) — Option B, verified live

1. **Password decision forced by code:** the dev DB password is in
   `_DEV_DB_PASSWORDS` (`backend/app/core/config.py:111`) and production
   validation fails closed — Option A cannot start. Option B was executed.
2. **Fresh backup:** `backups/newsintel-20261209-080259.dump` (151,871 B,
   SHA-256 `06b2ca21137e1dfd05add61d91f7e4b815dbe9308181732288c55de372e6be0f`,
   `pg_restore --list` OK, 407 TOC entries) — in addition to §4's dump.
3. **Secrets:** `.env.production.local` created (mode `0600`, gitignored)
   with generated `SECRET_KEY`/`POSTGRES_PASSWORD`/`REDIS_PASSWORD`
   (hex, ≥48 chars each; values never printed). `ALTER USER newsintel`
   applied via stdin; new-password TCP auth verified (`SELECT 1` → 1).
4. **Build:** `newsintel-backend` + `newsintel-frontend` rebuilt with
   empty `NEXT_PUBLIC_API_URL`; verified no `localhost:8000` baked into
   the JS bundle (same-origin confirmed). Images non-root
   (`appuser`/`nextjs`) with HEALTHCHECKs.
5. **Up:** all 5 containers `healthy`; only `127.0.0.1:8080→80` published
   (db/redis/backend/frontend internal-only, Redis requires auth —
   unauthenticated `PING` → `NOAUTH`).
6. **Live verification through Nginx:**
   - `GET /api/v1/health` → 200 `{"status":"ok","environment":"production"}`.
   - `/dashboard /news /map /alerts /settings` → 200 with content;
     `/` → 307 (Next RSC redirect to dashboard, handled client-side,
     same behavior as the Phase-7 staging verification).
   - `GET /api/v1/auth/me` without token → 401 `Not authenticated`.
   - Headers: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy:
     no-referrer`; no HSTS (HTTP loopback, by design).
   - WS `/ws/news` handshake → 101 for anonymous (public broadcast by
     design, `backend/app/main.py:143-170`); private user channels
     require a valid access token for an active user.
   - Data intact post-cutover: users=2, articles=10, events=1,
     audit_logs=82, Alembic `p7idx001` — identical to pre-cutover.
7. **Scheduler** remains off (`ENABLE_SCHEDULER=false`) pending operator
   decision. Production URL: **http://127.0.0.1:8080**.
