"use client";

import { useEffect, useState } from "react";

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
 */
export function AuthedImg({
  cameraId,
  alt = "",
  title,
  className,
}: {
  cameraId: number;
  alt?: string;
  title?: string;
  className?: string;
}) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    api
      .getCameraSnapshot(cameraId)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => {
        if (!cancelled) setUrl(null);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [cameraId]);
  if (!url) return null;
  return <img src={url} alt={alt} title={title} className={className} />;
}
