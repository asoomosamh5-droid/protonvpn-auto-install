# NEWSINTEL PRO — Backup & Recovery (Part 20)

Scope: PostgreSQL is the only stateful store that must be backed up.
Redis is a cache/rate-limit backend and is rebuilt empty; uploaded
media/report payloads live in PostgreSQL.

## Backup (custom format, verified)

```bash
# from the workspace root, stack running (production override if in use)
scripts/pg-backup.sh ./backups newsintel
# → backups/newsintel-YYYYMMDD-HHMMSS.dump (mode 0600, pg_restore --list verified)
```

Equivalent manual command:

```bash
docker compose -p newsintel -f docker-compose.yml -f docker-compose.prod.yml \
  exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Fc' \
  > backups/newsintel-$(date +%Y%m%d-%H%M%S).dump
```

Notes:
- `-Fc` = compressed custom format; supports selective restore and
  `pg_restore --list` verification (the script does this automatically).
- The dump is taken online (no downtime) but is **not** a filesystem
  snapshot; restore semantics are transaction-consistent as of dump start.
- Never write backups into a directory that gets committed to git;
  `backups/` is not ignored by default — add it to `.gitignore` or
  store backups outside the checkout (recommended: separate disk/host).

## Backup verification

```bash
# TOC readable?
docker compose -p newsintel exec -T db pg_restore --list < backups/newsintel-<stamp>.dump | head

# Table counts after a restore (sanity):
psql via container:  SELECT count(*) FROM news_articles;  -- etc.
```

Test restores MUST go to a throwaway database/project (as done in the
Part 19 staging run), never against the live database without a
separate, explicit operator decision.

## Retention recommendations

- Daily backups: keep **7**.
- Weekly backups (e.g. Sunday): keep **4**.
- Pre-deploy/pre-migration backup: keep until the release is proven,
  minimum **2** releases.
- Keep at least one copy off-host (different disk or object storage),
  encrypted at rest. Backups contain full application data — treat
  them as secrets (0600, restricted access).

Example cleanup (after verifying newer backups):

```bash
ls -1t backups/newsintel-*.dump | tail -n +9 | xargs -r rm --
```

## Restore procedure (operator-supervised only)

> WARNING: restoring replaces the target database contents. Never run
> this against the existing/production database as a "test". Do not run
> it without a fresh verified backup of the current state first.

1. Stop writers: `docker compose stop backend` (db stays up).
2. Take a fresh backup of the current state (above) and verify it.
3. Restore into the **same** database (matches dump ownership):
   ```bash
   docker compose -p newsintel exec -T db \
     sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists' \
     < backups/newsintel-<stamp>.dump
   ```
   `--clean --if-exists` drops existing objects first; without it,
   restore fails on existing tables. For a from-scratch recovery,
   restore into an empty database instead and skip `--clean`.
4. Verify: `alembic current` shows `p7idx001` (or the dump's revision),
   row counts for `news_articles`, `users`, `events` look sane.
5. Restart backend, run health checks (docs/DEPLOYMENT.md), watch logs.

### From-scratch disaster recovery
1. `docker compose up -d db` on a clean host/volume.
2. Restore the dump into the empty `newsintel` database (step 3, no `--clean`).
3. `alembic upgrade head` if the dump predates the current revision.
4. Start redis/backend/frontend/nginx; verify `/api/v1/health/ready`.

## What is NOT covered
- Redis contents (acceptable: ephemeral by design).
- TLS private keys and `.env.production` — back them up separately,
  offline, with the same secrecy as database dumps. Losing
  `SECRET_KEY` invalidates all sessions/tokens; losing the DB
  password blocks service start until changed in both Postgres and env.
