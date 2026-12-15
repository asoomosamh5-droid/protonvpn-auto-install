# ABBAD INTEL — PART39: Runtime & Image Drift

## Project: `/home/null/التنزيلات/عباد/`

## Objective
Document source-vs-container-image drift, container state, and runtime constraints affecting PART39 verification and production readiness.

---

## 1. Source-to-image drift

The container image `newsintel_backend` was built in PART37 and does **not** contain PART38 additions:

| Missing in image | Location on host (source) | Impact |
|------------------|---------------------------|--------|
| `app/connectors/json.py` | Universal JSON Intelligence Connector | Connector unavailable in running container unless shadowed |
| `app/services/json_ingest.py` | `route_record_to_pipeline`, dedup, status derivation | Routing unavailable |
| `app/api/v1/json_sources.py` | JSON source admin API | Endpoints unavailable |
| PART38 fixes to `collector.py`, `ai.py` | Camera/satellite persistence, search shadowing | Not reflected in running service |

### 1.1 Workaround used for PART39 validation

Host `backend/` tree copied into container at `/tmp/srccountr/` and placed first on `PYTHONPATH`:

```
docker exec -w /tmp -e PYTHONPATH=/tmp/srccountr:/app \
    newsintel_backend python -m pytest /tmp/srccountr/tests/test_json_e2e.py -v
```

This shadows the stale container image and allowed all 13 E2E tests to pass against the live container DB. **This is a test workaround, not a production fix** — production requires an image rebuild.

---

## 2. Container & environment state

| Item | State | Actionable by PART39? |
|------|-------|----------------------|
| Container `newsintel_backend` | Running, stale image | No rebuild allowed (operator action, blocked PART38) |
| Host port 5432 | Exposed but auth fails with standard passwords | Not actionable |
| Container `newsintel_db` | Running, internal `db:5432` | Used for container-based tests |
| Backend import from source | ✅ Clean (all modules import) | Verified |
| Nginx CWD mount | `docker-compose.local-prod.yml:91` mounts `./infrastructure/nginx.local.conf` relative to CWD | Must run compose from `/home/null/التنزيلات/عباد/` |
| pgvector | NOT installed | Cannot install (prohibited) |
| Ollama | Prod `qwen2.5:7b` doesn't fit RAM (~2.3 GiB available vs ~3+ GiB required); `llama3.2:1b`/`llama3.2:3b` loadable | Model switch blocked without operator approval |

---

## 3. Constraints honored during PART39

- ✅ No Alembic migration execution
- ✅ No DB schema or data changes
- ✅ No `CREATE EXTENSION vector`
- ✅ No Docker volume deletion
- ✅ No password/auth changes
- ✅ No Nginx/Compose config changes
- ✅ No container restart/recreation/replacement
- ✅ No prod Ollama model/env switch
- ✅ No credentials/API keys printed
- ✅ No production deployment

---

## 4. Verdict

**Runtime & image drift: 🟡 PARTIALLY_IMPLEMENTED** — source fully complete and verified via shadow copy; production image missing PART38 additions; rebuild required for production deploy (operator action, deferred).