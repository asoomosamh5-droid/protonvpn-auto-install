# PART51 — Issue A: Next.js SSR/ISR Backend URL Root Cause

## Executive Summary

The frontend image contains a **build-time** backend URL (`http://localhost:8000`) baked into the Next.js rewrites and client-side bundles during `next build`. This URL is the default value of the Docker build argument `NEXT_PUBLIC_API_URL` in `/frontend/Dockerfile`. Because the value is captured at build time and inlined into the compiled output, setting `NEXT_PUBLIC_API_URL=http://backend:8000` at compose runtime has **no effect** on the rewrite destination or on bundled client-side constants. Inside the frontend container, `localhost:8000` refers to the frontend container itself, so SSR/ISR proxy calls fail with `ECONNREFUSED`.

## Evidence — Where the URL Is Defined

### 1. Dockerfile build-time argument

File: `/frontend/Dockerfile` (lines 10–11)

```dockerfile
ARG NEXT_PUBLIC_API_URL=http://localhost:8000
ENV NEXT_PUBLIC_API_URL=$NEXT_PUBLIC_API_URL
```

The `ENV` is set **before** `RUN npm run build`, so Next.js reads this value during build and inlines it wherever `process.env.NEXT_PUBLIC_API_URL` appears in code that runs at build or prerender time.

### 2. next.config.js rewrite destination

File: `/frontend/next.config.js`

```js
const apiBase = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000")
  .replace(/\/api\/v1\/?$/, "")
  .replace(/\/$/, "");

const nextConfig = {
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${apiBase}/api/:path*`,
      },
    ];
  },
};
```

The rewrites manifest (`/.next/routes-manifest.json`) is generated during `next build` and contains the resolved `destination` URL. At runtime the Next.js standalone server reads this manifest from disk; it does **not** re-evaluate `next.config.js` against runtime env vars (unless using `next dev` or re-reading config with dynamic env). Therefore the rewrite destination is permanently baked to whatever `NEXT_PUBLIC_API_URL` was at build time.

When the OA-06 candidate image was built, the build arg either defaulted to `http://localhost:8000` or was supplied as such. Either way, the compiled rewrites point to `http://localhost:8000/api/:path*`.

### 3. Client-side API client

File: `/frontend/src/lib/api.ts` (lines 4–6)

```ts
const API_BASE = process.env.NEXT_PUBLIC_API_URL
  ? `${process.env.NEXT_PUBLIC_API_URL.replace(/\/$/, "")}/api/v1`
  : "/api/v1";
```

Two behaviors:

- **Browser-side** (`fetch` in a client component): `process.env.NEXT_PUBLIC_API_URL` is replaced at build time by Webpack's DefinePlugin with the literal build-time value. If the build had `http://localhost:8000`, the browser bundle contains `http://localhost:8000/api/v1/...`. This happens to *work* when the user's browser is on the same host (localhost resolves to the host, where the backend is published on port 8000) and CORS allows the origin.
- **If `NEXT_PUBLIC_API_URL` is empty at build time**: `API_BASE` compiles to `"/api/v1"`, and browser calls go to the same origin (`http://localhost:3000/api/v1/...`), delegating to the Next.js rewrite proxy. This is the intended production topology with nginx in front, where nginx proxies `/api/v1` to the backend. But it breaks in the current topology because the rewrite destination is wrong.

### 4. Runtime environment variable (compose)

File: `/docker-compose.local.yml` (lines 36–37)

```yaml
environment:
  NEXT_PUBLIC_API_URL: http://backend:8000
```

This sets the env var on the running container. However:

- The **rewrite destination** in `.next/routes-manifest.json` was already fixed at build time.
- The **client bundle** has the build-time literal inlined.
- SSR/ISR `fetch` calls in server components / `getStaticProps` / API routes that read `process.env.NEXT_PUBLIC_API_URL` at request time *could* see the runtime value — **but only if** that code reads the variable at request time rather than using the compiled rewrite. In this codebase the central API client is used by client components (browser) and server components alike; the server-side render path evaluates `API_BASE` in the Node process, where `process.env.NEXT_PUBLIC_API_URL` **is** the runtime env (`http://backend:8000`). Wait — is that true?

Let me be precise. There are three distinct code paths:

| Path | Where it runs | Value source | Current behavior |
|------|--------------|--------------|------------------|
| **Next.js rewrites** (browser → `/api/v1/*` → proxy) | Next.js server process, reads `routes-manifest.json` | **Baked at build time** | `http://localhost:8000` → `ECONNREFUSED ::1:8000` inside container → **500** |
| **API client from browser** (`fetch(API_BASE...)` in client components) | Browser JS | **Baked at build time** (DefinePlugin literal) | `http://localhost:8000/api/v1/...` resolves on user's host → works via CORS |
| **API client from server components / SSR / ISR** | Next.js server Node process | **Runtime `process.env`** | `API_BASE = http://backend:8000/api/v1` → Docker DNS resolves → should work *if* called server-side |

