"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  ArrowLeft,
  Clock3,
  MapPin,
  Newspaper,
  Play,
  Tv,
  Users,
  Video,
  Zap,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { IntelMap } from "@/components/feed/intel-map";
import { LIVE_CHANNELS } from "@/components/feed/live-tv";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { api, ApiError, type CameraItem, type DashboardStats, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo, type UiLang } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Batch 15 — OPS WALL (inspired by Palantir Gotham / World Monitor
 * command displays): Yemen theater bar, then a mosaic grid — intel
 * feed rail, a BIG central tactical map, flash traffic + system
 * status — and a bottom strip with live broadcast, real surveillance
 * snapshots and indicator charts. HUD panels with corner brackets.
 */

type FilterKey = "all" | "yemen" | "breaking" | "mideast" | "world" | "bookmarks";

const FILTERS: { key: FilterKey; label: DictKey }[] = [
  { key: "all", label: "nav_news" },
  { key: "yemen", label: "nav_yemen" },
  { key: "breaking", label: "nav_breaking" },
  { key: "mideast", label: "nav_middleEast" },
  { key: "world", label: "nav_world" },
  { key: "bookmarks", label: "nav_bookmarks" },
];

/**
 * Batch 18 — Yemen purity v2. The backend matcher fix stops NEW
 * miscategorisation, but rows ingested under the old substring bug
 * carry a bare 2-letter code as geo_matched_country ("YE" matched
 * inside "yesterday") — that fingerprint is dropped here, along with
 * region/location country disagreements.
 */
function yemenClean(a: NewsArticle): boolean {
  if (a.country && a.country.code?.toUpperCase() !== "YE") return false;
  const m = (a.geo_matched_country ?? "").trim();
  if (m.length === 1 || m.length === 2) return false;
  if (a.region_class && a.region_class !== "yemen") return false;
  if (a.location && a.country && a.location.country_id != null && a.location.country_id !== a.country.id) return false;
  return true;
}

async function fetchFilter(f: FilterKey): Promise<NewsArticle[]> {
  switch (f) {
    case "yemen":
      const items = (await api.getNews({ country_code: "YE", sort: "date_desc", size: 40 })).items ?? [];
      // Client guard: the Yemen rail must never surface a non-Yemen item,
      // even when a source was miscategorised at ingest time.
      return items.filter(yemenClean).slice(0, 14); // Batch 19: over-fetch, guard, slice
    case "breaking":
      return (await api.getNews({ is_breaking: true, sort: "date_desc", size: 14 })).items ?? [];
    case "mideast":
      return (await api.getNews({ region_class: "middle_east", sort: "date_desc", size: 14 })).items ?? [];
    case "world":
      return (await api.getNews({ region_class: "international", sort: "date_desc", size: 14 })).items ?? [];
    case "bookmarks":
      return (await api.listBookmarks(1, 14)).items ?? [];
    default:
      return (await api.getNews({ sort: "date_desc", size: 14 })).items ?? [];
  }
}

function articleTitle(a: NewsArticle, lang: UiLang): string {
  return (lang === "ar" && a.title_ar) || a.title;
}

function countryLabel(a: NewsArticle, lang: UiLang): string | null {
  if (!a.country) return null;
  return lang === "ar" ? a.country.name_ar || a.country.name_en : a.country.name_en;
}

function HudPanel({
  title,
  kicker,
  icon: Icon,
  href,
  className,
  children,
}: {
  title: string;
  kicker?: string;
  icon: typeof Zap;
  href?: string;
  className?: string;
  children: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <section className={cn("surface-card mil-panel relative flex h-full flex-col", className)}>
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-primary/15 bg-primary/5 px-3 py-2">
        <h2 className="flex min-w-0 items-center gap-2 text-[13px] font-black tracking-tight">
          <Icon className="h-4 w-4 shrink-0 text-primary" />
          <span className="truncate">{title}</span>
          {kicker && (
            <span className="hidden shrink-0 font-mono text-[8px] font-bold tracking-[0.3em] text-muted-foreground sm:inline" dir="ltr">
              {kicker}
            </span>
          )}
        </h2>
        {href && (
          <Link href={href} className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
            {t("all")}
            <ArrowLeft className="h-3 w-3" />
          </Link>
        )}
      </header>
      {children}
    </section>
  );
}

