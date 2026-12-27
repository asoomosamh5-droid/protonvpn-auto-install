"use client";

import { useEffect } from "react";
import { ExternalLink, X } from "lucide-react";

import { AuthedImg } from "@/components/feed/authed-img";
import type { CameraItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/**
 * Batch 42: clicking any camera (dashboard tile or /cameras
 * row) opens this live viewer. The snapshot re-pulls through
 * the API proxy every 5 seconds, so the studio view behaves
 * like a live feed instead of a frozen still. Esc / backdrop
 * click closes.
 */
export function CameraViewer({
  camera,
  onClose,
}: {
  camera: Pick<CameraItem, "id" | "name" | "source_url" | "location_name"> | null;
  onClose: () => void;
}) {
  const { t } = useI18n();
  useEffect(() => {
    if (!camera) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [camera, onClose]);
  if (!camera) return null;
  return (
    <div
      className="fixed inset-0 z-[120] flex items-center justify-center bg-black/90 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="w-full max-w-5xl border border-border bg-card shadow-[0_0_60px_rgba(0,0,0,0.8)]"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between gap-3 px-4 py-3">
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="inline-flex items-center gap-1.5 bg-destructive px-2 py-0.5 font-mono text-[10px] font-bold tracking-[0.18em] text-white" dir="ltr">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" aria-hidden="true" />
              LIVE
            </span>
            <span className="truncate text-sm font-bold" dir="auto">
              {camera.location_name || camera.name}
            </span>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="shrink-0 border border-border p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            aria-label="Close"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex aspect-video w-full items-center justify-center bg-black">
          <AuthedImg
            cameraId={camera.id}
            alt={camera.name}
            refreshMs={5000}
            className="max-h-[70dvh] w-full object-contain"
          />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-[11px] text-muted-foreground">
          <span>{t("cam_autoRefresh")}</span>
          {camera.source_url && (
            <a
              href={camera.source_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1.5 font-bold text-primary hover:underline"
            >
              {t("cam_openLive")}
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
          )}
        </div>
      </div>
    </div>
  );
}
