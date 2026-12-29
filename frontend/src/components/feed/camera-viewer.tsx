"use client";

import { useEffect, useRef, useState } from "react";
import { ExternalLink, X } from "lucide-react";

import { AuthedImg } from "@/components/feed/authed-img";
import type { CameraItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/**
 * HLS player for true video cameras (Batch 43): native HLS on
 * Safari, otherwise lazy-loaded hls.js. Any fatal playback
 * failure reports back so the viewer falls back to the
 * 2-second stills stream instead of a black box.
 */
function HlsVideo({ src, onFail }: { src: string; onFail: () => void }) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const failRef = useRef(onFail);
  failRef.current = onFail;
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    let cancelled = false;
    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = src;
      return;
    }
    let hls: { destroy: () => void } | null = null;
    import("hls.js")
      .then((mod) => {
        if (cancelled || !videoRef.current) return;
        const Hls = mod.default;
        if (!Hls.isSupported()) {
          failRef.current();
          return;
        }
        const player = new Hls();
        hls = player;
        player.loadSource(src);
        player.attachMedia(videoRef.current);
        player.on(Hls.Events.ERROR, (_evt, data) => {
          if (data?.fatal) failRef.current();
        });
      })
      .catch(() => failRef.current());
    return () => {
      cancelled = true;
      hls?.destroy();
    };
  }, [src]);
  return (
    <video
      ref={videoRef}
      className="h-full w-full"
      autoPlay
      muted
      playsInline
      controls
      preload="auto"
      onError={() => failRef.current()}
    />
  );
}

/**
 * Batch 42/43: clicking any camera (dashboard tile or
 * /cameras row) opens this viewer. Video cameras (HLS
 * stream_url, e.g. Caltrans) play real motion video; snapshot
 * cameras (HK TD publishes JPEG stills only, ~1 per minute)
 * re-pull through the API proxy on an interval. Esc / backdrop
 * click closes.
 */
export function CameraViewer({
  camera,
  onClose,
}: {
  camera: Pick<CameraItem, "id" | "name" | "source_url" | "location_name" | "stream_url"> | null;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const [videoFailed, setVideoFailed] = useState(false);
  useEffect(() => {
    setVideoFailed(false);
  }, [camera?.id]);
  useEffect(() => {
    if (!camera) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [camera, onClose]);
  if (!camera) return null;
  const useStream = !!camera.stream_url && !videoFailed;
  return (
    <div
      className="fixed inset-0 z-[120] bg-black/50"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="absolute right-3 bottom-3 w-[min(460px,94vw)] border border-cyan-400/40 bg-[#081220]/95 shadow-[0_0_40px_rgba(34,211,238,0.35)]"
        onClick={(e) => e.stopPropagation()}
        style={{ clipPath: "polygon(18px 0, 100% 0, 100% calc(100% - 18px), calc(100% - 18px) 100%, 0 100%, 0 18px)" }}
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
        {useStream ? (
          <div className="aspect-video w-full bg-black">
            <HlsVideo
              key={camera.id}
              src={camera.stream_url as string}
              onFail={() => setVideoFailed(true)}
            />
          </div>
        ) : (
          <div className="flex aspect-video w-full items-center justify-center bg-black">
            <AuthedImg
              cameraId={camera.id}
              alt={camera.name}
              refreshMs={camera.stream_url ? 2000 : 5000}
              className="max-h-[70dvh] w-full object-contain"
            />
          </div>
        )}
        <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 text-[11px] text-muted-foreground">
          <span>{camera.stream_url && !videoFailed ? t("cam_liveStream") : t("cam_autoRefresh")}</span>
          {(camera.stream_url || camera.source_url) && (
            <a
              href={(camera.stream_url || camera.source_url) as string}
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
