"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarClock, Download, FileBarChart, FileText, Pencil, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { LoginGate } from "@/components/feed/login-gate";
import { ApiError, api, getToken, type ReportScheduleItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate } from "@/lib/format";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

function templateTitle(key: string, templates: { key: string; title_ar: string; title_en: string }[], lang: string) {
  const tpl = templates.find((x) => x.key === key);
  if (!tpl) return key;
  return lang === "ar" ? tpl.title_ar : tpl.title_en;
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function ReportsCenter() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [authed, setAuthed] = useState(() => typeof window !== "undefined" && getToken() !== null);
  const [genForm, setGenForm] = useState({ template_key: "daily_brief", days: "7", preset: "7d", title: "" });
  const [schedMode, setSchedMode] = useState<{ editing: ReportScheduleItem | null } | null>(null);
  const [schedForm, setSchedForm] = useState({ name: "", template_key: "daily_brief", frequency: "daily", is_enabled: true });
  const [actionError, setActionError] = useState("");

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["reports"] });
    queryClient.invalidateQueries({ queryKey: ["report-schedules"] });
  };

  const templates = useQuery({ queryKey: ["report-templates"], queryFn: api.getReportTemplates, retry: false });
  const reports = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["reports"],
    queryFn: ({ pageParam = 1 }) => api.getReports(pageParam, 20),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    enabled: authed,
    retry: false,
  });
  const reportItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<number, NonNullable<typeof reports.data>["pages"][number]["items"][number]>();
    for (const p of reports.data?.pages ?? []) for (const it of p.items) if (!seen.has(it.id)) seen.set(it.id, it);
    return [...seen.values()];
  }, [reports.data]);
  const schedules = useQuery({
    queryKey: ["report-schedules"],
    queryFn: api.getReportSchedules,
    enabled: authed,
    retry: false,
  });

  const generate = useMutation({
    mutationFn: () =>
      api.generateReport({
        template_key: genForm.template_key,
        title: genForm.title.trim() || undefined,
        filters: genForm.preset.endsWith("h")
          ? { hours: Number(genForm.preset.slice(0, -1)) || 24 }
          : { days: Number(genForm.preset.slice(0, -1)) || 7 },
      }),
    onSuccess: () => { invalidate(); },  // Batch 89: infinite query resets via key
    onError: (e) => setActionError(e instanceof ApiError ? e.message : String(e)),
  });

  const saveSchedule = useMutation({
    mutationFn: () =>
      schedMode && schedMode.editing
        ? api.updateReportSchedule(schedMode.editing.id, { name: schedForm.name.trim(), template_key: schedForm.template_key, frequency: schedForm.frequency, is_enabled: schedForm.is_enabled })
        : api.createReportSchedule({ name: schedForm.name.trim(), template_key: schedForm.template_key, frequency: schedForm.frequency, is_enabled: schedForm.is_enabled }),
    onSuccess: () => { invalidate(); setSchedMode(null); },
    onError: (e) => setActionError(e instanceof ApiError ? e.message : String(e)),
  });
  const deleteSchedule = useMutation({
    mutationFn: (id: number) => api.deleteReportSchedule(id),
    onSuccess: invalidate,
    onError: (e) => setActionError(e instanceof ApiError ? e.message : String(e)),
  });

  const exportMut = useMutation({
    mutationFn: async ({ id, format, title }: { id: number; format: "pdf" | "csv" | "xlsx"; title: string }) => {
      const blob = await api.exportReport(id, format);
      downloadBlob(blob, `${title.replace(/[^\w\- ]+/g, "").trim().replace(/\s+/g, "_") || `report-${id}`}.${format}`);
    },
    onError: (e) => setActionError(e instanceof ApiError ? e.message : String(e)),
  });

  if (!authed) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold">{t("rep_title")}</h1>
        <LoginGate onAuthed={() => setAuthed(true)} />
      </div>
    );
  }

  const freqLabel = (f: string) => (f === "weekly" ? t("rep_weekly") : f === "monthly" ? t("rep_monthly") : t("rep_daily"));
  const tplList = templates.data?.templates ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">{t("rep_title")}</h1>
        <p className="text-sm text-muted-foreground mt-1">{t("rep_subtitle")}</p>
      </div>

      {actionError && <p className="text-sm text-destructive">{actionError}</p>}

      <Card className="p-4 space-y-3">
        <h2 className="font-semibold flex items-center gap-2"><FileBarChart className="h-5 w-5" />{t("rep_generate")}</h2>
        <form className="grid gap-3 sm:grid-cols-3 items-end" onSubmit={(e) => { e.preventDefault(); generate.mutate(); }}>
          <label className="space-y-1"><span className={labelCls}>{t("rep_templates")}</span>
            <select className={inputCls} value={genForm.template_key} onChange={(e) => setGenForm((f) => ({ ...f, template_key: e.target.value }))}>
              {tplList.map((tpl) => <option key={tpl.key} value={tpl.key}>{lang === "ar" ? tpl.title_ar : tpl.title_en}</option>)}
            </select></label>
          <label className="space-y-1"><span className={labelCls}>{t("title")}</span>
            <input className={inputCls} value={genForm.title} onChange={(e) => setGenForm((f) => ({ ...f, title: e.target.value }))} dir="auto" /></label>
          <label className="space-y-1"><span className={labelCls}>{t("rep_preset")}</span>
            <select className={inputCls} value={genForm.preset} onChange={(e) => setGenForm((f) => ({ ...f, preset: e.target.value }))} dir="ltr">
              <option value="1h">{t("rep_p_1h")}</option>
              <option value="6h">{t("rep_p_6h")}</option>
              <option value="24h">{t("rep_p_24h")}</option>
              <option value="7d">{t("rep_p_7d")}</option>
              <option value="30d">{t("rep_p_30d")}</option>
              <option value="90d">{t("rep_p_90d")}</option>
            </select></label>
          <Button type="submit" disabled={generate.isPending}>{t("rep_generate")}</Button>
        </form>
      </Card>

      <div>
        <h2 className="text-lg font-semibold mb-2">{t("rep_myReports")}</h2>
        {reports.isLoading ? <LoadingState rows={3} /> : reports.isError ? <ErrorState onRetry={() => reports.refetch()} /> : reportItems.length === 0 ? (
          <EmptyState message={t("ai_noReports")} />
        ) : (
          <>
            <div className="space-y-2">
              {reportItems.map((r) => (
                <Card key={r.id} className="p-3.5 flex flex-wrap items-center gap-2">
                  <FileText className="h-4 w-4 text-muted-foreground" />
                  <span className="font-medium" dir="auto">{r.title}</span>
                  <Badge variant="outline">{templateTitle(r.template_key, tplList, lang)}</Badge>
                  <Badge variant={r.status === "completed" ? "default" : r.status === "failed" ? "destructive" : "secondary"} dir="ltr">{r.status}</Badge>
                  <span className="text-xs text-muted-foreground">
                    {r.period_start && r.period_end ? `${t("rep_period")}: ${formatDate(r.period_start, lang)} – ${formatDate(r.period_end, lang)}` : ""}{" "}
                    {r.generated_at ? `· ${t("rep_generatedAt")}: ${formatDate(r.generated_at, lang)}` : ""}
                  </span>
                  {r.status === "completed" && (
                    <span className="ms-auto flex gap-1">
                      <Button size="sm" variant="outline" disabled={exportMut.isPending} onClick={() => exportMut.mutate({ id: r.id, format: "pdf", title: r.title })}>
                        <Download className="me-1 h-3.5 w-3.5" />{t("rep_exportPdf")}
                      </Button>
                      <Button size="sm" variant="outline" disabled={exportMut.isPending} onClick={() => exportMut.mutate({ id: r.id, format: "csv", title: r.title })}>
                        <Download className="me-1 h-3.5 w-3.5" />{t("rep_exportCsv")}
                      </Button>
                      <Button size="sm" variant="outline" disabled={exportMut.isPending} onClick={() => exportMut.mutate({ id: r.id, format: "xlsx", title: r.title })}>
                        <Download className="me-1 h-3.5 w-3.5" />{t("rep_exportXlsx")}
                      </Button>
                    </span>
                  )}
                </Card>
              ))}
            </div>
            <InfiniteSentinel hasNext={!!reports.hasNextPage} loading={reports.isFetchingNextPage} shown={reportItems.length} total={reports.data?.pages[0]?.total ?? 0} onLoadMore={() => void reports.fetchNextPage()} />
          </>
        )}
      </div>

      <div>
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <h2 className="text-lg font-semibold flex items-center gap-2"><CalendarClock className="h-5 w-5" />{t("rep_schedules")}</h2>
          <Button size="sm" className="ms-auto" onClick={() => { setSchedForm({ name: "", template_key: "daily_brief", frequency: "daily", is_enabled: true }); setSchedMode({ editing: null }); }}>
            {t("alert_newRule")}
          </Button>
        </div>

        {schedMode !== null && (
          <Card className="p-4 mb-3">
            <form className="grid gap-3 sm:grid-cols-4 items-end" onSubmit={(e) => { e.preventDefault(); saveSchedule.mutate(); }}>
              <label className="space-y-1"><span className={labelCls}>{t("alert_name")}</span>
                <input className={inputCls} required value={schedForm.name} onChange={(e) => setSchedForm((f) => ({ ...f, name: e.target.value }))} dir="auto" /></label>
              <label className="space-y-1"><span className={labelCls}>{t("rep_templates")}</span>
                <select className={inputCls} value={schedForm.template_key} onChange={(e) => setSchedForm((f) => ({ ...f, template_key: e.target.value }))}>
                  {tplList.map((tpl) => <option key={tpl.key} value={tpl.key}>{lang === "ar" ? tpl.title_ar : tpl.title_en}</option>)}
                </select></label>
              <label className="space-y-1"><span className={labelCls}>{t("rep_frequency")}</span>
                <select className={inputCls} value={schedForm.frequency} onChange={(e) => setSchedForm((f) => ({ ...f, frequency: e.target.value }))} dir="ltr">
                  <option value="daily">{t("rep_daily")}</option>
                  <option value="weekly">{t("rep_weekly")}</option>
                  <option value="monthly">{t("rep_monthly")}</option>
                </select></label>
              <span className="flex gap-1">
                <Button type="submit" size="sm" disabled={saveSchedule.isPending}>{t("save")}</Button>
                <Button type="button" size="sm" variant="outline" onClick={() => setSchedMode(null)}>{t("cancel")}</Button>
              </span>
              <label className="flex items-center gap-2 text-sm sm:col-span-4">
                <input type="checkbox" checked={schedForm.is_enabled} onChange={(e) => setSchedForm((f) => ({ ...f, is_enabled: e.target.checked }))} />
                {t("isActive")}
              </label>
            </form>
          </Card>
        )}

        {schedules.isLoading ? <LoadingState rows={2} /> : schedules.isError ? <ErrorState onRetry={() => schedules.refetch()} /> : (schedules.data ?? []).length === 0 ? (
          <EmptyState message={t("ai_noReports")} />
        ) : (
          <div className="space-y-2">
            {(schedules.data ?? []).map((s) => (
              <Card key={s.id} className="p-3.5 flex flex-wrap items-center gap-2">
                <span className="font-medium" dir="auto">{s.name}</span>
                <Badge variant="outline">{templateTitle(s.template_key, tplList, lang)}</Badge>
                <Badge variant="secondary">{freqLabel(s.frequency)}</Badge>
                <Badge variant={s.is_enabled ? "default" : "secondary"}>{s.is_enabled ? "on" : "off"}</Badge>
                <span className="text-xs text-muted-foreground">
                  {s.next_run_at ? `${t("rep_nextRun")}: ${formatDate(s.next_run_at, lang)}` : ""}{" "}
                  {s.last_run_at ? `· ${t("rep_lastRun")}: ${formatDate(s.last_run_at, lang)}` : ""}
                  {s.last_status ? ` (${s.last_status})` : ""}
                </span>
                {s.last_execution && (
                  <Badge variant="outline" dir="ltr">{s.last_execution.status}{s.last_execution.report_id ? ` #${s.last_execution.report_id}` : ""}</Badge>
                )}
                <span className="ms-auto flex gap-1">
                  <Button size="sm" variant="ghost" onClick={() => { setSchedForm({ name: s.name, template_key: s.template_key, frequency: s.frequency, is_enabled: s.is_enabled }); setSchedMode({ editing: s }); }} aria-label={t("edit")}><Pencil className="h-4 w-4" /></Button>
                  <Button size="sm" variant="ghost" disabled={deleteSchedule.isPending} onClick={() => deleteSchedule.mutate(s.id)} aria-label={t("delete")}><Trash2 className="h-4 w-4" /></Button>
                </span>
                {s.last_error && <p className="w-full text-xs text-destructive" dir="ltr">{s.last_error}</p>}
              </Card>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
