"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";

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
  Globe,
  Play,
  Zap,
  Users,
  Lock,
  Terminal,
  MapPin,
  Share2,
  Video,
} from "lucide-react";
import { api, ApiError, type DashboardStats, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo, type UiLang } from "@/lib/format";
import { cn } from "@/lib/utils";

function StatCard({
  label,
  value,
  icon: Icon,
  variant = "default",
}: {
  label: string;
  value: string | number;
  icon: typeof Zap;
  variant?: "default" | "warning" | "success" | "destructive";
}) {
  const border = variant === "warning" ? "border-warning/30" : variant === "success" ? "border-success/30" : variant === "destructive" ? "border-destructive/30" : "border-primary/30";
  const text = variant === "warning" ? "text-warning" : variant === "success" ? "text-success" : variant === "destructive" ? "text-destructive" : "text-primary";
  return (
    <Card className={cn("glass lift-hover p-3.5 animate-fade-up", border)}>
      <div className="flex items-center justify-between mb-2.5">
        <span className={cn("flex h-8 w-8 items-center justify-center rounded-lg shadow-md", variant === "warning" ? "bg-warning/15 text-warning" : variant === "success" ? "bg-success/15 text-success" : variant === "destructive" ? "bg-destructive/15 text-destructive" : "bg-gradient-to-br from-primary/25 to-primary/5 text-primary")}>
          <Icon className={cn("h-4 w-4", variant === "default" && text)} />
        </span>
        <Badge variant={variant === "default" ? "secondary" : variant === "warning" ? "outline" : variant === "success" ? "outline" : variant} className={cn(
          "h-6 px-1.5 text-[10px]",
          variant === "warning" && "border-warning/40 text-warning bg-warning/10",
          variant === "success" && "border-success/40 text-success bg-success/10",
          variant === "destructive" && "border-destructive/40 text-destructive bg-destructive/10"
        )}>
          {variant === "warning" ? "تنبيه" : variant === "success" ? "سليم" : variant === "destructive" ? "حرج" : "عام"}
        </Badge>
      </div>
      <div className="flex items-baseline gap-1">
        <span className="font-mono text-2xl font-bold tabular-nums text-foreground">{value}</span>
        <span className="text-xs font-medium text-muted-foreground uppercase tracking-tight">{label}</span>
      </div>
    </Card>
  );
}

function NewsItem({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threatLevel = article.threat_level;
  const isBreaking = article.is_breaking;
  return (
    <Link
      href={`/news/${article.id}`}
      className={cn("block rounded-xl border border-transparent border-s-2 p-3 transition-all duration-200 group hover:bg-primary/5 hover:border-primary/20 hover:-translate-y-0.5",
        !threatLevel && "border-s-transparent",
        threatLevel === "CRITICAL" && "border-s-red-500/70",
        threatLevel === "HIGH" && "border-s-orange-500/70",
        threatLevel === "MEDIUM" && "border-s-amber-500/70",
        threatLevel === "LOW" && "border-s-lime-500/60")}
      aria-label={(lang === "ar" && article.title_ar) || article.title}
    >
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <h4 className="text-[12px] font-bold leading-snug group-hover:text-primary line-clamp-2 text-foreground" dir="auto">
            {(lang === "ar" && article.title_ar) || article.title}
          </h4>
          <div className="mt-1.5 flex items-center gap-x-1.5 gap-y-0.5 text-[9px] text-muted-foreground">
            {article.source && (
              <span className="flex items-center gap-0.5">
                <Globe className="h-2.5 w-2.5 shrink-0" />
                <span dir="auto">{article.source.name}</span>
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
                "px-1.5 py-0.5 rounded text-[8px] font-bold uppercase border",
                threatLevel === "CRITICAL" && "bg-red-500/20 text-red-400 border-red-500/40",
                threatLevel === "HIGH" && "bg-orange-500/20 text-orange-400 border-orange-500/40",
                threatLevel === "MEDIUM" && "bg-amber-500/20 text-amber-300 border-amber-500/40",
                threatLevel === "LOW" && "bg-lime-500/20 text-lime-300 border-lime-500/40"
              )}>{threatLevel}</span>
            )}
          </div>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          {isBreaking && (
            <span className="h-1.5 w-1.5 rounded-full bg-destructive animate-pulse shadow-[0_0_8px_hsl(358,78%,56%/0.6)]" aria-label={lang === "ar" ? "عاجل" : "Breaking"} />
          )}
        </div>
      </div>
    </Link>
  );
}

