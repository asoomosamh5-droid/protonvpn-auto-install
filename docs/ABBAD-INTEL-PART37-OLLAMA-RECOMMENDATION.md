# ABBAD INTEL Part 37 — Ollama Recommendation Report

**Version:** 1.0  
**Date:** 2026-12-11  
**Phase:** PART37  
**Task 4 Status:** PARTIAL (config unchanged — operator action)  
**Test Status:** UNIT TESTED  

---

## 1. Test Results (from backend container via `docker exec`)

| Model | Load/Inference | Arabic | English |
|-------|----------------|--------|---------|
| `qwen2.5:7b` | **FAIL** (times out; memory limit) | — | — |
| `llama3:latest` | **FAIL** (2.5 GiB required, 2.3 GiB available) | — | — |
| `llama3.2:1b` | **OK** | Response returned Arabic text | OK |
| `llama3.2:3b` | **OK** | Arabic response ("أصغر بحر في الصين") | English OK |

## 2. Backend behavior on failure

- `ai_status` endpoint reports the provider as configured (env-based), independent of actual model load. When the model cannot load, chat returns `insufficient_information`/degraded behavior rather than crashing the backend.
- Traditional news retrieval and search (keyword-entity mode) do **not** depend on Ollama and continue to function when Ollama is unavailable.

## 3. Recommendation

**Switch `OLLAMA_MODEL` in `.env.production.local` from `qwen2.5:7b` to `llama3.2:3b`.**

- `llama3.2:3b` loads within the host's available memory and produces coherent English/Arabic output.
- `llama3.2:1b` is a viable fallback if latency matters more than quality.
- **No runtime change was made in PART37.** This remains an operator action (requires environment change + service restart).

## 4. Fallback summary

There is **no automatic model fallback** in the backend. If the configured model fails to load, AI chat degrades gracefully (no crash) but returns degraded responses. An explicit model switch is required.

---

## 5. Constraints Honored

- No `.env.production.local` modification
- No OLLAMA_MODEL change
- No service restart
- No secrets printed