function NewsRow({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threat = article.threat_level;
  const country = countryLabel(article, lang);
  return (
    <Link
      href={`/news/${article.id}`}
      className={cn(
        "group -mx-1 flex items-start gap-2.5 rounded-[3px] border-s-2 border-transparent px-2 py-2.5 transition-colors hover:bg-primary/5",
        threat === "CRITICAL" && "border-s-red-500",
        threat === "HIGH" && "border-s-orange-400",
        threat === "MEDIUM" && "border-s-amber-400",
        threat === "LOW" && "border-s-primary/60",
      )}
      aria-label={articleTitle(article, lang)}
    >
      {article.thumbnail_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={article.thumbnail_url} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.display = "none"; }} className="h-14 w-20 shrink-0 rounded-[3px] object-cover ring-1 ring-border/60" />
      ) : null}
      <div className="min-w-0 flex-1">
        <h3 className="line-clamp-2 text-[13px] font-bold leading-snug group-hover:text-primary" dir="auto">
          {articleTitle(article, lang)}
        </h3>
        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[10px] text-muted-foreground">
          {article.source && <span dir="auto">{article.source.name}</span>}
          {article.published_at && (
            <span className="inline-flex items-center gap-1">
              <Clock3 className="h-3 w-3" />
              <time>{timeAgo(article.published_at, lang)}</time>
            </span>
          )}
          {country && <span dir="auto">{country}</span>}
          {article.is_breaking && (
            <span className="inline-flex items-center gap-1 font-bold text-destructive">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-destructive" aria-hidden="true" />
              {lang === "ar" ? "عاجل" : "FLASH"}
            </span>
          )}
        </p>
      </div>
    </Link>
  );
}

function StatusRow({ healthy, label }: { healthy: boolean | null; label: string }) {
  const { t } = useI18n();
  const color = healthy === null ? "bg-muted-foreground/50" : healthy ? "bg-success" : "bg-destructive";
  const text = healthy === null ? "—" : healthy ? t("health_healthy") : t("health_unhealthy");
  const txtColor = healthy === null ? "text-muted-foreground" : healthy ? "text-success" : "text-destructive";
  return (
    <div className="flex items-center gap-1.5 text-[11px]" title={label}>
      <span className={cn("h-2 w-2 shrink-0 rounded-[1px]", color)} />
      <span className={cn("font-mono tabular-nums", txtColor)}>{text}</span>
      <span className="truncate text-muted-foreground">{label}</span>
    </div>
  );
}

