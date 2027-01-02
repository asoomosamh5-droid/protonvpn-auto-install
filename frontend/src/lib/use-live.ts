"use client";

import { useEffect, useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";

import { getToken } from "@/lib/api";

export type LiveStatus = "live" | "connecting" | "disconnected";

/** Derives the WebSocket base URL from NEXT_PUBLIC_API_URL.
 *  - If NEXT_PUBLIC_API_URL is set (e.g. https://api.example.com), WS connects to wss://api.example.com/ws/news
 *  - If empty (same-origin /api/v1 via Next rewrites), WS connects to same-origin /ws/news (Nginx proxies /ws/ to backend) */
function getWsUrl(): string {
  const apiUrl = process.env.NEXT_PUBLIC_API_URL?.trim();
  if (!apiUrl) return `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/news`;

  try {
    const u = new URL(apiUrl);
    const wsProto = u.protocol === "https:" ? "wss:" : "ws:";
    return `${wsProto}//${u.host}/ws/news`;
  } catch {
    return `${window.location.protocol === "https:" ? "wss:" : "ws:"}//${window.location.host}/ws/news`;
  }
}

/** Connects to the backend /ws/news feed, invalidates news/stats/sources
 *  queries on collection events, auto-reconnects.
 *
 *  Batch 87: this used to sit completely idle — the server sent nothing,
 *  the client sent nothing — so proxies/NAT dropped the socket within
 *  minutes and the topbar strobed live→disconnected→live ("تفصل ثم
 *  تتصل") even though the platform and the user's internet were fine.
 *  Now: the server pings every 20s and we answer "pong"; a 75s-silence
 *  watchdog recycles a half-open socket proactively; "disconnected" is
 *  only declared after 60s without a live socket (a Render restart
 *  shows amber "connecting" instead of a red alarm); reconnects also
 *  fire immediately on tab-focus/`online` instead of waiting out the
 *  backoff; and query invalidations are coalesced to at most one batch
 *  per 2.5s so a burst of collection events can't hammer the backend. */
export function useLiveFeed(): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const queryClient = useQueryClient();
  const retryRef = useRef(1000);
  const failedRef = useRef(0);

  useEffect(() => {
    let socket: WebSocket | null = null;
    let closed = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let watchdog: ReturnType<typeof setInterval> | undefined;
    let invTimer: ReturnType<typeof setTimeout> | undefined;
    let graceTimer: ReturnType<typeof setTimeout> | undefined;  // Batch 90
    let lastLiveAt = Date.now();
    let lastSeenAt = Date.now();
    let lastInvAt = 0;

    const invalidateAll = () => {
      lastInvAt = Date.now();
      void queryClient.invalidateQueries({ queryKey: ["news"] });
      window.dispatchEvent(new CustomEvent("abbad:news-refresh"));  // Batch 91: ["news"] never matched the feed ["news-inf"] key
      void queryClient.invalidateQueries({ queryKey: ["stats"] });
      void queryClient.invalidateQueries({ queryKey: ["sources"] });
      void queryClient.invalidateQueries({ queryKey: ["meta"] });
      void queryClient.invalidateQueries({ queryKey: ["social"] });
      void queryClient.invalidateQueries({ queryKey: ["social-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["media"] });
      void queryClient.invalidateQueries({ queryKey: ["media-stats"] });
      void queryClient.invalidateQueries({ queryKey: ["rules"] });
    };
    const scheduleInvalidate = () => {
      const wait = 2500 - (Date.now() - lastInvAt);
      if (wait <= 0) {
        invalidateAll();
      } else if (!invTimer) {
        invTimer = setTimeout(() => { invTimer = undefined; invalidateAll(); }, wait);
      }
    };

    const connect = () => {
      if (closed) return;
      const token = getToken();
      const qs = token ? `?token=${encodeURIComponent(token)}` : "";
      socket = new WebSocket(`${getWsUrl()}${qs}`);
      socket.onopen = () => {
        retryRef.current = 1000;
        failedRef.current = 0;
        lastLiveAt = Date.now();
        lastSeenAt = Date.now();
        if (graceTimer) { clearTimeout(graceTimer); graceTimer = undefined; }  // Batch 90
        setStatus("live");
      };
      socket.onmessage = (ev) => {
        lastSeenAt = Date.now();
        let type = "";
        try { type = (JSON.parse(String(ev.data)) as { type?: string })?.type ?? ""; } catch { /* plain text */ }
        if (type === "ping") {
          try { socket?.send("pong"); } catch { /* socket closing */ }
          return;  // heartbeat — never a reason to refetch
        }
        if (type === "pong") return;
        scheduleInvalidate();
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (closed) return;
        failedRef.current += 1;
        // Batch 90: 12s grace before amber — deploy restarts / LB churn
        // previously strobed live->connecting->live ("انقطاع لحظي").
        if (graceTimer) clearTimeout(graceTimer);
        graceTimer = setTimeout(() => {
          if (!closed) setStatus(failedRef.current >= 3 && Date.now() - lastLiveAt > 60000 ? "disconnected" : "connecting");
        }, 12000);
        const backoff = retryRef.current * (0.8 + Math.random() * 0.4);
        timer = setTimeout(connect, backoff);
        retryRef.current = Math.min(retryRef.current * 2, 15000);
      };
    };

    // Half-open detector: server pings every 20s, so 75s of total silence
    // means a corpse socket — recycle it now instead of waiting forever.
    watchdog = setInterval(() => {
      if (!closed && socket && socket.readyState === WebSocket.OPEN && Date.now() - lastSeenAt > 120000) {  // Batch 90: was 75s — free-tier loop stalls recycled healthy sockets
        try { socket.close(); } catch { /* already closing */ }
      }
    }, 10000);

    const wake = () => {
      if (closed) return;
      if (!socket || socket.readyState === WebSocket.CLOSED || socket.readyState === WebSocket.CLOSING) {
        if (timer) { clearTimeout(timer); timer = undefined; }
        connect();
      }
    };
    const onVisible = () => { if (document.visibilityState === "visible") wake(); };
    document.addEventListener("visibilitychange", onVisible);
    window.addEventListener("online", wake);

    connect();
    return () => {
      closed = true;
      if (timer) clearTimeout(timer);
      if (watchdog) clearInterval(watchdog);
      if (graceTimer) clearTimeout(graceTimer);  // Batch 90
      if (invTimer) clearTimeout(invTimer);
      document.removeEventListener("visibilitychange", onVisible);
      window.removeEventListener("online", wake);
      socket?.close();
    };
  }, [queryClient]);

  return status;
}