function IntelligenceFeed({ articles, lang, t }: { articles: NewsArticle[]; lang: UiLang; t: (key: DictKey) => string }) {
  if (articles.length === 0) {
    return (
      <Card className="glass border-glow p-4">
        <CardHeader className="px-0 py-0 flex flex-row items-center justify-between mb-3">
          <div className="flex items-center gap-1.5">
            <Newspaper className="h-3.5 w-3.5 text-primary" />
            <CardTitle className="text-xs font-bold tracking-tight">{t("nav_news")}</CardTitle>
          </div>
          <Link href="/news" className="text-[9px] text-primary hover:underline font-medium">{t("all")}</Link>
        </CardHeader>
        <CardContent className="p-0 pt-2">
          <EmptyState message={t("noResults")} />
        </CardContent>
      </Card>
    );
  }

  return (
    <Card className="glass border-glow overflow-hidden flex flex-col h-full">
      <CardHeader className="px-3 py-2 border-b border-border/60 flex flex-row items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Newspaper className="h-3.5 w-3.5 text-primary" />
          <CardTitle className="text-xs font-bold tracking-tight">{t("nav_news")}</CardTitle>
        </div>
        <Link href="/news" className="text-[9px] text-primary hover:underline font-medium">{t("all")}</Link>
      </CardHeader>
      <CardContent className="p-1.5 space-y-1.5 flex-1 overflow-y-auto">
        {articles.map((a) => (
          <NewsItem key={a.id} article={a} lang={lang} />
        ))}
      </CardContent>
    </Card>
  );
}

