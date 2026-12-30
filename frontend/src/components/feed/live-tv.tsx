"use client";

import { useEffect, useRef, useState } from "react";  // Batch 65: HlsPlayer
import { ExternalLink, Play, Tv } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

/**
 * Batch 9: official live-TV channels via YouTube's public live-stream
 * player. Channel ids are the same verified ids used by the keyless
 * youtube_rss seeds (Batch 6).
 *
 * Batch 17: click-to-load posters. Eager embeds for 13 channels meant
 * a wall of "This video is unavailable" whenever a channel was between
 * broadcasts (and wasted bandwidth). Each tile now shows a branded
 * poster with a play affordance; the iframe mounts only on demand,
 * and the direct YouTube live link is always one click away.
 */
export const LIVE_CHANNELS: { channelId: string; name: string; latinName: string; language: string; hlsUrl?: string }[] = [  // Batch 65: hlsUrl = official HLS (Al Jazeera family)
  { channelId: "UCfiwzLy-8yKzIbsmZTzxDgw", name: "الجزيرة", latinName: "Al Jazeera Arabic", language: "ar", hlsUrl: "https://live-hls-apps-aja-fa.getaj.net/AJA/index.m3u8" },  // Batch 65
  { channelId: "UCNye-wNBqNL5ZzHSJj3l8Bg", name: "Al Jazeera English", latinName: "", language: "en", hlsUrl: "https://live-hls-apps-aje-fa.getaj.net/AJE/index.m3u8" },  // Batch 65
  { channelId: "UCIJXOvggjKtCagMfxvcCzAA", name: "سكاي نيوز عربية", latinName: "Sky News Arabia", language: "ar" },
  { channelId: "UCelk6aHijZq-GJBBB9YpReA", name: "بي بي سي نيوز عربي", latinName: "BBC News Arabic", language: "ar" },
  { channelId: "UC7nv41HpN5wqwjC2EQykymQ", name: "الجزيرة نت", latinName: "Aljazeera Net", language: "ar", hlsUrl: "https://live-hls-apps-aja-fa.getaj.net/AJA/index.m3u8" },  // Batch 65
  { channelId: "UCahpxixMCwoANAftn6IxkTg", name: "العربية", latinName: "Al Arabiya TV", language: "ar" },
  { channelId: "UCknLrEdhRCp1aegoMqRaCZg", name: "DW News", latinName: "Deutsche Welle", language: "en" },
  { channelId: "UCCCPCZNChQdGa9EkATeye4g", name: "France 24", latinName: "", language: "en" },
  { channelId: "UCCv1Pd24oPErw5S7zJWltnQ", name: "الجزيرة مباشر", latinName: "Al Jazeera Mubasher", language: "ar", hlsUrl: "https://live-hls-apps-ajm-fa.getaj.net/AJM/index.m3u8" },  // Batch 65
  { channelId: "UCrj5BGAhtWxDfqbza9T9hqA", name: "الحدث", latinName: "Al Hadath", language: "ar" },
  { channelId: "UCRJUVYt9gjg8MnlGacySUdg", name: "الشرق للأخبار", latinName: "Asharq News", language: "ar" },
  { channelId: "UC30ditU5JI16o5NbFsHde_Q", name: "DW عربية", latinName: "DW Arabic", language: "ar" },
  { channelId: "UCMzjDiWXZgo3iwSxEn6by4A", name: "سي إن بي سي عربية", latinName: "CNBC Arabia", language: "ar" },
];

function HlsPlayer({ src, title }: { src: string; title: string }) {  // Batch 65: official HLS channels
  const ref = useRef<HTMLVideoElement | null>(null);
  useEffect(() => {
    const video = ref.current;
    if (!video) return;
    let cancelled = false;
    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = src;
      return;
    }
    let hls: { destroy: () => void } | null = null;
    import("hls.js")
      .then((mod) => {
        if (cancelled || !ref.current) return;
        const Hls = mod.default;
        if (!Hls.isSupported()) return;
        const player = new Hls();
        hls = player;
        player.loadSource(src);
        player.attachMedia(ref.current);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
      hls?.destroy();
    };
  }, [src]);
  return (
    <video ref={ref} className="aspect-video w-full bg-black" controls autoPlay muted playsInline title={title} aria-label={title} />
  );
}

