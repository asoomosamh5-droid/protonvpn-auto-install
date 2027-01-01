// Batch 79: keep-alive self-ping. Render free web services spin down
// after 15 minutes without inbound HTTP traffic; requesting our own
// public /api/v1/health every 9 minutes (RENDER_EXTERNAL_URL is injected
// by Render) keeps this frontend awake permanently — and the request
// also traverses the Next rewrite to the backend. No-op off Render.
export async function register() {
  if (process.env.NEXT_RUNTIME !== "nodejs") return;
  const base = (process.env.RENDER_EXTERNAL_URL ?? "").replace(/\/$/, "");
  if (!base) return;

  const ping = async () => {
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), 20000);
    try {
      await fetch(`${base}/api/v1/health`, { signal: ctrl.signal });
    } catch {
      /* service waking — the next ping lands in 9 minutes */
    } finally {
      clearTimeout(timer);
    }
  };

  const timer = setInterval(ping, 9 * 60 * 1000);
  (timer as { unref?: () => void }).unref?.();
}