function OperationalStatus({
  stats,
  health,
  ready,
  lang,
  t,
}: {
  stats: DashboardStats;
  health: { status: string; environment: string } | null;
  ready: { status: string; checks: { name: string; healthy: boolean; detail: string }[] } | null;
  lang: UiLang;
  t: (key: DictKey) => string;
}) {
  const activeSources = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;
  const dbHealthy = ready?.checks.find((c) => c.name === "database")?.healthy ?? null;
  const redisHealthy = ready?.checks.find((c) => c.name === "redis")?.healthy ?? null;
  const backendOk = health?.status === "ok";
  const pct = stats.total_sources ? Math.min(100, Math.round((activeSources / stats.total_sources) * 100)) : 0;

  return (
    <section className="surface-card mil-panel relative p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-sm font-black">
          <Activity className="h-4 w-4 text-primary" />
          {t("health_title")}
        </h2>
        <Link href="/system-health" className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
          {t("js_details")}
          <ArrowLeft className="h-3 w-3" />
        </Link>
      </div>
      <div className="space-y-1">
        <StatusRow healthy={backendOk} label={t("health_title")} />
        <StatusRow healthy={dbHealthy} label={t("health_db")} />
        <StatusRow healthy={redisHealthy} label={t("health_redis")} />
      </div>
      <div className="mt-3 border-t border-border/50 pt-3">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_activeSources")}</span>
          <Badge variant="secondary">{activeSources} / {stats.total_sources}</Badge>
        </div>
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-[2px] bg-accent/60" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full rounded-[2px] bg-gradient-to-r from-primary to-success transition-all duration-700" style={{ width: `${pct}%` }} />
        </div>
        <div className="mt-2.5 flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_lastSuccess")}</span>
          <span className="num font-mono text-primary">
            {stats.last_successful_collection
              ? `${formatDate(stats.last_successful_collection, lang)} (${timeAgo(stats.last_successful_collection, lang)})`
              : t("never")}
          </span>
        </div>
        <div className="mt-1.5 flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_recentFailed")}</span>
          <Badge variant={stats.failed_jobs_24h > 20 ? "destructive" : "secondary"}>
            {formatNumber(stats.failed_jobs_24h, lang)}
          </Badge>
        </div>
      </div>
    </section>
  );
}