So the defect is **specifically the rewrite proxy path**, not all SSR paths. The browser can either:
- Call `http://localhost:8000/api/v1/...` directly (works via CORS, currently the case because the build arg defaulted to `localhost`), OR
- Call relative `/api/v1/...` and rely on the rewrite (fails with 500).

The observed behavior in PART50 (`/api/v1/meta` via `http://localhost:3000/api/v1/meta` → 500) confirms the rewrite path is broken. Client-side calls that bypass the rewrite (direct to `:8000`) succeed because the baked browser literal is `localhost:8000` and the browser is on the same machine.

### 5. SSR vs ISR

- **ISR / SSG**: executed at build time or during revalidation on the server. Revalidation runs the data-fetching code in the Node process with runtime env. If the code uses `API_BASE` (runtime env on server), it resolves `http://backend:8000`. But static prerendering that ran **at build time** embedded whatever data was fetched then; the build had no backend available (build context is clean), so pages that depend on backend data at build time either failed silently, used fallback empty data, or are client-rendered. The predominant pattern in this app is client-side rendering with the API client (see `api.ts` usage in components), so the visible impact is low.
- **SSR (server components)**: evaluated at request time in the Node process — runtime env applies, so SSR API calls *can* work. But if any SSR code path hits the rewrite proxy instead of calling the backend directly, it fails.

### 6. Frontend API routes (if any)

There is no `src/app/api/` route handler in this frontend that proxies manually; the only proxy mechanism is the declarative rewrite in `next.config.js`. If a future API route were added using `process.env.NEXT_PUBLIC_API_URL` server-side, it would read the runtime value.

### 7. Docker Compose internal service name

- `docker-compose.local.yml` defines services `backend` and `frontend` sharing the network `newsintel_newsintel_net` (external).
- Docker's embedded DNS resolves service names (`backend`) to container IPs on shared networks.
- `http://backend:8000` is therefore a valid, portable internal URL. The backend container listens on port 8000 inside the network (published as `8000:8000` to the host, but the in-network port is simply 8000).

## Is a Runtime Env Var Sufficient? — No (for rewrites)

**Rewrites**: NO. The destination is compiled into `routes-manifest.json` at build time. Runtime env changes do not alter it. A runtime-only fix would require modifying the running server to read env dynamically — Next.js does re-read `next.config.js` on server start in some modes, but the standalone output (`output: 'standalone'` is not used here; the Dockerfile copies the full `.next` and runs `npm start`) — with `next start`, `next.config.js` rewrites are evaluated from the manifest, not re-evaluated. To be safe, assume a rebuild is required for the rewrite path.

**Client bundle**: NO. The literal is inlined by the bundler.

**Server-side SSR fetch via `API_BASE`**: This path *does* read runtime env and works. But browser calls to relative `/api/v1` (the natural fallback when `NEXT_PUBLIC_API_URL` is empty) hit the broken rewrite.

## Does the Correct Solution Require a New Frontend Image? — Yes (recommended)

Two candidate strategies:

### Strategy 1 (Recommended): Rebuild with correct build arg

Rebuild the frontend image with:

```dockerfile
ARG NEXT_PUBLIC_API_URL=http://backend:8000
```

so the baked rewrite destination and browser literal are `http://backend:8000`. Consequences:

- **Rewrite path**: Browser → `frontend:3000/api/v1/...` → Next server proxies to `http://backend:8000/api/v1/...` via Docker DNS. Works inside the container network. The rewrite is handled server-side by Next, so no CORS is needed for these calls.
- **Direct browser calls**: If `API_BASE` compiles to `http://backend:8000/api/v1`, the **browser** (running on the host) cannot resolve the Docker-internal hostname `backend`. Browser fetch to `http://backend:8000` would fail DNS resolution on the client machine.

Wait — this is the classic split-URL problem. The browser needs a host-reachable URL (`http://localhost:8000`); the server-side proxy needs an in-network URL (`http://backend:8000`). A single baked value cannot satisfy both.

### Strategy 2 (Best): Split the URLs

- **Browser**: `NEXT_PUBLIC_API_URL` empty at build → `API_BASE = "/api/v1"` (relative). Browser calls go to the same origin (`localhost:3000`), which the Next rewrite proxies server-side.
- **Rewrite destination**: must be `http://backend:8000` — but the rewrite is baked from `NEXT_PUBLIC_API_URL` in `next.config.js`. If `NEXT_PUBLIC_API_URL` is empty at build, `apiBase` falls back to `http://localhost:8000` (per the `|| "http://localhost:8000"` in `next.config.js`) → still broken.

