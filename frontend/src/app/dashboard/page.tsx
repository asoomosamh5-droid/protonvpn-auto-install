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
 * Batch 12 radical dashboard: Yemen spotlight FIRST (amber hero),
 * KPI strip, then a two-column workspace — on-demand news filters
 * (fetch per chip) on the wide side, map + live TV + system status
 * on the rail. No trace of the Batch 8 three-column map-first layout.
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
      return (await api.getNews({ country_code: "YE", sort: "date_desc", size: 12 })).items ?? [];
    case "breaking":
      return (await api.getNews({ is_breaking: true, sort: "date_desc", size: 12 })).items ?? [];
    case "mideast":
      return (await api.getNews({ region_class: "middle_east", sort: "date_desc", size: 12 })).items ?? [];
    case "world":
      return (await api.getNews({ region_class: "international", sort: "date_desc", size: 12 })).items ?? [];
    case "bookmarks":
      return (await api.listBookmarks(1, 12)).items ?? [];
    default:
      return (await api.getNews({ sort: "date_desc", size: 12 })).items ?? [];
  }
}

function articleTitle(a: NewsArticle, lang: UiLang): string {
  return (lang === "ar" && a.title_ar) || a.title;
}

function countryLabel(a: NewsArticle, lang: UiLang): string | null {
  if (!a.country) return null;
  return lang === "ar" ? a.country.name_ar || a.country.name_en : a.country.name_en;
}

function KpiTile({
  label,
  value,
  icon: Icon,
  accent = false,
}: {
  label: string;
  value: string;
  icon: typeof Zap;
  accent?: boolean;
}) {
  return (
    <div className="surface-card flex items-center justify-between gap-3 p-4">
      <div className="min-w-0">
        <p className="truncate text-[11px] font-semibold text-muted-foreground">{label}</p>
        <p className="num mt-0.5 truncate text-2xl font-black tracking-tight" dir="auto">{value}</p>
      </div>
      <span
        className={cn(
          "flex h-10 w-10 shrink-0 items-center justify-center rounded-2xl",
          accent
            ? "bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/40"
            : "bg-primary/12 text-primary ring-1 ring-primary/30",
        )}
      >
        <Icon className="h-5 w-5" />
      </span>
    </div>
  );
}

