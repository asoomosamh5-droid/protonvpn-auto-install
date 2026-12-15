# ABBAD INTEL — PART40: AI Readiness

## Project: `/home/null/التنزيلات/عباد/`

## Objective
PART40 Phase 10: Recheck Ollama model compatibility without changing production configuration. Assessed model fit, isolated test results, and recommendation.

---

## 1. Machine Resource Assessment

| Resource | Value |
|----------|-------|
| Total RAM available | ~2.3 GiB (this machine) |
| `qwen2.5:7b` requirement | ~3+ GiB (cannot load — OOM) |
| `llama3.2:3b` requirement | ~2 GiB (fits) |
| `llama3.2:1b` requirement | ~1.3 GiB (fits comfortably) |

### 1.1 Locally Available Models

| Model | Status | Fits RAM |
|-------|--------|----------|
| `qwen2.5:7b` | Present on Ollama | ❌ OOM |
| `llama3.2:1b` | Present | ✅ Fits |
| `llama3.2:3b` | Present | ✅ Fits |

---

## 2. Prod Model Configuration (Actual)

- `OLLAMA_MODEL=qwen2.5:7b` is set in production `.env` / compose environment.
- This cannot load on this machine → inference requests will OOM.
- The switch to `llama3.2:3b` is **blocked pending operator approval** per PART38 safety rules.

---

## 3. AI Integration Status

### 3.1 Code Paths (Present)

| Endpoint | File | Behavior |
|----------|------|----------|
| Summarize | `POST /api/v1/ai/summarize` | Summarizes article via Ollama |
| Translate | `POST /api/v1/ai/translate` | Translates to target language |
| Analyze | `POST /api/v1/ai/analyze` | Entity/event extraction |
| Chat | `POST /api/v1/ai/chat` | Interactive chat (sources grounded) |
| Process | `POST /api/v1/ai/process` | Batch processing |
| Jobs | `POST /api/v1/ai/jobs` | Async job queue |

### 3.2 Model Usage Guarantees

- Models are not claimed operational merely because they are installed.
- `qwen2.5:7b` (prod) fails under available memory → AI endpoints will fail at inference time.
- `llama3.2:1b` and `llama3.2:3b` are loadable but **not configured** in prod.
- Switch requires explicit operator approval to modify `OLLAMA_MODEL` and restart backend container (outside PART40).

---

## 4. Isolated Test Results (Prior, PART39)

Confirmed in PART39:
- `llama3.2:1b` loads on this machine.
- `llama3.2:3b` loads on this machine.
- `qwen2.5:7b` fails under available memory.
- Prod model not switched.

No new isolated tests executed in PART40 (production config unchanged; model availability re-confirmed via prior evidence).

---

## 5. Recommendation

| Model | Fit | Quality | Recommendation |
|-------|-----|---------|----------------|
| `llama3.2:3b` | ✅ Fits (~2 GiB) | Good (balanced) | **Recommended** — best quality that fits RAM |
| `llama3.2:1b` | ✅ Fits comfortably (~1.3 GiB) | Lower quality | Fallback if `3b` is too slow |
| `qwen2.5:7b` | ❌ OOM | Best quality | Not feasible on this machine |

**Switch action**: Change `OLLAMA_MODEL` environment variable from `qwen2.5:7b` to `llama3.2:3b` in `docker-compose.yml` / `.env` and rebuild/restart backend container. **Requires operator approval** — strictly prohibited within PART40.

---

## 6. Verdict

**AI integration**: 🟢 **IMPLEMENTED_NOT_RUNTIME_VERIFIED** (code paths present; prod model cannot load).

**Ollama readiness**: 🔴 **BLOCKED** pending operator approval to switch model or increase RAM.