So Strategy 2 requires a code change to `next.config.js` to use a **separate server-only variable** for the rewrite destination, e.g.:

```js
const apiBase = (
  process.env.API_INTERNAL_URL        // server-only, runtime or build arg
  || process.env.NEXT_PUBLIC_API_URL   // legacy fallback
  || "http://localhost:8000"
).replace(/\/api\/v1\/?$/, "").replace(/\/$/, "");
```

But rewrites are still baked at build time. To make the rewrite destination configurable at **runtime**, the standard Next.js approach is:

- Use `output: 'standalone'` and set the rewrite via a custom server, OR
- Accept the build-time binding and build **two** images (or rebuild with the correct arg for the target topology), OR
- Move the proxy out of Next.js entirely (nginx in front proxies `/api/v1` to `backend:8000`), which is the production topology this project already has in `docker-compose.prod.yml` — but was removed in the local topology for simplicity.

### Strategy 3 (Minimal, no code change): Rebuild with `NEXT_PUBLIC_API_URL=http://backend:8000` and change browser behavior

If the frontend is rebuilt with `NEXT_PUBLIC_API_URL=http://backend:8000`:

- Rewrite works (server-side proxy to Docker DNS).
- Browser `API_BASE` becomes `http://backend:8000/api/v1` → **browser cannot resolve `backend`** → client-side API calls break.

Unless the client code is changed to always use relative URLs and rely on the rewrite. That is a code change in `api.ts` (ignore `NEXT_PUBLIC_API_URL` in the browser) plus a rebuild.

### Strategy 4 (Runtime-only workaround, no rebuild): Host network / extra_hosts

Add `extra_hosts: ["backend:host-gateway"]` to the frontend service so `backend` resolves to the host gateway, and... this still doesn't fix the baked `localhost:8000` rewrite (localhost inside the container is the container itself, not the host).

Alternatively, override the baked manifest by mounting a patched `routes-manifest.json` — fragile and not recommended.

## Conclusion for Issue A

- **Root cause**: Build-time `ARG NEXT_PUBLIC_API_URL=http://localhost:8000` in the Dockerfile bakes `localhost:8000` into Next.js rewrites and browser bundles. Runtime compose env cannot change baked values.
- **Smallest safe solution**: A frontend image rebuild is required. The minimal correct change depends on the chosen topology:
  1. **Preferred (production-consistent)**: Rebuild with `NEXT_PUBLIC_API_URL` **empty** (so browser uses relative `/api/v1`), and modify `next.config.js` to read the rewrite destination from a server-only build arg `API_INTERNAL_URL=http://backend:8000`. This gives: browser → same-origin `/api/v1` → Next rewrite → `backend:8000` (Docker DNS). No CORS dependency, no host assumption, no public exposure of internal port (the rewrite is server-side on the container network; the backend port 8000 remains published to host only because the local topology publishes it — in production it should not be published).
  2. **Alternative**: Keep direct browser→backend CORS calls (current working path) and fix only the rewrite by rebuilding with `NEXT_PUBLIC_API_URL=http://backend:8000` **plus** a code change so the browser ignores the public URL and always uses relative paths. Functionally equivalent to option 1 but touches `api.ts` instead of `next.config.js`.
- **Code changes required**: At least one of `next.config.js` or `frontend/src/lib/api.ts`, plus a Dockerfile/compose build-arg change. A rebuild is unavoidable.
- **Do not**: publish internal ports, hardcode host IPs, or rely on runtime env to fix baked rewrites.

## Verification Commands (for the eventual fix — not run in PART51)

```bash
# After rebuild, from inside the frontend network:
docker compose exec frontend wget -qO- http://backend:8000/api/v1/health
# Browser path:
curl -s http://localhost:3000/api/v1/health   # should proxy via rewrite → 200
# Confirm no localhost baked in manifest:
docker compose exec frontend grep -o '"destination":"[^"]*"' .next/routes-manifest.json
```

## Files Involved

| File | Role |
|------|------|
| `frontend/Dockerfile` | Build arg default `NEXT_PUBLIC_API_URL=http://localhost:8000` (remove/change) |
| `frontend/next.config.js` | Rewrite destination derived from `NEXT_PUBLIC_API_URL` (split to server-only var) |
| `frontend/src/lib/api.ts` | `API_BASE` from `NEXT_PUBLIC_API_URL` (browser should use relative path) |
| `docker-compose.local.yml` | Runtime `NEXT_PUBLIC_API_URL: http://backend:8000` (insufficient alone; remove or repurpose) |
| `.env.production.local` | `NEXT_PUBLIC_API_URL=` (empty — correct for same-origin prod topology) |
