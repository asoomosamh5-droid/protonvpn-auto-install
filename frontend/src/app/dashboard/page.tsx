"use client";

import { useEffect, useState } from "react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { IntelMap } from "@/components/feed/intel-map";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import {
  ShieldAlert,
  Newspaper,
  Activity,
  Clock3,
  AlertTriangle,
  ExternalLink,
  Globe,
  Play,
  Zap,
  Circle,
  Target,
  Users,
  Lock,
  Terminal,
} from "lucide-react";
import { api, type DashboardStats, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo, type UiLang } from "@/lib/format";
import { cn } from "@/lib/utils";

function StatChip({
  label,
  value,
  variant = "default",
}: {
  label: string;
  value: string | number;
  variant?: "default" | "warning" | "success" | "destructive";
}) {
  return (
    <div className="flex flex-col items-start gap-0.5">
      <span className={cn(
        "font-mono text-sm font-bold tabular-nums leading-none",
        variant === "warning" && "text-warning",
        variant === "success" && "text-success",
        variant === "destructive" && "text-destructive",
        variant === "default" && "text-foreground"
      )}>{value}</span>
      <span className="text-[9px] uppercase tracking-wider text-muted-foreground">{label}</span>
    </div>
  );
}

function StatusIndicator({
  healthy,
  label,
}: {
  healthy: boolean | null;
  label: string;
}) {
  const { t } = useI18n();
  const color = healthy === null ? "bg-muted-foreground/50" : healthy ? "bg-success" : "bg-destructive";
  const text = healthy === null ? "—" : healthy ? t("health_healthy") : t("health_unhealthy");
  return (
    <div className="flex items-center gap-1.5 text-[10px]" title={label}>
      <span className={cn("h-2 w-2 rounded-full shrink-0", color)} />
      <span className={cn("font-mono tabular-nums", healthy ? "text-success" : "text-destructive")}>
        {text}
      </span>
      <span className="text-muted-foreground truncate">{label}</span>
    </div>
  );
}

