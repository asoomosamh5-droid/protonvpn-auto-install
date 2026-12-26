"use client";

import { ExternalLink, Tv } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

/**
 * Batch 9: official live-TV embeds via YouTube's public live-stream
 * player. Channel ids below are the same verified ids used by the
 * keyless youtube_rss seeds (Batch 6) — the player shows the channel
 * whenever it is actually broadcasting and an offline slate otherwise.
 * Streams load straight from YouTube to the browser: zero cost on the
 * free-tier frontend/backend.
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
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Tv} title={t("nav_live_tv")} subtitle={t("live_subtitle")} />
      <p className="meta-text max-w-3xl">{t("live_officialNote")}</p>
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {LIVE_CHANNELS.map((ch) => (
          <Card key={ch.channelId} className="surface-card overflow-hidden">
            <div className="flex items-center gap-2 px-4 pt-3 pb-2">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-destructive/10 text-destructive">
                <Tv className="h-4 w-4" />
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-bold" dir="auto">{ch.name}</span>
                {ch.latinName && (
                  <span className="block truncate text-[10px] text-muted-foreground" dir="ltr">{ch.latinName}</span>
                )}
              </span>
              <Badge variant="outline" className="shrink-0 uppercase">{ch.language}</Badge>
            </div>
            <iframe
              className="aspect-video w-full border-0 bg-black"
              src={`https://www.youtube-nocookie.com/embed/live_stream?channel_id=${ch.channelId}&autoplay=0`}
              title={ch.name}
              loading="lazy"
              allow="accelerometer; autoplay; encrypted-media; picture-in-picture; web-share"
              allowFullScreen
            />
            <div className="px-4 py-2.5 text-end">
              <a
                href={`https://www.youtube.com/channel/${ch.channelId}`}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 text-xs text-muted-foreground transition-colors hover:text-primary"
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
