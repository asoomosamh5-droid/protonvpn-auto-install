"use client";

import { useEffect, useState } from "react";  // Batch 60
import Link from "next/link";
import { isShownArabic, scheduleAutoTranslate } from "@/lib/news-ar";  // Batch 60
import { useMutation } from "@tanstack/react-query";
import {
  Bookmark,
  BookmarkCheck,
  BrainCircuit,
  Clock,
  ExternalLink,
  Flag,
  Globe2,
  Layers,
  MapPin,
  Newspaper,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

export function countryName(lang: "ar" | "en", c: NewsArticle["country"]): string | null {
  if (!c) return null;
  if (lang === "ar") return c.name_ar?.trim() ? c.name_ar : c.name_en;
  return c.name_en;
}

const THREAT_CLS: Record<string, string> = {
  CRITICAL: "bg-red-600 text-white border-red-600",
  HIGH: "bg-orange-500 text-white border-orange-500",
  MEDIUM: "bg-amber-500 text-black border-amber-500",
  LOW: "bg-sky-600 text-white border-sky-600",
  INFORMATIONAL: "bg-slate-500 text-white border-slate-500",
};

/* Logical start-edge accent by threat level (red reserved for CRITICAL). */
const THREAT_ACCENT: Record<string, string> = {
  CRITICAL: "border-s-red-500",
  HIGH: "border-s-orange-400",
  MEDIUM: "border-s-amber-400",
  LOW: "border-s-primary/60",
};

const THREAT_KEY: Record<string, DictKey> = {
  CRITICAL: "threat_critical",
  HIGH: "threat_high",
  MEDIUM: "threat_medium",
  LOW: "threat_low",
  INFORMATIONAL: "threat_informational",
};

const VERIF_KEY: Record<string, DictKey> = {
  verified: "verif_verified",
  unverified: "verif_unverified",
  disputed: "verif_disputed",
};

const REGION_KEY: Record<string, DictKey> = {
  yemen: "region_yemen",
  arabian_peninsula: "region_arabian_peninsula",
  middle_east: "region_middle_east",
  arab_world: "region_arab_world",
  regional: "region_regional",
  international: "region_international",
};

function formatDelay(seconds: number, lang: "ar" | "en"): string {
  const n = (v: number) => formatNumber(v, lang);
  if (seconds < 60) return lang === "ar" ? `${n(seconds)} ث` : `${seconds}s`;
  if (seconds < 3600) return lang === "ar" ? `${n(Math.floor(seconds / 60))} د` : `${Math.floor(seconds / 60)}m`;
  if (seconds < 86400) return lang === "ar" ? `${n(Math.floor(seconds / 3600))} س` : `${Math.floor(seconds / 3600)}h`;
  return lang === "ar" ? `${n(Math.floor(seconds / 86400))} يوم` : `${Math.floor(seconds / 86400)}d`;
}

export type NewsCardLayout = "list" | "grid";

export function NewsCard({ article, layout = "list" }: { article: NewsArticle; layout?: NewsCardLayout }) {
  const { t, lang, categoryLabel } = useI18n();
  const country = countryName(lang, article.country);
  const [saved, setSaved] = useState(article.bookmarked);
  const grid = layout === "grid";

  const bookmarkMut = useMutation({
    mutationFn: () => (saved ? api.removeBookmark(article.id) : api.bookmarkArticle(article.id)),
    onSuccess: (res) => setSaved(res.bookmarked),
    onError: () => setSaved(article.bookmarked),
  });

  const verifKey = VERIF_KEY[article.verification_status];
  const threatKey = article.threat_level ? THREAT_KEY[article.threat_level.toUpperCase()] : undefined;
  const hasGeo = article.location && article.location.latitude !== null && article.location.longitude !== null;
  const place = article.location?.place_name?.trim() || article.location?.city?.trim() || null;
  const fetchedIso = article.fetched_at || article.first_seen_at;
  // Batch 5: prefer the Arabic machine translation in Arabic mode.
  const displayTitle = lang === "ar" && article.title_ar ? article.title_ar : article.title;
  const displaySummary = lang === "ar" && article.summary_ar ? article.summary_ar : article.summary;
  const usingArTranslation = displayTitle !== article.title;

  // Batch 17: many publisher thumbnails are logos/hotlink-protected —
  // a failed load collapses to the tidy placeholder instead of a broken box.
  const [imgOk, setImgOk] = useState(true);
  // Batch 60: Arabic UI hides untranslated articles; request translation once.
  useEffect(() => {
    if (lang === "ar") scheduleAutoTranslate([article], 1);
  }, [article, lang]);
  const thumb = article.thumbnail_url && imgOk ? (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={article.thumbnail_url}
      alt=""
      onError={() => setImgOk(false)}
      className={grid ? "h-44 w-full object-cover" : "h-24 w-32 sm:h-32 sm:w-48 shrink-0 rounded-xl object-cover ring-1 ring-border/60"}
      loading="lazy"
    />
  ) : (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-1 bg-muted text-muted-foreground",
        grid ? "h-44 w-full" : "h-24 w-32 sm:h-32 sm:w-48 shrink-0 rounded-xl ring-1 ring-border/60",
      )}
      aria-hidden="true"
    >
      <Newspaper className="h-6 w-6" />
      {article.source && <span className="px-1 text-[10px] truncate max-w-full">{article.source.name}</span>}
    </div>
  );

  const actions = (
    <div className="flex items-center gap-1">
      <Button
        size="sm"
        variant="ghost"
        className="h-7 px-2"
        onClick={() => bookmarkMut.mutate()}
        disabled={bookmarkMut.isPending}
        title={saved ? t("removeBookmark") : t("bookmark")}
        aria-label={saved ? t("removeBookmark") : t("bookmark")}
      >
        {saved ? <BookmarkCheck className="h-4 w-4 text-primary" /> : <Bookmark className="h-4 w-4" />}
      </Button>
      {hasGeo && (
        <Link
          href={`/map?article=${article.id}`}
          title={t("nav_map")}
          aria-label={t("nav_map")}
          className="inline-flex items-center justify-center h-7 w-7 rounded-md hover:bg-accent"
        >
          <MapPin className="h-4 w-4 text-emerald-400" />
        </Link>
      )}
      <Link
        href={`/ai?article=${article.id}`}
        title={t("nav_ai")}
        aria-label={t("nav_ai")}
        className="inline-flex items-center justify-center h-7 w-7 rounded-md hover:bg-accent"
      >
        <BrainCircuit className="h-4 w-4 text-primary" />
      </Link>
      <a
        href={article.url}
        target="_blank"
        rel="noopener noreferrer"
        title={t("originalLink")}
        aria-label={t("originalLink")}
        className="inline-flex items-center justify-center h-7 w-7 rounded-md hover:bg-accent"
      >
        <ExternalLink className="h-4 w-4" />
      </a>
    </div>
  );

  const badges = (
    <div className="flex flex-wrap items-center gap-1.5 text-xs">
      {article.is_breaking && (
        <Badge variant="destructive" className="animate-pulse">{t("breaking")}</Badge>
      )}
      {threatKey && article.threat_level && (
        <Badge className={THREAT_CLS[article.threat_level.toUpperCase()] ?? undefined}>
          {t("threat_score")}: {t(threatKey)}
          {article.threat_score !== null && ` · ${formatNumber(article.threat_score, lang)}`}
        </Badge>
      )}
      {article.threat_manual && (
        <Badge variant="outline" className="border-amber-500 text-amber-400">{t("threat_manual")}</Badge>
      )}
      {verifKey && (
        <Badge
          variant="outline"
          className={cn(
            article.verification_status === "verified" && "border-emerald-500 text-emerald-400",
            article.verification_status === "disputed" && "border-destructive text-destructive",
          )}
        >
          {t(verifKey)}
        </Badge>
      )}
      {article.region_class && REGION_KEY[article.region_class] && (
        <Badge variant="secondary" className="gap-1">
          {article.region_class === "yemen" ? <Flag className="h-3 w-3" /> : <Globe2 className="h-3 w-3" />}
          {t(REGION_KEY[article.region_class])}
        </Badge>
      )}
      {article.category && (
        <Badge variant="outline" style={article.category.color ? { borderColor: article.category.color } : undefined}>
          {categoryLabel(article.category.slug, article.category.name)}
        </Badge>
      )}
      {article.source && <Badge variant="secondary">{article.source.name}</Badge>}
      {article.dedup_count > 1 && (
        <Badge variant="outline" className="gap-1" title={t("coverageSources")}>
          <Layers className="h-3 w-3" />
          {formatNumber(article.dedup_count, lang)}
        </Badge>
      )}
      {article.language && <Badge variant="outline">{article.language.toUpperCase()}</Badge>}
      {article.importance_score !== null && (
        <span className="text-muted-foreground" title={t("sortImportance")}>
          ★ {formatNumber(article.importance_score, lang)}
        </span>
      )}
    </div>
  );

  const body = (
    <>
      <Link href={`/news/${article.id}`} className="block">
        <h3 className="text-base font-extrabold leading-snug tracking-tight group-hover:text-primary line-clamp-2" dir="auto">
          {displayTitle}
        </h3>
        {usingArTranslation && (
          <p className="text-[11px] text-muted-foreground line-clamp-1" dir="auto" title={article.title}>
            <span className="hud-label text-primary/70">{t("tr_translated")} · </span>{article.title}
          </p>
        )}
      </Link>
      {displaySummary && (
        <p className="text-sm text-muted-foreground line-clamp-2" dir="auto">
          {displaySummary}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 pt-1 font-mono text-[11px] text-muted-foreground">
        {article.published_at ? (
          <span title={t("publishedAt")}>
            {formatDate(article.published_at, lang)} · {timeAgo(article.published_at, lang)}
          </span>
        ) : (
          <span className="italic" title={t("publishedAt")}>{t("noSourceDate")}</span>
        )}
        {fetchedIso && (
          <span className="inline-flex items-center gap-1" title={`${t("fetchedAt")}: ${formatDate(fetchedIso, lang)}`}>
            <Clock className="h-3 w-3" />
            {t("fetchedAt")} {timeAgo(fetchedIso, lang)}
          </span>
        )}
        {article.collection_delay_seconds !== null && (
          <span title={t("collectionDelay")}>
            {t("collectionDelay")} {formatDelay(article.collection_delay_seconds, lang)}
          </span>
        )}
        {(place || country) && (
          <span className="inline-flex items-center gap-1" title={hasGeo ? t("map_verifiedCity") : undefined}>
            <MapPin className={cn("h-3 w-3", hasGeo ? "text-emerald-400" : undefined)} />
            {place ? (country ? `${place}، ${country}` : place) : country}
          </span>
        )}
      </div>
    </>
  );

  const threatAccent = article.threat_level ? THREAT_ACCENT[article.threat_level.toUpperCase()] : undefined;
  const cardCls = cn("group surface-card transition-colors duration-150 hover:border-primary/60 border-s-4", article.is_breaking && "border-t-2 border-t-red-500/80", !threatAccent && "border-s-transparent", threatAccent);

  if (lang === "ar" && !isShownArabic(article)) return null;  // Batch 60: no untranslated news in Arabic UI

  if (grid) {
    return (
      <Card className={cn(cardCls, "flex h-full flex-col overflow-hidden")}>
        {thumb}
        <div className="flex min-w-0 flex-1 flex-col gap-1.5 p-4">
          {badges}
          {body}
          <div className="mt-auto flex justify-end pt-2">{actions}</div>
        </div>
      </Card>
    );
  }

  return (
    <Card className={cn(cardCls, "p-3 sm:p-4 hover:shadow-xl hover:shadow-primary/5")}>
      <div className="flex items-start gap-3 sm:gap-4">
        {thumb}
        <div className="min-w-0 flex-1 space-y-1.5">
          {badges}
          {body}
          <div className="flex justify-end pt-1">{actions}</div>
        </div>
      </div>
    </Card>
  );
}
