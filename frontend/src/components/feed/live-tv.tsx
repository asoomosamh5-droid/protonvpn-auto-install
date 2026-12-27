"use client";

import { useState } from "react";
import { ExternalLink, Play, Tv } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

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
export const LIVE_CHANNELS = [
  { channelId: "UCfiwzLy-8yKzIbsmZTzxDgw", name: "الجزيرة", latinName: "Al Jazeera Arabic", language: "ar" },
  { channelId: "UCNye-wNBqNL5ZzHSJj3l8Bg", name: "Al Jazeera English", latinName: "", language: "en" },
  { channelId: "UCIJXOvggjKtCagMfxvcCzAA", name: "سكاي نيوز عربية", latinName: "Sky News Arabia", language: "ar" },
  { channelId: "UCelk6aHijZq-GJBBB9YpReA", name: "بي بي سي نيوز عربي", latinName: "BBC News Arabic", language: "ar" },
  { channelId: "UC7nv41HpN5wqwjC2EQykymQ", name: "الجزيرة نت", latinName: "Aljazeera Net", language: "ar" },
  { channelId: "UCahpxixMCwoANAftn6IxkTg", name: "العربية", latinName: "Al Arabiya TV", language: "ar" },
  { channelId: "UCknLrEdhRCp1aegoMqRaCZg", name: "DW News", latinName: "Deutsche Welle", language: "en" },
  { channelId: "UCCCPCZNChQdGa9EkATeye4g", name: "France 24", latinName: "", language: "en" },
  { channelId: "UCCv1Pd24oPErw5S7zJWltnQ", name: "الجزيرة مباشر", latinName: "Al Jazeera Mubasher", language: "ar" },
  { channelId: "UCrj5BGAhtWxDfqbza9T9hqA", name: "الحدث", latinName: "Al Hadath", language: "ar" },
  { channelId: "UCRJUVYt9gjg8MnlGacySUdg", name: "الشرق للأخبار", latinName: "Asharq News", language: "ar" },
  { channelId: "UC30ditU5JI16o5NbFsHde_Q", name: "DW عربية", latinName: "DW Arabic", language: "ar" },
  { channelId: "UCMzjDiWXZgo3iwSxEn6by4A", name: "سي إن بي سي عربية", latinName: "CNBC Arabia", language: "ar" },
] as const;

export function LiveTv() {
  const { t, lang } = useI18n();
  const [started, setStarted] = useState<ReadonlySet<string>>(new Set());
  const play = (id: string) =>
    setStarted((prev) => {
      const next = new Set(prev);
      next.add(id);
      return next;
    });

  return (
    <div className="page-shell">
      <PageHeader icon={Tv} title={t("nav_live_tv")} subtitle={t("live_subtitle")} />
      <p className="meta-text max-w-3xl">{t("live_officialNote")}</p>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {LIVE_CHANNELS.map((ch) => (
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

            {started.has(ch.channelId) ? (
              <iframe
                className="aspect-video w-full border-0 bg-black"
                src={`https://www.youtube.com/embed/live_stream?channel_id=${ch.channelId}&autoplay=0`}
                title={ch.name}
                loading="lazy"
                allow="accelerometer; autoplay; encrypted-media; picture-in-picture; web-share"
                allowFullScreen
              />
            ) : (
              <button
                type="button"
                onClick={() => play(ch.channelId)}
                className="scanlines relative flex aspect-video w-full flex-col items-center justify-center gap-2 bg-gradient-to-b from-primary/10 via-black to-black px-3 text-center"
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
        ))}
      </div>
    </div>
  );
}
