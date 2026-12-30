"use client";

// Batch 62: camera thumbnail with HLS first-frame fallback.
// Many imported cameras (ARGUS) have no still snapshot — the snapshot
// proxy fails and the old AuthedImg left an empty black box. When the
// snapshot fails and the camera has an HLS stream, lazily attach hls.js
// once the tile nears the viewport and pause on the first frame as a
// live poster. The wrapper always fills its (positioned) parent.

import { useEffect, useRef, useState } from "react";
import { Video } from "lucide-react";

import { api } from "@/lib/api";

export function CamThumb({
  cameraId,
  streamUrl,
  alt = "",
  className = "",
}: {
  cameraId: number;
  streamUrl?: string | null;
  alt?: string;
  className?: string;
}) {
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [imgUrl, setImgUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);
  const [near, setNear] = useState(false);

  useEffect(() => {
    let alive = true;
    let url: string | null = null;
    api
      .getCameraSnapshot(cameraId)
      .then((blob) => {
        if (!alive) return;
        url = URL.createObjectURL(blob);
        setImgUrl(url);
      })
      .catch(() => {
        if (alive) setFailed(true);
      });
    return () => {
      alive = false;
      if (url) URL.revokeObjectURL(url);
    };
  }, [cameraId]);

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const io = new IntersectionObserver(
      (es) => {
        if (es[0]?.isIntersecting) setNear(true);
      },
      { rootMargin: "240px" },
    );
    io.observe(el);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    const video = videoRef.current;
    if (!video || !failed || !streamUrl || !near || imgUrl) return;
    let cancelled = false;
    const onData = () => {
      try {
        video.currentTime = 0.1;
      } catch {
        /* not seekable yet — first frame still paints */
      }
    };
    video.addEventListener("loadeddata", onData);
    let hls: { destroy: () => void } | null = null;
    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = streamUrl;
    } else {
      import("hls.js")
        .then((mod) => {
          if (cancelled || !videoRef.current) return;
          const Hls = mod.default;
          if (!Hls.isSupported()) return;
          const player = new Hls();
          hls = player;
          player.loadSource(streamUrl);
          player.attachMedia(videoRef.current);
        })
        .catch(() => undefined);
    }
    return () => {
      cancelled = true;
      video.removeEventListener("loadeddata", onData);
      hls?.destroy();
    };
  }, [failed, streamUrl, near, imgUrl]);

  return (
    <div ref={wrapRef} className={`relative h-full w-full overflow-hidden bg-[#0a1622] ${className}`}>
      {imgUrl ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={imgUrl} alt={alt} className="absolute inset-0 h-full w-full object-cover" />
      ) : failed && streamUrl ? (
        <video ref={videoRef} className="absolute inset-0 h-full w-full object-cover" muted playsInline preload="metadata" aria-label={alt} />
      ) : (
        <div className="absolute inset-0 flex items-center justify-center text-cyan-400/40">
          <Video className="h-6 w-6" />
        </div>
      )}
    </div>
  );
}