function StatusRow({ healthy, label }: { healthy: boolean | null; label: string }) {
  const { t } = useI18n();
  const color = healthy === null ? "bg-muted-foreground/50" : healthy ? "bg-success" : "bg-destructive";
  const text = healthy === null ? "—" : healthy ? t("health_healthy") : t("health_unhealthy");
  const txtColor = healthy === null ? "text-muted-foreground" : healthy ? "text-success" : "text-destructive";
  return (
    <div className="flex items-center gap-1.5 text-[10px]" title={label}>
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

  return (
    <Card className="glass border-glow overflow-hidden">
      <CardHeader className="px-3 py-2 border-b border-border/60 flex flex-row items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Activity className="h-3.5 w-3.5 text-primary" />
          <CardTitle className="text-xs font-bold tracking-tight">{t("health_title")}</CardTitle>
        </div>
        <Link href="/system-health" className="text-[9px] text-primary hover:underline font-medium">{t("js_details")}</Link>
      </CardHeader>
      <CardContent className="px-3 py-2 space-y-2.5">
        <div className="space-y-1">
          <StatusRow healthy={backendOk} label={t("health_title")} />
          <StatusRow healthy={dbHealthy} label={t("health_db")} />
          <StatusRow healthy={redisHealthy} label={t("health_redis")} />
        </div>

        <div className="border-t border-border/40 pt-2 space-y-1.5">
          <div className="flex items-center justify-between text-[10px]">
            <span className="text-muted-foreground">{t("dash_activeSources")}</span>
            <Badge variant="secondary">{activeSources} / {stats.total_sources}</Badge>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-accent/60" role="progressbar" aria-valuenow={stats.total_sources ? Math.round((activeSources / stats.total_sources) * 100) : 0} aria-valuemin={0} aria-valuemax={100}>
            <div className="h-full rounded-full bg-gradient-to-r from-primary to-success transition-all duration-700" style={{ width: `${stats.total_sources ? Math.min(100, Math.round((activeSources / stats.total_sources) * 100)) : 0}%` }} />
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
          <StatCard
            label={t("dash_total")}
            value={formatNumber(stats.total_articles, lang)}
            icon={Zap}
            variant="default"
          />
          <StatCard
            label={t("dash_breaking")}
            value={formatNumber(stats.breaking_articles, lang)}
            icon={Play}
            variant="warning"
          />
          <StatCard
            label={t("dash_activeSources")}
            value={`${activeSources}/${stats.total_sources}`}
            icon={Users}
            variant="success"
          />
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
            className="flex items-center justify-center gap-1.5 w-full text-[10px] font-medium px-2.5 py-1.5 rounded-lg bg-primary/10 border border-primary/30 text-primary hover:bg-primary/20 transition-colors"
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
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const queryClient = useQueryClient();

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

  useEffect(() => {
    if (error === "auth-required") router.replace("/login");
  }, [error, router]);

  if (loading) return (
    <div className="mx-auto max-w-6xl py-12">
      <LoadingState rows={6} />
    </div>
  );
  if (error === "auth-required") {
    return null;
  }
  if (error) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;
  if (!stats) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;

  const activeCount = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;

  return (
    <div className="min-h-screen space-y-0">
      {/* Top Command Strip */}
      <header className="relative overflow-hidden border-b border-primary/25 bg-[radial-gradient(ellipse_70%_130%_at_85%_-30%,hsl(var(--primary)/0.18),transparent),linear-gradient(to_bottom,hsl(var(--card)/0.85),hsl(var(--background)/0.6))] px-4 py-3 backdrop-blur-md">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2.5">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/40 shadow-lg shadow-primary/25">
              <ShieldAlert className="h-4.5 w-4.5 text-primary-foreground" />
            </div>
            <div className="min-w-0">
              <h1 className="font-bold tracking-tight text-foreground">{t("nav_dashboard_map")}</h1>
              <p className="text-[11px] leading-relaxed text-muted-foreground">{t("tagline")}</p>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {([
                  ["/map", "dash_openLiveMap", MapPin],
                  ["/yemen", "dash_openYemen", MapPin],
                  ["/cameras", "dash_openCameras", Video],
                  ["/social", "dash_openSocial", Share2],
                ] as [string, DictKey, typeof MapPin][]).map(([href, key, Icon]) => (
                  <Link
                    key={href}
                    href={href}
                    className="inline-flex items-center gap-1.5 rounded-full border border-primary/30 bg-primary/10 px-3 py-1 text-[11px] font-semibold text-primary transition-colors hover:bg-primary/20"
                  >
                    <Icon className="h-3.5 w-3.5" />
                    {t(key)}
                  </Link>
                ))}
              </div>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-[10px]">
            <StatCard
              label={t("dash_total")}
              value={formatNumber(stats.total_articles, lang)}
              icon={Zap}
              variant="default"
            />
            <StatCard
              label={t("dash_breaking")}
              value={formatNumber(stats.breaking_articles, lang)}
              icon={Play}
              variant="warning"
            />
            <StatCard
              label={t("dash_activeSources")}
              value={`${activeCount}/${stats.total_sources}`}
              icon={Users}
              variant="success"
            />
          </div>
        </div>
      </header>

      {/* Quick access to secondary modules */}
      <nav aria-label={t("dash_quickLinks")} className="flex flex-wrap items-center gap-1.5 border-b border-border/40 bg-card/50 px-4 py-1.5 backdrop-blur-sm">
        <span className="hud-label text-primary/80">{t("dash_quickLinks")}:</span>
        {([
          ["/events", "nav_events"], ["/timeline", "nav_timeline"], ["/entities", "nav_entities"],
          ["/correlations", "nav_correlations"], ["/reports", "nav_reports"], ["/map", "nav_map"], ["/live", "nav_live_tv"],
          ["/middle-east", "nav_middleEast"], ["/world", "nav_world"], ["/media", "nav_media"],
          ["/json-sources", "nav_json_sources"], ["/notifications", "nav_notifications"], ["/admin/audit", "nav_audit"],
        ] as [string, DictKey][]).map(([href, key]) => (
          <Link key={href} href={href} className="rounded-full border border-primary/20 bg-primary/5 px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground transition-all duration-150 hover:scale-105 active:scale-95 hover:border-primary/50 hover:bg-primary/10 hover:text-primary">
            {t(key)}
          </Link>
        ))}
      </nav>

      {/* Main Workspace */}
      <div className="grid grid-cols-1 gap-3 p-3 lg:grid-cols-[260px_minmax(0,1fr)_300px] lg:p-4 xl:min-h-[calc(100vh-12rem)]">
        {/* LEFT — Live Intelligence Feed (compact rail) */}
        <aside className="order-2 min-w-0 space-y-2 animate-fade-up lg:order-1">
          <IntelligenceFeed articles={latestNews} lang={lang} t={t} />
        </aside>

        {/* CENTER — Dominant Intelligence Map */}
        <main className="order-1 min-w-0 animate-fade-up lg:order-2" style={{ animationDelay: "80ms" }}>
          <IntelMap />
        </main>

        {/* RIGHT — Compact Operational Status */}
        <aside className="order-3 space-y-2 animate-fade-up" style={{ animationDelay: "160ms" }}>
          <OperationalStatus stats={stats} health={health} ready={ready} lang={lang} t={t} />
        </aside>
      </div>
    </div>
  );
}
