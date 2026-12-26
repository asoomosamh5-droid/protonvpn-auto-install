"use client";

import { useMemo } from "react";
import { useQuery } from "@tanstack/react-query";
import { Activity, BrainCircuit, CheckCircle2, Database, RefreshCw, XCircle } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { LoadingState } from "@/components/feed/states";
import { api } from "@/lib/api";
import { formatDate, timeAgo } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const SOURCE_STATUS_CLS: Record<string, string> = {
  healthy: "border-emerald-500 text-emerald-400",
  connected: "border-sky-500 text-sky-400",
  degraded: "border-amber-500 text-amber-400",
  failed: "border-destructive text-destructive",
  auth_required: "border-destructive text-destructive",
  rate_limited: "border-amber-500 text-amber-400",
  disabled: "text-muted-foreground",
  untested: "text-muted-foreground",
};

export default function SystemHealthPage() {
  const { t, lang } = useI18n();

  const health = useQuery({ queryKey: ["health"], queryFn: api.getHealth, retry: false });
  const ready = useQuery({ queryKey: ["health-ready"], queryFn: api.getHealthReady, retry: false, refetchInterval: 30000 });
  const sources = useQuery({ queryKey: ["sources"], queryFn: api.getSources });
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.getStats });
  const aiStatus = useQuery({ queryKey: ["ai-status"], queryFn: () => api.getAiStatus(false), retry: false });
  const storage = useQuery({ queryKey: ["storage"], queryFn: () => api.getStorage(), retry: false });

  const statusCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const s of sources.data ?? []) {
      const k = s.status || "untested";
      counts[k] = (counts[k] ?? 0) + 1;
    }
    return counts;
  }, [sources.data]);

  const loading = health.isPending || ready.isPending;
  const overallOk = ready.data?.status === "ready";

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
          <Activity className="h-6 w-6 text-primary" />
          {t("health_title")}
        </h1>
        <Button
          size="sm"
          variant="outline"
          onClick={() => {
            void health.refetch(); void ready.refetch(); void sources.refetch(); void stats.refetch(); void aiStatus.refetch(); void storage.refetch();
          }}
        >
          <RefreshCw className="h-4 w-4 me-1" />
          {t("retry")}
        </Button>
      </div>

      {loading ? (
        <LoadingState />
      ) : (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">{t("health_title")}</p>
              <p className={cn("flex items-center gap-1.5 font-semibold", overallOk ? "text-emerald-400" : "text-destructive")}>
                {overallOk ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                {health.data?.status ?? "—"}
              </p>
              <p className="text-xs text-muted-foreground" dir="ltr">
                {health.data ? `${health.data.version} · ${health.data.environment}` : ""}
              </p>
            </Card>
            {(ready.data?.checks ?? []).map((check) => (
              <Card key={check.name} className="p-4 space-y-1">
                <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  {check.name === "database" ? <Database className="h-3.5 w-3.5" /> : null}
                  {check.name === "database" ? t("health_db") : check.name === "redis" ? t("health_redis") : check.name}
                </p>
                <p className={cn("flex items-center gap-1.5 font-semibold", check.healthy ? "text-emerald-400" : "text-destructive")}>
                  {check.healthy ? <CheckCircle2 className="h-4 w-4" /> : <XCircle className="h-4 w-4" />}
                  {check.healthy ? t("health_healthy") : t("health_unhealthy")}
                </p>
                <p className="text-xs text-muted-foreground">{check.detail}</p>
              </Card>
            ))}
            <Card className="p-4 space-y-1">
              <p className="flex items-center gap-1.5 text-xs text-muted-foreground">
                <BrainCircuit className="h-3.5 w-3.5" />
                {t("nav_ai")}
              </p>
              <p className="font-semibold" dir="ltr">
                {aiStatus.data ? `${aiStatus.data.active_provider ?? "—"} · ${aiStatus.data.active_model ?? "—"}` : "—"}
              </p>
              <p className="text-xs text-muted-foreground">
                {aiStatus.data?.configured ? t("ai_configured") : t("ai_notConfigured")}
                {aiStatus.data ? ` · ${aiStatus.data.status}` : ""}
              </p>
            </Card>
          </div>

          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">{t("dash_total")}</p>
              <p className="text-xl font-bold">{stats.data?.total_articles ?? "—"}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">{t("dash_activeSources")}</p>
              <p className="text-xl font-bold">{stats.data?.active_sources ?? "—"}/{stats.data?.total_sources ?? "—"}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">{t("dash_recentFailed")}</p>
              <p className="text-xl font-bold">{stats.data?.failed_jobs_24h ?? "—"}</p>
            </Card>
            <Card className="p-4 space-y-1">
              <p className="text-xs text-muted-foreground">{t("dash_lastSuccess")}</p>
              <p className="font-semibold text-sm">
                {stats.data?.last_successful_collection ? formatDate(stats.data.last_successful_collection, lang) : t("never")}
              </p>
            </Card>
          </div>

          <Card className="p-4 space-y-3">
            <h2 className="flex items-center gap-2 font-semibold">
              <Database className="h-4 w-4 text-primary" /> {t("storage_title")}
            </h2>
            <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4 text-sm">
              <p>{t("storage_articles")}: <b>{storage.data ? storage.data.articles.toLocaleString() : "—"}</b></p>
              <p>{t("storage_social")}: <b>{storage.data ? storage.data.social_posts.toLocaleString() : "—"}</b></p>
              <p>{t("storage_media")}: <b>{storage.data ? storage.data.media_assets.toLocaleString() : "—"}</b></p>
              <p>{t("storage_bookmarks")}: <b>{storage.data ? storage.data.bookmarks.toLocaleString() : "—"}</b></p>
            </div>
            <p className="text-xs text-muted-foreground">
              {storage.data?.retention_enabled
                ? `${t("storage_retention")}: ${storage.data.retention_max_age_days} ${t("storage_days")} · ${t("storage_cutoff")}: ${storage.data.retention_cutoff ? formatDate(storage.data.retention_cutoff, lang) : "—"}`
                : t("storage_retentionOff")}
            </p>
          </Card>

          <Card className="p-4 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold">{t("health_sourceStatus")}</h2>
              {Object.entries(statusCounts).map(([status, count]) => (
                <Badge key={status} variant="outline" className={SOURCE_STATUS_CLS[status]} dir="ltr">
                  {status}: {count}
                </Badge>
              ))}
            </div>
            <div className="space-y-2">
              {(sources.data ?? []).map((s) => (
                <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border p-3 text-sm">
                  <div className="min-w-0">
                    <span className="font-medium" dir="auto">{s.name}</span>
                    <span className="ms-2 text-xs text-muted-foreground" dir="ltr">{s.type}</span>
                    <p className="text-xs text-muted-foreground">
                      {s.last_success_at ? `${t("lastSync")}: ${formatDate(s.last_success_at, lang)}` : t("never")}
                      {s.last_checked_at ? ` · ${t("fetchedAt")}: ${timeAgo(s.last_checked_at, lang)}` : ""}
                      {(s.consecutive_failures ?? 0) > 0 ? ` · ×${s.consecutive_failures}` : ""}
                    </p>
                    {s.last_error ? (
                      <p className="text-xs text-destructive truncate max-w-xl" dir="ltr" title={s.last_error}>{s.last_error}</p>
                    ) : (
                      <p className="text-xs text-muted-foreground">{t("health_noError")}</p>
                    )}
                  </div>
                  <Badge variant="outline" className={SOURCE_STATUS_CLS[s.status || "untested"]} dir="ltr">
                    {s.status || "untested"}
                  </Badge>
                </div>
              ))}
              {sources.data && sources.data.length === 0 && (
                <p className="text-sm text-muted-foreground">{t("empty")}</p>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
