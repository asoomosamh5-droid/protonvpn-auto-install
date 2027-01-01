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

/** Connects to the backend /ws/news feed, invalidates
 *  news/stats/sources queries on collection events, auto-reconnects. */
export function useLiveFeed(): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const queryClient = useQueryClient();
  const retryRef = useRef(1000);
  const failedRef = useRef(0);  // Batch 78: consecutive failures since last open

  useEffect(() => {
    let socket: WebSocket | null = null;
    let closed = false;
    let timer: ReturnType<typeof setTimeout>;

    const connect = () => {
      if (closed) return;
      // Batch 78: do not flip back to "connecting" at each attempt start —
      // status is decided on close/open so the badge stops strobing.
      const token = getToken();
      const qs = token ? `?token=${encodeURIComponent(token)}` : "";
      socket = new WebSocket(`${getWsUrl()}${qs}`);
      socket.onopen = () => {
        retryRef.current = 1000;
        failedRef.current = 0;  // Batch 78
        setStatus("live");
      };
      socket.onmessage = () => {
        void queryClient.invalidateQueries({ queryKey: ["news"] });
        void queryClient.invalidateQueries({ queryKey: ["stats"] });
        void queryClient.invalidateQueries({ queryKey: ["sources"] });
        void queryClient.invalidateQueries({ queryKey: ["meta"] });
        void queryClient.invalidateQueries({ queryKey: ["social"] });
        void queryClient.invalidateQueries({ queryKey: ["social-jobs"] });
        void queryClient.invalidateQueries({ queryKey: ["media"] });
        void queryClient.invalidateQueries({ queryKey: ["media-stats"] });
        void queryClient.invalidateQueries({ queryKey: ["rules"] });
      };
      socket.onerror = () => socket?.close();
      socket.onclose = () => {
        if (closed) return;
        failedRef.current += 1;  // Batch 78
        // Stay "connecting" through the first reconnect attempts (backend
        // waking/restarting drops the socket every cycle); only declare
        // "disconnected" after 3 consecutive failures without an open.
        setStatus(failedRef.current >= 3 ? "disconnected" : "connecting");
        timer = setTimeout(connect, retryRef.current);
        retryRef.current = Math.min(retryRef.current * 2, 30000);
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, [queryClient]);

  return status;
}