function NewsItem({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threatLevel = article.threat_level;
  const isBreaking = article.is_breaking;

  return (
    <Link
      href={`/news/${article.id}`}
      className="block rounded-lg border border-transparent p-2.5 transition-colors group hover:bg-primary/5 hover:border-primary/20"
      aria-label={article.title}
    >
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <h4 className="text-[12px] font-semibold leading-snug group-hover:text-primary line-clamp-2" dir="auto">
            {article.title}
          </h4>
          <div className="mt-1 flex items-center gap-x-1.5 gap-y-0.5 text-[9px] text-muted-foreground">
            {article.source && (
              <span className="flex items-center gap-0.5">
                <Globe className="h-2.5 w-2.5 shrink-0" />
                <span>{article.source.name}</span>
              </span>
            )}
            {article.published_at && (
              <span className="flex items-center gap-0.5">
                <Clock3 className="h-2.5 w-2.5 shrink-0" />
                <time>{timeAgo(article.published_at, lang)}</time>
              </span>
            )}
            {article.location?.city && (
              <span className="inline-flex items-center gap-0.5 text-primary/90">
                <span className="h-1 w-1 rounded-full bg-primary inline-block" />
                <span dir="auto">{article.location.city}</span>
              </span>
            )}
            {threatLevel && (
              <span className={cn(
                "px-1 py-0.5 rounded text-[8px] font-bold uppercase",
                threatLevel === "CRITICAL" && "bg-red-600/30 text-red-400 border border-red-500/40",
                threatLevel === "HIGH" && "bg-orange-500/30 text-orange-400 border border-orange-500/40",
                threatLevel === "MEDIUM" && "bg-amber-500/30 text-amber-300 border border-amber-500/40",
                threatLevel === "LOW" && "bg-lime-600/25 text-lime-300 border border-lime-500/40"
              )}>{threatLevel}</span>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {isBreaking && (
            <span className="h-1.5 w-1.5 rounded-full bg-destructive animate-pulse" aria-label={lang === "ar" ? "عاجل" : "Breaking"} />
          )}
        </div>
      </div>
    </Link>
  );
}

function IntelligenceFeed({ articles, lang, t }: { articles: NewsArticle[]; lang: UiLang; t: (key: DictKey) => string }) {
  if (articles.length === 0) {
    return (
      <Card className="glass border-glow">
        <CardContent className="p-4">
          <EmptyState message={t("noResults")} />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="glass border-glow overflow-hidden">
      <CardHeader className="px-3 py-2 border-b border-border/60 flex flex-row items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Newspaper className="h-3.5 w-3.5 text-primary" />
          <CardTitle className="text-xs font-bold tracking-tight">{t("nav_news")}</CardTitle>
        </div>
        <Link href="/news" className="text-[9px] text-primary hover:underline">{t("all")}</Link>
      </CardHeader>
      <CardContent className="p-1.5 space-y-0 max-h-[60vh] overflow-y-auto">
        {articles.map((a) => (
          <NewsItem key={a.id} article={a} lang={lang} />
        ))}
      </CardContent>
    </Card>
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

  return (
    <Card className="glass border-glow">
      <CardHeader className="px-3 py-2 border-b border-border/60 flex flex-row items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Activity className="h-3.5 w-3.5 text-primary" />
          <CardTitle className="text-xs font-bold tracking-tight">{t("health_title")}</CardTitle>
        </div>
        <Link href="/system-health" className="text-[9px] text-primary hover:underline">{t("js_details")}</Link>
      </CardHeader>
      <CardContent className="px-3 py-2 space-y-2.5">
        <div className="space-y-1">
          <StatusIndicator healthy={backendOk} label={t("health_title")} />
          <StatusIndicator healthy={dbHealthy} label={t("health_db")} />
          <StatusIndicator healthy={redisHealthy} label={t("health_redis")} />
        </div>

        <div className="border-t border-border/40 pt-2 space-y-1.5">
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-muted-foreground">{t("dash_activeSources")}</span>
            <Badge variant="secondary">{activeSources} / {stats.total_sources}</Badge>
          </div>
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-muted-foreground">{t("dash_lastSuccess")}</span>
            <span className="font-mono tabular-nums text-primary">
              {stats.last_successful_collection
                ? `${formatDate(stats.last_successful_collection, lang)} (${timeAgo(stats.last_successful_collection, lang)})`
                : t("never")}
            </span>
          </div>
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-muted-foreground">{t("dash_recentFailed")}</span>
            <Badge variant={stats.failed_jobs_24h > 20 ? "destructive" : "secondary"}>
              {formatNumber(stats.failed_jobs_24h, lang)}
            </Badge>
          </div>
        </div>

        <div className="border-t border-border/40 pt-2 space-y-1.5">
          <StatChip label={t("dash_total")} value={formatNumber(stats.total_articles, lang)} />
          <StatChip label={t("dash_breaking")} value={formatNumber(stats.breaking_articles, lang)} variant="warning" />
          <StatChip label={t("dash_latest24")} value={formatNumber(stats.latest_24h, lang)} variant="default" />
        </div>

        {stats.by_country.length > 0 && (
          <div className="border-t border-border/40 pt-2 space-y-1">
            <p className="text-[9px] font-medium text-muted-foreground uppercase tracking-tight">{t("dash_byCountry")}</p>
            <div className="space-y-0.5 max-h-32 overflow-y-auto">
              {stats.by_country.slice(0, 6).map((c) => (
                <div key={c.code} className="flex items-center justify-between text-[10px]">
                  <span className="text-muted-foreground truncate" dir="auto">
                    {lang === "ar" && c.name_ar ? c.name_ar : c.name_en}
                  </span>
                  <span className="font-mono tabular-nums text-foreground">{formatNumber(c.count, lang)}</span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="border-t border-border/40 pt-2">
          <Link
            href="/ai"
            className="flex items-center justify-center gap-1 w-full text-[10px] font-medium px-2.5 py-1.5 rounded-md bg-primary/10 border border-primary/30 text-primary hover:bg-primary/20 transition-colors"
          >
            <Zap className="h-3 w-3" />
            {t("nav_ai")}
          </Link>
        </div>
      </CardContent>
    </Card>
  );
}

export default function DashboardPage() {
  const { t, lang } = useI18n();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [latestNews, setLatestNews] = useState<NewsArticle[]>([]);
  const [health, setHealth] = useState<{ status: string; environment: string } | null>(null);
  const [ready, setReady] = useState<{ status: string; checks: { name: string; healthy: boolean; detail: string }[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [s, n] = await Promise.all([
          api.getStats(),
          api.getNews({ sort: "date_desc", size: 10 }),
        ]);
        if (!cancelled) {
          setStats(s);
          setLatestNews(n.items ?? []);
        }
      } catch {
        setError(true);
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

  if (loading) return <div className="mx-auto max-w-6xl"><LoadingState rows={6} /></div>;
  if (error) return <ErrorState onRetry={() => void void 0} />;
  if (!stats) return <ErrorState onRetry={() => void void 0} />;

  const activeCount = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;

  return (
    <div className="min-h-screen space-y-0">
      {/* Top Command Strip */}
      <header className="sticky top-0 z-40 border-b border-border/40 bg-background/80 backdrop-blur-md px-4 py-2.5">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-gradient-to-br from-primary to-primary/40 shadow-lg shadow-primary/25">
              <ShieldAlert className="h-4.5 w-4.5 text-primary-foreground" />
            </div>
            <div className="min-w-0">
              <h1 className="font-bold tracking-tight text-sm">{t("nav_dashboard_map")}</h1>
              <p className="text-[9px] text-muted-foreground">{t("tagline")}</p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[10px]">
            <StatChip label={t("dash_total")} value={formatNumber(stats.total_articles, lang)} />
            <StatChip label={t("dash_breaking")} value={formatNumber(stats.breaking_articles, lang)} variant="warning" />
            <StatChip label={t("dash_activeSources")} value={`${activeCount}/${stats.total_sources}`} variant="success" />
          </div>
        </div>
      </header>

      {/* Quick access to secondary modules kept out of the compact sidebar */}
      <nav aria-label={t("dash_quickLinks")} className="flex flex-wrap items-center gap-1.5 border-b border-border/40 bg-card/40 px-4 py-1.5">
        <span className="hud-label text-primary/80 me-1">{t("dash_quickLinks")}:</span>
        {([
          ["/events", "nav_events"], ["/timeline", "nav_timeline"], ["/entities", "nav_entities"],
          ["/correlations", "nav_correlations"], ["/reports", "nav_reports"], ["/map", "nav_map"],
          ["/middle-east", "nav_middleEast"], ["/world", "nav_world"], ["/media", "nav_media"],
          ["/json-sources", "nav_json_sources"], ["/notifications", "nav_notifications"], ["/admin/audit", "nav_audit"],
        ] as [string, DictKey][]).map(([href, key]) => (
          <Link key={href} href={href} className="rounded-full border border-primary/25 bg-primary/5 px-2.5 py-0.5 text-[11px] text-muted-foreground transition-colors hover:border-primary/50 hover:bg-primary/15 hover:text-primary">
            {t(key)}
          </Link>
        ))}
      </nav>

      {/* Main Workspace: Full-height dominant map with side rails */}
      <div className="grid grid-cols-[280px_minmax(0,1fr)_320px] gap-0 min-h-[calc(100vh-72px)]">
        {/* LEFT — Live Intelligence Feed (compact rail) */}
        <aside className="space-y-2.5 order-2 lg:order-1 min-w-0">
          <IntelligenceFeed articles={latestNews} lang={lang} t={t} />
        </aside>

        {/* CENTER — Dominant Intelligence Map */}
        <main className="order-1 lg:order-2 min-w-0 flex-1">
          <IntelMap />
        </main>

        {/* RIGHT — Compact Operational Status */}
        <aside className="space-y-2.5 order-3">
          <OperationalStatus stats={stats} health={health} ready={ready} lang={lang} t={t} />
        </aside>
      </div>
    </div>
  );
}