function NewsRow({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threat = article.threat_level;
  const country = countryLabel(article, lang);
  return (
    <Link
      href={`/news/${article.id}`}
      className={cn(
        "group -mx-2 flex items-start gap-3 rounded-xl border-s-[3px] border-transparent px-2 py-3 transition-colors hover:bg-primary/5",
        threat === "CRITICAL" && "border-s-red-500",
        threat === "HIGH" && "border-s-orange-400",
        threat === "MEDIUM" && "border-s-amber-400",
        threat === "LOW" && "border-s-primary/60",
      )}
      aria-label={articleTitle(article, lang)}
    >
      {article.thumbnail_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={article.thumbnail_url} alt="" loading="lazy" className="h-20 w-28 shrink-0 rounded-xl object-cover ring-1 ring-border/60" />
      ) : null}
      <div className="min-w-0 flex-1">
        <h3 className="line-clamp-2 text-[15px] font-bold leading-snug group-hover:text-primary" dir="auto">
          {articleTitle(article, lang)}
        </h3>
        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-[11px] text-muted-foreground">
          {article.source && <span dir="auto">{article.source.name}</span>}
          {article.published_at && (
            <span className="inline-flex items-center gap-1">
              <Clock3 className="h-3 w-3" />
              <time>{timeAgo(article.published_at, lang)}</time>
            </span>
          )}
          {country && (
            <span className="inline-flex items-center gap-1">
              <MapPin className="h-3 w-3" />
              <span dir="auto">{country}</span>
            </span>
          )}
          {article.is_breaking && (
            <span className="inline-flex items-center gap-1 font-bold text-destructive">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-destructive" aria-hidden="true" />
              {lang === "ar" ? "عاجل" : "Breaking"}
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
      <span className={cn("h-2 w-2 rounded-full shrink-0", color)} />
      <span className={cn("font-mono tabular-nums", txtColor)}>{text}</span>
      <span className="text-muted-foreground truncate">{label}</span>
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
        <Link href="/system-health" className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline">
          {t("js_details")}
          <ArrowLeft className="h-3 w-3" />
        </Link>
      </div>
      <div className="space-y-1">
        <StatusRow healthy={backendOk} label={t("health_title")} />
        <StatusRow healthy={dbHealthy} label={t("health_db")} />
        <StatusRow healthy={redisHealthy} label={t("health_redis")} />
      </div>
      <div className="mt-3 border-t border-border/40 pt-3">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_activeSources")}</span>
          <Badge variant="secondary">{activeSources} / {stats.total_sources}</Badge>
        </div>
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-accent/60" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full rounded-full bg-gradient-to-r from-primary to-success transition-all duration-700" style={{ width: `${pct}%` }} />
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
        <div className="mt-3 border-t border-border/40 pt-3">
          <p className="mb-1.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">{t("dash_byCountry")}</p>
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
  const [filter, setFilter] = useState<FilterKey>("all");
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

  // On-demand news: refetch whenever the chip filter changes.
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

  return (
    <div className="mx-auto w-full max-w-[1500px] space-y-4 p-3 lg:p-5">
      {/* YEMEN SPOTLIGHT — first thing on the platform (Batch 12) */}
      <section className="hero-yemen surface-card relative overflow-hidden p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="hud-label font-bold" style={{ color: "hsl(43 93% 65%)" }}>{t("dash_yemen_kicker")}</p>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-amber-500 px-2.5 py-1 text-[10px] font-black text-black shadow-lg shadow-amber-500/30">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-black" aria-hidden="true" />
            {t("nav_yemen")}
          </span>
        </div>
        {heroTop ? (
          <>
            <Link href={`/news/${heroTop.id}`} className="group mt-3 block">
              <h1 className="max-w-3xl text-2xl font-black leading-snug tracking-tight group-hover:text-amber-300 sm:text-3xl" dir="auto">
                {articleTitle(heroTop, lang)}
              </h1>
            </Link>
            <p className="mt-2 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
              {heroTop.source && <span dir="auto">{heroTop.source.name}</span>}
              {heroTop.published_at && (
                <span className="inline-flex items-center gap-1">
                  <Clock3 className="h-3 w-3" />
                  {timeAgo(heroTop.published_at, lang)}
                </span>
              )}
            </p>
            {yemenHero.length > 1 && (
              <ul className="mt-4 grid gap-2 sm:grid-cols-2">
                {yemenHero.slice(1).map((a) => (
                  <li key={a.id}>
                    <Link href={`/news/${a.id}`} className="group flex items-start gap-2 rounded-xl border border-amber-400/15 bg-black/20 px-3 py-2 transition-colors hover:border-amber-400/40 hover:bg-black/30">
                      <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-amber-400" aria-hidden="true" />
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-semibold group-hover:text-amber-200" dir="auto">{articleTitle(a, lang)}</span>
                        <span className="num text-[11px] text-muted-foreground">
                          {a.source?.name ? <span dir="auto">{a.source.name} · </span> : null}
                          {a.published_at ? timeAgo(a.published_at, lang) : ""}
                        </span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </>
        ) : (
          <h1 className="mt-3 text-3xl font-black tracking-tight">{t("nav_yemen")}</h1>
        )}
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted-foreground">{t("dash_yemen_sub")}</p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Link href="/yemen" className="inline-flex items-center gap-1.5 rounded-full bg-amber-500 px-4 py-2 text-sm font-black text-black shadow-lg shadow-amber-500/30 transition-transform hover:scale-[1.03]">
            {t("nav_yemen")}
            <ArrowLeft className="h-4 w-4" />
          </Link>
          <Link href="/map" className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/40 px-4 py-2 text-sm font-semibold backdrop-blur transition-colors hover:bg-accent">
            <MapPin className="h-4 w-4 text-amber-400" />
            {t("nav_map")}
          </Link>
          <Link href="/live" className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-background/40 px-4 py-2 text-sm font-semibold backdrop-blur transition-colors hover:bg-accent">
            <Tv className="h-4 w-4 text-amber-400" />
            {t("nav_live_tv")}
          </Link>
        </div>
      </section>

      {/* KPI strip */}
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <KpiTile label={t("dash_total")} value={formatNumber(stats.total_articles, lang)} icon={Zap} />
        <KpiTile label={t("dash_breaking")} value={formatNumber(stats.breaking_articles, lang)} icon={Play} accent />
        <KpiTile label={t("dash_activeSources")} value={`${activeCount}/${stats.total_sources}`} icon={Users} />
        <KpiTile
          label={t("dash_lastSuccess")}
          value={stats.last_successful_collection ? timeAgo(stats.last_successful_collection, lang) : t("never")}
          icon={Activity}
        />
      </div>

      {/* Main workspace: on-demand news (wide) + rail (map/live/status) */}
      <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section className="surface-card min-w-0 p-4 sm:p-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-lg font-black tracking-tight">{t("dash_on_demand")}</h2>
            <Link href="/news" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
              {t("all")}
              <ArrowLeft className="h-3.5 w-3.5" />
            </Link>
          </div>
          <div className="scrollbar-hide -mx-1 flex gap-1.5 overflow-x-auto px-1 pb-1" role="tablist" aria-label={t("dash_on_demand")}>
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
                    "shrink-0 rounded-full border px-3.5 py-1.5 text-xs font-bold transition-all",
                    active
                      ? yemenChip
                        ? "border-amber-400 bg-amber-500 text-black shadow-lg shadow-amber-500/30"
                        : "border-primary bg-primary text-primary-foreground shadow-lg shadow-primary/30"
                      : "border-border/70 bg-background/40 text-muted-foreground hover:border-primary/50 hover:text-foreground",
                  )}
                >
                  {t(f.label)}
                </button>
              );
            })}
          </div>
          <div className="mt-2">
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

        <aside className="min-w-0 space-y-4">
          <section className="surface-card overflow-hidden p-2" aria-label={t("nav_map")}>
            <IntelMap />
          </section>

          <section className="surface-card p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="flex items-center gap-1.5 text-sm font-bold">
                <Tv className="h-4 w-4 text-primary" />
                {t("dash_live_now")}
              </h2>
              <Link href="/live" className="inline-flex items-center gap-1 text-[11px] font-medium text-primary hover:underline">
                {t("all")}
                <ArrowLeft className="h-3 w-3" />
              </Link>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {LIVE_CHANNELS.slice(0, 4).map((ch) => (
                <Link
                  key={ch.channelId}
                  href="/live"
                  className="group rounded-xl border border-border/60 bg-background/40 p-3 transition-colors hover:border-primary/50 hover:bg-primary/5"
                >
                  <span className="flex items-center gap-1.5 text-[13px] font-bold">
                    <span className="h-1.5 w-1.5 rounded-full bg-red-500 shadow-[0_0_8px_hsl(358,78%,56%/0.8)]" aria-hidden="true" />
                    <span className="truncate" dir="auto">{ch.name}</span>
                  </span>
                  {ch.latinName && (
                    <span className="mt-0.5 block truncate text-[10px] text-muted-foreground" dir="ltr">{ch.latinName}</span>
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
