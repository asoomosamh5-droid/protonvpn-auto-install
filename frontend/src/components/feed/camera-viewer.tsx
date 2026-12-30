"use client";

import { useEffect, useRef, useState } from "react";
import { Crosshair, ExternalLink, Video, X } from "lucide-react";  // Batch 65: Video placeholder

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
 * Batch 42/43: clicking any camera (dashboard tile, /cameras row,
 * or — Batch 64 — any camera point on the map) opens this viewer.
 *
 * Batch 64: redesigned as a distinctive FIXED SIDE dock (OSIRIS-style
 * right-side HUD window with corner-cut panel, CAM id header, live
 * badge, coordinates and a telemetry meta grid) instead of a floating
 * box. Video cameras (HLS stream_url) play real motion video;
 * snapshot cameras re-pull through the API proxy on an interval.
 * Esc / backdrop click closes.
 */
export function CameraViewer({
  camera,
  onClose,
}: {
  camera: (Pick<CameraItem, "id" | "name" | "source_url" | "location_name" | "stream_url" | "latitude" | "longitude" | "content_type" | "provider_camera_id" | "camera_type" | "status" | "country_code"> & { youtube_channel_id?: string | null }) | null;  // Batch 67: TV channels use YouTube live embed
  onClose: () => void;
}) {
  const { t, lang } = useI18n();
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
  const ytChannel = camera.youtube_channel_id || null;  // Batch 67
  const isLive = !!ytChannel || useStream;  // Batch 67
  const coords =
    camera.latitude != null && camera.longitude != null
      ? `${camera.latitude.toFixed(4)}°, ${camera.longitude.toFixed(4)}°`
      : null;
  const camCode = `CAM-${String(camera.id).padStart(4, "0")}`;  // Batch 65: short OSIRIS-style id
  const typeLabel =
    camera.content_type === "LIVE_STREAM"
      ? t("cam_liveStream")
      : camera.content_type === "SNAPSHOT"
        ? t("cam_snapshot")
        : camera.content_type === "METADATA_ONLY"
          ? t("cam_metadataOnly")
          : camera.content_type || "—";
  return (
    <div
      className="fixed inset-0 z-[120] bg-black/45"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label={camera.name}
    >
      <div className="hud-cam-viewer" onClick={(e) => e.stopPropagation()}>
        {/* Header: live badge + title + close */}
        <div className="hud-cam-viewer-head">
          <span
            className={`inline-flex shrink-0 items-center gap-1.5 px-2 py-0.5 font-mono text-[10px] font-bold tracking-[0.18em] text-white ${
              isLive ? "bg-destructive" : "bg-cyan-500/80"
            }`}
            dir="ltr"
          >
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-white" aria-hidden="true" />
            {isLive ? "LIVE" : lang === "ar" ? "بث" : "STREAM"}
          </span>
          <div className="min-w-0 flex-1">
            <div className="truncate text-sm font-black leading-tight" dir="auto">
              {camera.name}
            </div>
            <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-[10px] text-cyan-300/90">
              <span className="font-mono font-bold tracking-[0.14em]" dir="ltr">
                {camCode}
              </span>
              {coords ? (
                <span className="font-mono tabular-nums" dir="ltr">
                  {coords}
                </span>
              ) : null}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="hud-panel-close shrink-0"
            aria-label={lang === "ar" ? "إغلاق" : "Close"}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Live video / stills */}
        {ytChannel ? (
          <div className="aspect-video w-full shrink-0 bg-black">
            <iframe key={ytChannel} className="h-full w-full border-0" src={`https://www.youtube.com/embed/live_stream?channel=${ytChannel}`} title={camera.name} allow="accelerometer; autoplay; encrypted-media; picture-in-picture" allowFullScreen />  {/* Batch 67 */}
          </div>
        ) : useStream ? (
          <div className="aspect-video w-full shrink-0 bg-black">
            <HlsVideo
              key={camera.id}
              src={camera.stream_url as string}
              onFail={() => setVideoFailed(true)}
            />
          </div>
        ) : (
          <div className="relative flex aspect-video w-full shrink-0 items-center justify-center bg-black">
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-1.5 text-cyan-400/60">
              <Video className="h-8 w-8" aria-hidden="true" />
              <span className="text-[11px] font-bold">{lang === "ar" ? "بانتظار صورة الكاميرا..." : "Waiting for camera frame..."}</span>
            </div>
            <AuthedImg
              cameraId={camera.id}
              alt={camera.name}
              refreshMs={camera.stream_url ? 2000 : 5000}
              className="max-h-[70dvh] w-full object-contain"
            />
          </div>
        )}

        {/* Telemetry meta grid */}
        <dl className="hud-cam-viewer-meta">
          <div>
            <dt>{t("cam_cameraType")}</dt>
            <dd dir="auto">{camera.camera_type || camera.location_name || "—"}</dd>
          </div>
          <div>
            <dt>{t("cam_status")}</dt>
            <dd>
              <span dir="ltr">{typeLabel}</span>
              {videoFailed && camera.stream_url ? <span className="text-amber-300"> · {t("cam_autoRefresh")}</span> : null}
            </dd>
          </div>
          <div>
            <dt>{lang === "ar" ? "الموقع" : "Location"}</dt>
            <dd dir="auto">{camera.location_name || camera.country_code || "—"}</dd>
          </div>
          <div>
            <dt>{t("cam_providerId")}</dt>
            <dd dir="ltr">{camera.provider_camera_id || camera.id}</dd>
          </div>
        </dl>

        {/* Footer actions */}
        <div className="mt-auto flex items-center gap-2 px-4 py-3">
          <Crosshair className="h-3.5 w-3.5 shrink-0 text-cyan-400/70" aria-hidden="true" />
          <span className="min-w-0 flex-1 truncate text-[11px] text-muted-foreground">
            {isLive ? t("cam_liveStream") : t("cam_autoRefresh")}
          </span>
          {(camera.stream_url || camera.source_url) && (
            <a
              href={(camera.stream_url || camera.source_url) as string}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex shrink-0 items-center gap-1.5 bg-gradient-to-l from-cyan-400 to-teal-300 px-3 py-1.5 text-[11px] font-black text-slate-950 transition-opacity hover:opacity-85"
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