export default function DashboardPage() {
  const { t, lang } = useI18n();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [yemenHero, setYemenHero] = useState<NewsArticle[]>([]);
  const [health, setHealth] = useState<{ status: string; environment: string } | null>(null);
  const [ready, setReady] = useState<{ status: string; checks: { name: string; healthy: boolean; detail: string }[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>("yemen");
  const [news, setNews] = useState<NewsArticle[]>([]);
  const [newsLoading, setNewsLoading] = useState(true);
  const [newsError, setNewsError] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);
  const [flashNews, setFlashNews] = useState<NewsArticle[]>([]);
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [camLoading, setCamLoading] = useState(true);
  const [camTick, setCamTick] = useState(() => Date.now());
  const [liveIdx, setLiveIdx] = useState(0);
  const [liveStarted, setLiveStarted] = useState(false);
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [s, y] = await Promise.all([
          api.getStats(),
          api.getNews({ country_code: "YE", sort: "date_desc", size: 5 }).catch(() => null),
        ]);
        if (!cancelled) {
          setStats(s);
          setYemenHero((y?.items ?? []).filter(yemenClean));
        }
      } catch (e) {
        if (!cancelled) {
          const status = e instanceof ApiError ? e.status : 0;
          if (status === 401 || status === 403) {
            setError("auth-required");
          } else {
            setError("فشل تحميل بيانات لوحة التحكم");
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [h, r] = await Promise.all([api.getHealth(), api.getHealthReady()]);
        if (!cancelled) {
          setHealth(h);
          setReady(r);
        }
      } catch { /* keep existing */ }
    })();
    return () => { cancelled = true; };
  }, []);

  // On-demand intel: refetch whenever the segmented filter changes.
  useEffect(() => {
    let cancelled = false;
    setNewsLoading(true);
    setNewsError(false);
    fetchFilter(filter)
      .then((items) => { if (!cancelled) setNews(items); })
      .catch(() => {
        if (!cancelled) {
          setNews([]);
          setNewsError(true);
        }
      })
      .finally(() => { if (!cancelled) setNewsLoading(false); });
    return () => { cancelled = true; };
  }, [filter, reloadTick]);

  // Flash traffic rail (latest breaking).
  useEffect(() => {
    let cancelled = false;
    fetchFilter("breaking")
      .then((items) => { if (!cancelled) setFlashNews(items.slice(0, 6)); })
      .catch(() => { /* rail stays empty silently */ });
    return () => { cancelled = true; };
  }, []);

  // Surveillance snapshots (HK TD refreshes every ~2 min; bust the
  // cache each minute so the mosaic visibly stays live).
  useEffect(() => {
    let cancelled = false;
    api.getCameras({ enabled_only: true })
      .then((r) => { if (!cancelled) setCameras((r.items ?? []).slice(0, 4)); })
      .catch(() => { /* panel shows empty state */ })
      .finally(() => { if (!cancelled) setCamLoading(false); });
    const id = window.setInterval(() => setCamTick(Date.now()), 60000);
    return () => { cancelled = true; window.clearInterval(id); };
  }, []);

  useEffect(() => {
    if (error === "auth-required") router.replace("/login");
  }, [error, router]);

  if (loading) return (
    <div className="mx-auto max-w-6xl py-12">
      <LoadingState rows={6} />
    </div>
  );
  if (error === "auth-required") return null;
  if (error) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;
  if (!stats) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;

  const activeCount = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;
  const heroTop = yemenHero[0];
  const liveCh = LIVE_CHANNELS[liveIdx] ?? LIVE_CHANNELS[0];
  const countryMax = Math.max(1, ...stats.by_country.slice(0, 5).map((c) => c.count));
  const bust = (u: string) => u + (u.includes("?") ? "&" : "?") + "v=" + camTick;
  const kpiRows = [
    { icon: Zap, label: t("dash_total"), value: formatNumber(stats.total_articles, lang) },
    { icon: Play, label: t("dash_breaking"), value: formatNumber(stats.breaking_articles, lang) },
    { icon: Users, label: t("dash_activeSources"), value: `${activeCount}/${stats.total_sources}` },
    { icon: Activity, label: t("dash_lastSuccess"), value: stats.last_successful_collection ? timeAgo(stats.last_successful_collection, lang) : t("never") },
  ];

  return (
    <div className="flex w-full flex-col gap-3 p-2.5 lg:p-3 xl:h-[calc(100dvh-124px)] xl:min-h-[620px]">
      {/* THEATER 01 — Yemen situation bar (first, always) */}
      <section
        className="hero-yemen surface-card relative shrink-0 overflow-hidden px-4 py-2.5 text-black sm:px-5"
        style={{ background: "linear-gradient(100deg, #f59e0b, #fbbf24 55%, #f59e0b)" }}
      >
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <div className="flex items-baseline gap-2.5">
            <span className="text-3xl font-black tracking-tight text-black">{t("nav_yemen")}</span>
            <span className="font-mono text-[9px] font-bold tracking-[0.35em] text-black/60" dir="ltr">YEMEN OPS</span>
          </div>
          {heroTop ? (
            <Link href={`/news/${heroTop.id}`} className="group min-w-0 flex-1 basis-72">
              <p className="line-clamp-2 text-[15px] font-bold leading-snug group-hover:text-amber-900" dir="auto">
                {articleTitle(heroTop, lang)}
              </p>
              <p className="mt-0.5 flex flex-wrap items-center gap-x-2 font-mono text-[10px] text-black/60">
                {heroTop.source && <span dir="auto">{heroTop.source.name}</span>}
                {heroTop.published_at && <span>{timeAgo(heroTop.published_at, lang)}</span>}
                {heroTop.is_breaking && <span className="font-bold text-red-800">FLASH</span>}
              </p>
            </Link>
          ) : (
            <p className="min-w-0 flex-1 text-sm text-black/70">{t("dash_yemen_sub")}</p>
          )}
          <Link
            href="/yemen"
            className="chamfer inline-flex items-center gap-1.5 bg-black px-4 py-2 text-sm font-black text-amber-300 transition-colors hover:bg-neutral-900"
          >
            {t("dash_all_yemen")}
            <ArrowLeft className="h-4 w-4" />
          </Link>
        </div>
        {yemenHero.length > 1 && (
          <div className="mt-3 hidden gap-2 border-t border-black/20 pt-2.5 md:grid md:grid-cols-3">
            {yemenHero.slice(1, 4).map((a) => (
              <Link key={a.id} href={`/news/${a.id}`} className="group min-w-0">
                <p className="line-clamp-1 text-xs font-semibold group-hover:text-amber-900" dir="auto">{articleTitle(a, lang)}</p>
                <p className="num mt-0.5 font-mono text-[10px] text-black/60">
                  {a.source?.name ? <span dir="auto">{a.source.name} · </span> : null}
                  {a.published_at ? timeAgo(a.published_at, lang) : ""}
                </p>
              </Link>
            ))}
          </div>
        )}
      </section>

      {/* OPS WALL GRID: intel rail | BIG tactical map | flash + status */}
      <div className="relative flex min-h-0 flex-col xl:block xl:flex-1">
        {/* START rail: on-demand intel feed */}
        <HudPanel title={t("dash_on_demand")} kicker="INTEL FEED" icon={Newspaper} href="/news" className="order-2 z-20 mt-3 min-h-0 bg-card/85 backdrop-blur-md xl:absolute xl:bottom-3 xl:start-3 xl:top-3 xl:mt-0 xl:h-auto xl:w-[320px]">
          <div className="grid grid-cols-3 gap-px border-b border-border/70 bg-border/70" role="tablist" aria-label={t("dash_on_demand")}>
            {FILTERS.map((f) => {
              const active = filter === f.key;
              const yemenChip = f.key === "yemen";
              return (
                <button
                  key={f.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setFilter(f.key)}
                  className={cn(
                    "px-2 py-2 text-[11px] font-bold transition-colors",
                    active
                      ? yemenChip
                        ? "bg-amber-500 text-black"
                        : "bg-primary text-primary-foreground"
                      : "bg-card text-muted-foreground hover:bg-accent hover:text-foreground",
                  )}
                >
                  {t(f.label)}
                </button>
              );
            })}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-2.5 py-1">
            {newsLoading ? (
              <LoadingState rows={5} />
            ) : newsError ? (
              <ErrorState onRetry={() => setReloadTick((n) => n + 1)} />
            ) : news.length === 0 ? (
              <EmptyState message={t("noResults")} />
            ) : (
              <div className="divide-y divide-border/50">
                {news.map((a) => (
                  <NewsRow key={a.id} article={a} lang={lang} />
                ))}
              </div>
            )}
          </div>
        </HudPanel>

        {/* CENTER: big tactical map */}
        <section className="order-1 surface-card mil-panel flex h-[440px] min-h-0 min-w-0 flex-col overflow-hidden xl:h-full" aria-label={t("nav_map")}>
          <div className="flex items-center justify-between gap-2 border-b border-primary/15 bg-primary/5 px-3 py-2">
            <h2 className="flex min-w-0 items-center gap-2 text-sm font-black">
              <MapPin className="h-4 w-4 shrink-0 text-primary" />
              <span className="truncate">{t("nav_map")}</span>
              <span className="hidden shrink-0 font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground sm:inline" dir="ltr">TAC MAP // LIVE</span>
              <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-red-500 shadow-[0_0_8px_hsl(358,78%,56%/0.9)]" aria-hidden="true" />
            </h2>
            <Link href="/map" className="chamfer inline-flex shrink-0 items-center gap-1 bg-primary px-2.5 py-1 font-mono text-[10px] font-bold tracking-wider text-primary-foreground transition-colors hover:bg-primary/85">
              {t("dash_open_tacmap")}
              <ArrowLeft className="h-3 w-3" />
            </Link>
          </div>
          <div className="min-h-0 flex-1">
            <IntelMap compact />
          </div>
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-primary/15 bg-primary/5 px-3 py-1.5 font-mono text-[9px] font-bold tracking-[0.18em] text-muted-foreground">
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#2dd4bf" }} />{t("nav_news")}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#f59e0b" }} />{t("ai_events")}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#a78bfa" }} />{t("nav_social")}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#10b981" }} />{t("cam_cameras")}</span>
            <span className="ms-auto hidden font-mono text-[9px] tracking-[0.2em] sm:inline" dir="ltr">CARTO DARK BASE // AUTO-REFRESH</span>
          </div>
        </section>

        {/* END rail: flash traffic + system status */}
        <div className="order-3 z-20 mt-3 flex flex-col gap-3 xl:absolute xl:bottom-3 xl:end-3 xl:top-3 xl:mt-0 xl:w-[300px]">
          <HudPanel title={t("dash_flash")} kicker="FLASH TRAFFIC" icon={Zap} href="/breaking" className="min-h-0 flex-1">
            <div className="min-h-0 flex-1 overflow-y-auto px-2.5 py-1">
              {flashNews.length === 0 ? (
                <EmptyState message={t("noResults")} />
              ) : (
                <div className="divide-y divide-border/50">
                  {flashNews.map((a) => (
                    <NewsRow key={a.id} article={a} lang={lang} />
                  ))}
                </div>
              )}
            </div>
          </HudPanel>
          <div>
            <OperationalStatus stats={stats} health={health} ready={ready} lang={lang} t={t} />
          </div>
        </div>
      </div>

      {/* BOTTOM MOSAIC: live broadcast | surveillance | indicators */}
      <div className="grid shrink-0 grid-cols-1 items-stretch gap-3 lg:grid-cols-3">
        <HudPanel title={t("nav_live_tv")} kicker="LIVE FEED" icon={Tv} href="/live">
          <div className="p-3">
            <div className="scanlines relative h-[124px] w-full overflow-hidden rounded-[3px] border border-primary/20 bg-black">
              {liveStarted ? (
                <iframe
                  key={liveCh.channelId}
                  src={`https://www.youtube-nocookie.com/embed/live_stream?channel_id=${liveCh.channelId}&autoplay=0`}
                  title={liveCh.name}
                  loading="lazy"
                  allow="autoplay; encrypted-media; picture-in-picture"
                  allowFullScreen
                  className="absolute inset-0 h-full w-full"
                  referrerPolicy="strict-origin-when-cross-origin"
                />
              ) : (
                <button
                  type="button"
                  onClick={() => setLiveStarted(true)}
                  className="flex h-full w-full flex-col items-center justify-center gap-1.5 bg-gradient-to-b from-primary/10 via-black to-black px-3 text-center"
                  aria-label={liveCh.name}
                >
                  <span className="flex h-11 w-11 items-center justify-center rounded-full border border-primary/50 bg-primary/15 text-primary shadow-[0_0_18px_hsl(var(--primary)/0.35)]">
                    <Play className="h-5 w-5" />
                  </span>
                  <span className="text-sm font-black" dir="auto">{liveCh.name}</span>
                  <span className="font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground">
                    {lang === "ar" ? "اضغط لتشغيل البث المباشر" : "CLICK TO PLAY LIVE"}
                  </span>
                </button>
              )}
              <span className="pointer-events-none absolute end-2 top-2 inline-flex items-center gap-1 bg-black/70 px-1.5 py-0.5 font-mono text-[8px] font-bold tracking-[0.25em] text-red-300" dir="ltr">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                LIVE
              </span>
            </div>
            <div className="scrollbar-hide mt-2.5 flex gap-1.5 overflow-x-auto pb-0.5">
              {LIVE_CHANNELS.map((ch, i) => (
                <button
                  key={ch.channelId}
                  type="button"
                  onClick={() => { setLiveIdx(i); setLiveStarted(false); }}
                  aria-pressed={i === liveIdx}
                  className={cn(
                    "shrink-0 rounded-[2px] border px-2.5 py-1 text-[11px] font-bold transition-colors",
                    i === liveIdx
                      ? "border-primary bg-primary text-primary-foreground"
                      : "border-border/70 text-muted-foreground hover:border-primary/50 hover:text-foreground",
                  )}
                >
                  <span dir="auto">{ch.name}</span>
                </button>
              ))}
            </div>
            <p className="mt-1.5 flex items-center gap-2 font-mono text-[9px] tracking-[0.2em] text-muted-foreground">
              <span dir="auto">{liveCh.name}</span>
              {liveCh.latinName && <span dir="ltr">{"// " + liveCh.latinName.toUpperCase()}</span>}
              <a
                href={`https://www.youtube.com/channel/${liveCh.channelId}/live`}
                target="_blank"
                rel="noopener noreferrer"
                className="ms-auto shrink-0 font-bold text-primary hover:underline"
              >
                {lang === "ar" ? "المصدر على يوتيوب" : "SOURCE ON YOUTUBE"}
              </a>
            </p>
          </div>
        </HudPanel>

        <HudPanel title={t("dash_webcams")} kicker="SURVEILLANCE" icon={Video} href="/cameras">
          {camLoading ? (
            <div className="p-4"><LoadingState rows={2} /></div>
          ) : cameras.length === 0 ? (
            <div className="p-4"><EmptyState message={t("noResults")} /></div>
          ) : (
            <div className="grid min-h-0 flex-1 grid-cols-2 gap-px overflow-y-auto bg-border/60">
              {cameras.map((c) => (
                <Link key={c.id} href="/cameras" className="group relative block bg-black" title={c.location_name || c.name}>
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img
                    src={bust(c.source_url || "")}
                    alt={c.name}
                    loading="lazy"
                    referrerPolicy="no-referrer"
                    className="h-[76px] w-full object-cover opacity-90 transition-opacity group-hover:opacity-100"
                  />
                  <span className="absolute start-2 top-2 inline-flex items-center gap-1 bg-black/70 px-1.5 py-0.5 font-mono text-[8px] font-bold tracking-[0.2em] text-red-300" dir="ltr">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                    LIVE
                  </span>
                  <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 to-transparent px-2 pb-1.5 pt-5 text-[10px] font-bold text-white" dir="auto">
                    <span className="line-clamp-1">{c.location_name || c.name}</span>
                  </span>
                </Link>
              ))}
            </div>
          )}
        </HudPanel>

        <HudPanel title={t("dash_indicators")} kicker="INDICATORS" icon={Activity} href="/system-health">
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3.5">
            <div className="grid grid-cols-2 gap-x-3 gap-y-2.5">
              {kpiRows.map((k) => (
                <div key={k.label} className="flex items-center justify-between gap-2 border-b border-border/40 pb-1.5">
                  <span className="flex min-w-0 items-center gap-1.5">
                    <k.icon className="h-3.5 w-3.5 shrink-0 text-primary" />
                    <span className="truncate font-mono text-[9px] font-bold uppercase tracking-[0.18em] text-muted-foreground">{k.label}</span>
                  </span>
                  <span className="num shrink-0 text-base font-black tracking-tight" dir="auto">{k.value}</span>
                </div>
              ))}
            </div>
            {stats.by_country.length > 0 && (
              <div>
                <p className="mb-1.5 font-mono text-[9px] font-bold uppercase tracking-[0.25em] text-muted-foreground">{t("dash_byCountry")}</p>
                <div className="space-y-1.5">
                  {stats.by_country.slice(0, 5).map((c) => (
                    <div key={c.code} className="flex items-center gap-2 text-[11px]">
                      <span className="w-24 shrink-0 truncate text-muted-foreground" dir="auto">
                        {lang === "ar" && c.name_ar ? c.name_ar : c.name_en}
                      </span>
                      <span className="h-1.5 flex-1 overflow-hidden rounded-[2px] bg-accent/70" role="progressbar" aria-valuenow={Math.round((c.count / countryMax) * 100)} aria-valuemin={0} aria-valuemax={100}>
                        <span className="block h-full rounded-[2px] bg-gradient-to-l from-primary to-primary/50" style={{ width: `${Math.max(4, Math.round((c.count / countryMax) * 100))}%` }} />
                      </span>
                      <span className="num w-10 shrink-0 text-end font-mono">{formatNumber(c.count, lang)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </HudPanel>
      </div>
    </div>
  );
}