export function LiveTv() {
  const { t, lang } = useI18n();
  // Batch 40: live_stream embeds are dead — resolve the channel's
  // current live videoId via the backend, then embed by id.
  type LiveState = { state: "loading" | "ready" | "offline"; videoId?: string; liveStream?: boolean; hlsUrl?: string };  // Batch 65
  const [status, setStatus] = useState<Record<string, LiveState>>({});
  const play = async (id: string) => {
    const meta = LIVE_CHANNELS.find((c) => c.channelId === id);  // Batch 65
    if (meta?.hlsUrl) {  // official HLS (Al Jazeera family) — plays everywhere, no resolver needed
      setStatus((p) => ({ ...p, [id]: { state: "ready", hlsUrl: meta.hlsUrl } }));
      return;
    }
    setStatus((p) => ({ ...p, [id]: { state: "loading" } }));
    // Batch 64: backend resolver first (exact current videoId). If the
    // server IP is walled by YouTube (Render datacenter), fall back to
    // YouTube's browser-side live_stream embed — the browser resolves
    // the channel's current broadcast itself, so 24/7 news channels
    // play regardless of the backend IP.
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const r = await api.resolveLiveStream(id);
        if (r.video_id) {
          setStatus((p) => ({ ...p, [id]: { state: "ready", videoId: r.video_id as string } }));  // Batch 64
          return;
        }
      } catch { /* retry once, then live_stream fallback */ }
      if (attempt === 0) await new Promise((r) => setTimeout(r, 1500));
    }
    setStatus((p) => ({ ...p, [id]: { state: "ready", liveStream: true } }));
  };

  return (
    <div className="page-shell">
      <PageHeader icon={Tv} title={t("nav_live_tv")} subtitle={t("live_subtitle")} />
      <p className="meta-text max-w-3xl">{t("live_officialNote")}</p>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {LIVE_CHANNELS.map((ch) => { const st = status[ch.channelId]; return (
          <Card key={ch.channelId} className="surface-card mil-panel relative overflow-hidden">
            <div className="flex items-center gap-2 border-b border-primary/15 bg-primary/5 px-3.5 py-2.5">
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-black" dir="auto">{ch.name}</span>
                {ch.latinName && (
                  <span className="block truncate font-mono text-[9px] font-bold uppercase tracking-[0.18em] text-muted-foreground" dir="ltr">{ch.latinName}</span>
                )}
              </span>
              <Badge variant="outline" className="shrink-0 uppercase">{ch.language}</Badge>
              <span className="inline-flex shrink-0 items-center gap-1 bg-destructive/15 px-1.5 py-0.5 font-mono text-[8px] font-bold tracking-[0.25em] text-red-300" dir="ltr">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                LIVE
              </span>
            </div>

            {st?.state === "ready" ? (
              st.hlsUrl ? (
                <HlsPlayer src={st.hlsUrl} title={ch.name} />  // Batch 65
              ) : (
              <iframe
                className="aspect-video w-full border-0 bg-black"
                src={st.liveStream ? `https://www.youtube.com/embed/live_stream?channel=${ch.channelId}` : `https://www.youtube.com/embed/${st.videoId}?autoplay=0`}  // Batch 64
                title={ch.name}
                loading="lazy"
                allow="accelerometer; autoplay; encrypted-media; picture-in-picture; web-share"
                allowFullScreen
              />
              )
            ) : st?.state === "offline" ? (
              <div className="scanlines relative flex aspect-video w-full flex-col items-center justify-center gap-2.5 bg-black px-3 text-center">
                <span className="text-sm font-bold text-muted-foreground">{t("live_offline")}</span>
                <a
                  href={`https://www.youtube.com/channel/${ch.channelId}/live`}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1.5 border border-primary/40 bg-primary/10 px-3 py-1.5 text-xs font-bold text-primary transition-colors hover:bg-primary/25"
                >
                  {t("live_openOnYouTube")}
                  <ExternalLink className="h-3.5 w-3.5" />
                </a>
                <button
                  type="button"
                  onClick={() => void play(ch.channelId)}
                  className="inline-flex items-center gap-1.5 border border-cyan-400/50 bg-cyan-400/10 px-3 py-1.5 text-xs font-bold text-cyan-200 transition-colors hover:bg-cyan-400/25"
                >
                  {lang === "ar" ? "إعادة المحاولة" : "Retry"}
                </button>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => void play(ch.channelId)}
                disabled={st?.state === "loading"}
                className={cn("scanlines relative flex aspect-video w-full flex-col items-center justify-center gap-2 bg-gradient-to-b from-primary/10 via-black to-black px-3 text-center", st?.state === "loading" && "animate-pulse opacity-70")}
                aria-label={ch.name}
              >
                <span className="flex h-12 w-12 items-center justify-center rounded-full border border-primary/50 bg-primary/15 text-primary shadow-[0_0_18px_hsl(var(--primary)/0.35)]">
                  <Play className="h-5 w-5" />
                </span>
                <span className="text-base font-black" dir="auto">{ch.name}</span>
                <span className="font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground">
                  {lang === "ar" ? "اضغط لتشغيل البث المباشر" : "CLICK TO PLAY LIVE"}
                </span>
              </button>
            )}

            <div className="flex items-center justify-between px-3.5 py-2.5">
              <span className="font-mono text-[9px] font-bold tracking-[0.2em] text-muted-foreground" dir="ltr">
                {"// " + (ch.latinName || ch.name).toUpperCase()}
              </span>
              <a
                href={`https://www.youtube.com/channel/${ch.channelId}/live`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1.5 border border-primary/40 bg-primary/10 px-2.5 py-1 text-xs font-bold text-primary transition-colors hover:bg-primary/25"
              >
                {t("live_openOnYouTube")}
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>
          </Card>
        ); })}
      </div>
    </div>
  );
}
