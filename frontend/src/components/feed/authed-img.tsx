"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

/**
 * Batch 41: camera snapshots are proxied through our API.
 * Browser-direct fetches to the snapshot origin (HK TD) stall
 * or blank in end-user networks and risk per-IP throttling;
 * the API server fetches reliably. This component pulls the
 * bytes with the user's auth token (same pattern as report
 * export) and renders via an object URL. While loading or on
 * failure it renders nothing — the cell keeps its background
 * and labels instead of a broken-image glyph.
 *
 * Batch 42: optional refreshMs re-pulls the snapshot on an
 * interval (the keep-last-frame behavior means a failed poll
 * never blanks a live view).
 */
export function AuthedImg({
  cameraId,
  alt = "",
  title,
  className,
  refreshMs,
}: {
  cameraId: number;
  alt?: string;
  title?: string;
  className?: string;
  refreshMs?: number;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const urlRef = useRef<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      try {
        const blob = await api.getCameraSnapshot(cameraId);
        if (cancelled) return;
        const next = URL.createObjectURL(blob);
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        urlRef.current = next;
        setUrl(next);
      } catch {
        if (!cancelled) {
          /* keep the last good frame on screen */
        }
      }
    };
    void load();
    const timer = refreshMs ? setInterval(() => { void load(); }, refreshMs) : undefined;
    return () => {
      cancelled = true;
      if (timer) clearInterval(timer);
      if (urlRef.current) {
        URL.revokeObjectURL(urlRef.current);
        urlRef.current = null;
      }
    };
  }, [cameraId, refreshMs]);
  if (!url) return null;
  return <img src={url} alt={alt} title={title} className={className} />;
}
