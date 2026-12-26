"use client";

import { useEffect, useState } from "react";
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
  Zap,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { IntelMap } from "@/components/feed/intel-map";
import { LIVE_CHANNELS } from "@/components/feed/live-tv";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { api, ApiError, type DashboardStats, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo, type UiLang } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Batch 13 (Gotham-grade tactical dashboard): Yemen situation bar,
 * KPI data band, then the ops grid — a BIG interactive tactical map
 * beside the intel rail (segmented on-demand filters + feed, live
 * channels, system status). Sharp military panels throughout.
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

async function fetchFilter(f: FilterKey): Promise<NewsArticle[]> {
  switch (f) {
    case "yemen":
      return (await api.getNews({ country_code: "YE", sort: "date_desc", size: 14 })).items ?? [];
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

function NewsRow({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threat = article.threat_level;
  const country = countryLabel(article, lang);
  return (
    <Link
      href={`/news/${article.id}`}
      className={cn(
        "group -mx-2 flex items-start gap-2.5 rounded-[3px] border-s-2 border-transparent px-2 py-2.5 transition-colors hover:bg-primary/5",
        threat === "CRITICAL" && "border-s-red-500",
        threat === "HIGH" && "border-s-orange-400",
        threat === "MEDIUM" && "border-s-amber-400",
        threat === "LOW" && "border-s-primary/60",
      )}
      aria-label={articleTitle(article, lang)}
    >
      {article.thumbnail_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={article.thumbnail_url} alt="" loading="lazy" className="h-14 w-20 shrink-0 rounded-[3px] object-cover ring-1 ring-border/60" />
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
    <section className="surface-card p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-sm font-bold">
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
      {stats.by_country.length > 0 && (
        <div className="mt-3 border-t border-border/50 pt-3">
          <p className="mb-1.5 font-mono text-[9px] font-bold uppercase tracking-[0.25em] text-muted-foreground">{t("dash_byCountry")}</p>
          <div className="space-y-1">
            {stats.by_country.slice(0, 5).map((c) => (
              <div key={c.code} className="flex items-center justify-between text-[11px]">
                <span className="truncate text-muted-foreground" dir="auto">
                  {lang === "ar" && c.name_ar ? c.name_ar : c.name_en}
                </span>
                <span className="num font-mono text-foreground">{formatNumber(c.count, lang)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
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
          setYemenHero(y?.items ?? []);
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
  const kpis = [
    { label: t("dash_total"), value: formatNumber(stats.total_articles, lang), icon: Zap, accent: false },
    { label: t("dash_breaking"), value: formatNumber(stats.breaking_articles, lang), icon: Play, accent: true },
    { label: t("dash_activeSources"), value: `${activeCount}/${stats.total_sources}`, icon: Users, accent: false },
    { label: t("dash_lastSuccess"), value: stats.last_successful_collection ? timeAgo(stats.last_successful_collection, lang) : t("never"), icon: Activity, accent: false },
  ];

  return (
    <div className="mx-auto w-full max-w-[1600px] space-y-3 p-3 lg:p-4">
      {/* THEATER 01 — Yemen situation bar (first, always) */}
      <section
        className="hero-yemen surface-card relative overflow-hidden px-4 py-3.5 text-black sm:px-5"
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
                {heroTop.is_breaking && <span className="font-bold text-destructive">FLASH</span>}
              </p>
            </Link>
          ) : (
            <p className="min-w-0 flex-1 text-sm text-black/70">{t("dash_yemen_sub")}</p>
          )}
          <Link
            href="/yemen"
            className="inline-flex items-center gap-1.5 rounded-[3px] bg-black px-4 py-2 text-sm font-black text-amber-300 transition-colors hover:bg-neutral-900"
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

      {/* KPI data band */}
      <section className="grid grid-cols-2 gap-px overflow-hidden rounded-[4px] border border-border bg-border/70 lg:grid-cols-4" aria-label={t("nav_dashboard_map")}>
        {kpis.map((k) => (
          <div key={k.label} className="flex items-center justify-between gap-2 bg-card px-4 py-3">
            <div className="min-w-0">
              <p className="truncate font-mono text-[9px] font-bold uppercase tracking-[0.22em] text-muted-foreground">{k.label}</p>
              <p className="num mt-0.5 truncate text-xl font-black tracking-tight" dir="auto">{k.value}</p>
            </div>
            <k.icon className={cn("h-5 w-5 shrink-0", k.accent ? "text-amber-400" : "text-primary")} />
          </div>
        ))}
      </section>

      {/* OPS GRID: big tactical map (wide) + intel rail */}
      <div className="grid grid-cols-1 items-start gap-3 xl:grid-cols-[minmax(0,1fr)_380px]">
        <section className="surface-card min-w-0 overflow-hidden">
          <div className="flex items-center justify-between gap-2 border-b border-border/60 px-3 py-2">
            <h2 className="flex items-center gap-2 text-sm font-black">
              <MapPin className="h-4 w-4 text-primary" />
              {t("nav_map")}
              <span className="hidden font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground sm:inline" dir="ltr">TAC MAP // LIVE</span>
            </h2>
            <Link href="/map" className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
              {t("dash_open_tacmap")}
              <ArrowLeft className="h-3 w-3" />
            </Link>
          </div>
          <IntelMap />
        </section>

        <aside className="min-w-0 space-y-3">
          {/* Intel feed with segmented on-demand filters */}
          <section className="surface-card p-3.5">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="flex items-center gap-1.5 text-sm font-black">
                <Newspaper className="h-4 w-4 text-primary" />
                {t("dash_on_demand")}
              </h2>
              <Link href="/news" className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
                {t("all")}
                <ArrowLeft className="h-3 w-3" />
              </Link>
            </div>
            <div className="grid grid-cols-3 gap-px border border-border/70 bg-border/70" role="tablist" aria-label={t("dash_on_demand")}>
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
                      "bg-card px-2 py-2 text-[11px] font-bold transition-colors",
                      active
                        ? yemenChip
                          ? "bg-amber-500 text-black"
                          : "bg-primary text-primary-foreground"
                        : "text-muted-foreground hover:bg-accent hover:text-foreground",
                    )}
                  >
                    {t(f.label)}
                  </button>
                );
              })}
            </div>
            <div className="mt-1.5 max-h-[340px] overflow-y-auto">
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
          </section>

          {/* Live channels */}
          <section className="surface-card p-3.5">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="flex items-center gap-1.5 text-sm font-black">
                <Tv className="h-4 w-4 text-primary" />
                {t("dash_live_now")}
              </h2>
              <Link href="/live" className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
                {t("all")}
                <ArrowLeft className="h-3 w-3" />
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-px overflow-hidden rounded-[3px] border border-border/70 bg-border/70">
              {LIVE_CHANNELS.slice(0, 4).map((ch) => (
                <Link key={ch.channelId} href="/live" className="group bg-card p-3 transition-colors hover:bg-primary/5">
                  <span className="flex items-center gap-1.5 text-[13px] font-bold">
                    <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-red-500 shadow-[0_0_8px_hsl(358,78%,56%/0.8)]" aria-hidden="true" />
                    <span className="truncate" dir="auto">{ch.name}</span>
                  </span>
                  {ch.latinName && (
                    <span className="mt-0.5 block truncate font-mono text-[9px] tracking-wider text-muted-foreground" dir="ltr">{ch.latinName}</span>
                  )}
                </Link>
              ))}
            </div>
          </section>

          <OperationalStatus stats={stats} health={health} ready={ready} lang={lang} t={t} />
        </aside>
      </div>
    </div>
  );
}
