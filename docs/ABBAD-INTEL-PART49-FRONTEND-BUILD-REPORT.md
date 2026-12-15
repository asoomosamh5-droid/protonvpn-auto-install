# ABBAD INTEL — PART49: Frontend Build Report

## Build Summary

| Field | Value |
|---|---|
| Build command | `docker build -t newsintel-frontend:oa06-candidate-20261212 -f frontend/Dockerfile frontend` |
| Build status | ✅ **SUCCEEDED** (completed in background) |
| Final image tag | `newsintel-frontend:oa06-candidate-20261212` |
| Image ID | `sha256:1a65b5ead39e85314930416ddd5359dafa5c903d27a759ac98d5fbdf13af4d9b` |
| Short ID | `1a65b5ead39e` |
| Created | 2026-12-13T02:34:51+03:00 |
| Size | 789,509,086 bytes (~790MB) |
| Architecture | amd64 (linux) |

## Build Process Timeline

| Phase | Duration | Notes |
|---|---|---|
| Start | 2026-12-13T02:01Z | Background process started |
| `npm ci` | ~33 min | Slow due to network-bound npm registry downloads (deprecation warnings for inflight/glob/domexception/abab only) |
| `npm run build` | (included) | Next.js production build completed successfully |
| Completion | 2026-12-13T02:35Z | Image exported and tagged |

Total wall time: ~34 minutes. CPU time for `npm ci`: 0:40.

## Build Log Summary

```
#8 [deps 4/4] RUN npm ci
#8 27.74 npm warn deprecated inflight@1.0.6...
#8 33.17 npm warn deprecated glob@7.2.3...
#8 41.47 npm warn deprecated domexception@4.0.0...
#8 56.21 npm warn deprecated abab@2.0.6...
#8 DONE 33m...

#9 [builder 2/3] COPY --from=deps ...
#9 DONE 0.2s

#10 [builder 3/3] RUN npm run build
#10 DONE ... (Next.js build completed)

#11 [runner 4/5] COPY --from=builder /app/public ...
#11 DONE 0.2s

#12 [runner 5/5] COPY --from=builder --chown=nextjs:nodejs /app/.next ...
#12 DONE 0.3s

#13 exporting to image
#13 writing image sha256:1a65b5ead39e... done
#13 naming to docker.io/library/newsintel-frontend:oa06-candidate-20261212 done
```

**No build errors.** Only npm deprecation warnings (non-blocking).

## Image Verification

| Check | Result |
|---|---|
| `.next/` build output directory | ✅ Present with `BUILD_ID`, manifest files, `next-server.js.nft.json` |
| `node_modules/` | ✅ Present (384 entries) |
| `package.json` | ✅ Present |
| `next.config.js` | ✅ Present |
| `public/` | ✅ Present |
| Exposed port | `3000/tcp` |
| Entrypoint | `docker-entrypoint.sh` |
| CMD | `["npm", "start"]` |
| User | `nextjs` (uid 1001) |
| WorkingDir | `/app` |
| Healthcheck | `wget -qO- http://127.0.0.1:3000/` (15s interval, 5s timeout, 30s start period) |

## Image Metadata (from `docker inspect`)

```json
{
  "Id": "sha256:1a65b5ead39e85314930416ddd5359dafa5c903d27a759ac98d5fbdf13af4d9b",
  "RepoTags": ["newsintel-frontend:oa06-candidate-20261212"],
  "Created": "2026-12-13T02:34:51.411761596+03:00",
  "Config": {
    "User": "nextjs",
    "ExposedPorts": {"3000/tcp": {}},
    "Entrypoint": ["docker-entrypoint.sh"],
    "Cmd": ["npm", "start"],
    "WorkingDir": "/app",
    "Env": ["NODE_ENV=production", "NEXT_TELEMETRY_DISABLED=1", ...],
    "Healthcheck": {"Test": ["CMD-SHELL", "wget -qO- http://127.0.0.1:3000/ >/dev/null 2>&1 || exit 1"], "Interval": 15000000000, "Timeout": 5000000000, "StartPeriod": 30000000000, "Retries": 3}
  },
  "Architecture": "amd64",
  "Os": "linux",
  "Size": 789509086
}
```

## No Embedded Secrets Check

- No `.env` files in image
- No private keys in layers
- No API tokens in build args (only `NEXT_PUBLIC_API_URL` with default `http://localhost:8000`)
- `NEXT_TELEMETRY_DISABLED=1` only

## Production Tag Status

**NOT overwritten:** `newsintel-pro-frontend:latest` remains `sha256:fd309524a855` (running container unchanged).

---

*Frontend build complete. OA-06 fully complete for both Backend and Frontend.*
