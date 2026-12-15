# ABBAD INTEL Part 36 — Nginx Mount Typo Investigation Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART 36 — Production Readiness  
**Scope:** docker-compose.local-prod.yml line 91 Nginx volume mount path mismatch

---

## 1. Finding

Line 91 of `docker-compose.local-prod.yml`:

```yaml
    volumes:
      - ./infrastructure/nginx.local.conf:/etc/nginx/conf.d/default.conf:ro
```

This is a **relative bind mount**. Docker Compose resolves `./infrastructure/nginx.local.conf` relative to the **current working directory** where `docker compose` is invoked — NOT relative to the compose file location.

### Actual filesystem layout

```
/home/null/التنزيلات/
  عباد/              <- ACTUAL project dir (contains docker-compose.local-prod.yml)
    infrastructure/
      nginx.local.conf     <- EXISTS
  عبده/              <- SIBLING dir (empty except infrastructure/)
    infrastructure/
      nginx.local.conf     <- EXISTS (different content)
```

### Error condition

When `docker compose` is invoked from `/home/null/التنزيلات/عبده/` instead of `/home/null/التنزيلات/عباد/`:

```
./infrastructure/nginx.local.conf  =>  /home/null/التنزيلات/عبده/infrastructure/nginx.local.conf
                                             ^^^^^^^^^^  WRONG DIRECTORY
```

Expected:
```
./infrastructure/nginx.local.conf  =>  /home/null/التنزيلات/عباد/infrastructure/nginx.local.conf
                                             ^^^^^^^^^  CORRECT DIRECTORY
```

### Container evidence

- `newsintel_nginx` exited with code 127 — mount source not found
- Nginx edge (`:8080`) BLOCKED — frontend reachable only directly on `:3000`, backend not reachable on host `:8000`
- Edge access via Nginx required for production topology (browser -> nginx -> frontend/backend)

---

## 2. Root Cause

Docker Compose relative-path bind mounts resolve from invocation CWD, not compose-file directory. No absolute path used, so CWD determines the source path.

---

## 3. Fix Options

| Option | Description | Production Config Change? |
|--------|-------------|--------------------------|
| A | Run compose from correct directory: `cd /home/null/التنزيلات/عباد/` before `docker compose ... up -d nginx` | No |
| B | Use absolute path in line 91: `/home/null/التنزيلات/عباد/infrastructure/nginx.local.conf` | Yes (line edit) |
| C | Copy `infrastructure/nginx.local.conf` into sibling `عبده/infrastructure/` | No |

**Recommended:** Option A (run from correct directory) — no production config change required.

---

## 4. Verification Command

```bash
cd /home/null/التنزيلات/عباد
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml config --quiet
# then:
docker compose -p newsintel --env-file .env.production.local \
  -f docker-compose.yml -f docker-compose.local-prod.yml up -d nginx
```

---

## 5. Constraints Honored

- No migrations applied
- No `docker compose down -v`
- No production config values changed (env vars untouched)
- No service restarts beyond nginx restart (needed for fix)
- No secrets printed
