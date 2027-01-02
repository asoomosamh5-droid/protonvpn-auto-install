"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { BellRing, CheckCheck, Eye, Pencil, Plus, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { LoginGate } from "@/components/feed/login-gate";
import { ApiError, api, getToken, type AlertRuleItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate } from "@/lib/format";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
const splitCsv = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
const emptyForm = { name: "", keywords: "", hashtags: "", cities: "", entities: "", minConfidence: "", breakingOnly: false, threatEscalation: false, sourceFailure: false };

function RuleForm({ initial, onDone }: { initial: AlertRuleItem | null; onDone: () => void }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [form, setForm] = useState(() =>
    initial
      ? {
          name: initial.name,
          keywords: initial.keywords.join(", "),
          hashtags: initial.hashtags.join(", "),
          cities: initial.cities.join(", "),
          entities: initial.entity_names.join(", "),
          minConfidence: initial.min_confidence != null ? String(initial.min_confidence) : "",
          breakingOnly: initial.breaking_only,
          threatEscalation: (initial.channels ?? []).includes("threat_escalation"),
          sourceFailure: (initial.channels ?? []).includes("source_failure"),
        }
      : emptyForm,
  );
  const [error, setError] = useState("");
  const payload = () => ({
    name: form.name.trim(),
    keywords: splitCsv(form.keywords),
    hashtags: splitCsv(form.hashtags),
    cities: splitCsv(form.cities),
    entity_names: splitCsv(form.entities),
    min_confidence: form.minConfidence === "" ? null : Math.min(1, Math.max(0, Number(form.minConfidence))),
    breaking_only: form.breakingOnly,
    channels: ["in_app", ...(form.threatEscalation ? ["threat_escalation"] : []), ...(form.sourceFailure ? ["source_failure"] : [])],
  });
  const mut = useMutation({
    mutationFn: () => (initial ? api.updateAlertRule(initial.id, payload()) : api.createAlertRule(payload())),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["alert-rules"] }); onDone(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });
  const set = (k: keyof typeof form) => (v: string | boolean) => setForm((f) => ({ ...f, [k]: v }));
  return (
    <form
      className="grid gap-3 sm:grid-cols-2"
      onSubmit={(e) => { e.preventDefault(); mut.mutate(); }}
    >
      <label className="space-y-1 sm:col-span-2"><span className={labelCls}>{t("alert_name")}</span>
        <input className={inputCls} value={form.name} onChange={(e) => set("name")(e.target.value)} required dir="auto" /></label>
      <label className="space-y-1"><span className={labelCls}>{t("alert_keywords")}</span>
        <input className={inputCls} value={form.keywords} onChange={(e) => set("keywords")(e.target.value)} dir="auto" /></label>
      <label className="space-y-1"><span className={labelCls}>{t("alert_hashtags")}</span>
        <input className={inputCls} value={form.hashtags} onChange={(e) => set("hashtags")(e.target.value)} dir="ltr" /></label>
      <label className="space-y-1"><span className={labelCls}>{t("alert_cities")}</span>
        <input className={inputCls} value={form.cities} onChange={(e) => set("cities")(e.target.value)} dir="auto" /></label>
      <label className="space-y-1"><span className={labelCls}>{t("alert_entities")}</span>
        <input className={inputCls} value={form.entities} onChange={(e) => set("entities")(e.target.value)} dir="auto" /></label>
      <label className="space-y-1"><span className={labelCls}>{t("alert_minConfidence")}</span>
        <input className={inputCls} type="number" min="0" max="1" step="0.05" value={form.minConfidence} onChange={(e) => set("minConfidence")(e.target.value)} dir="ltr" /></label>
      <label className="flex items-center gap-2 pt-6 text-sm">
        <input type="checkbox" checked={form.breakingOnly} onChange={(e) => set("breakingOnly")(e.target.checked)} />
        {t("alert_breakingOnly")}
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.threatEscalation} onChange={(e) => set("threatEscalation")(e.target.checked)} />
        {t("alert_threatEscalation")}
      </label>
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={form.sourceFailure} onChange={(e) => set("sourceFailure")(e.target.checked)} />
        {t("alert_sourceFailure")}
      </label>
      {error && <p className="text-sm text-destructive sm:col-span-2">{error}</p>}
      <div className="sm:col-span-2 flex gap-2">
        <Button type="submit" disabled={mut.isPending}><BellRing className="me-1 h-4 w-4" />{initial ? t("save") : t("alert_create")}</Button>
        <Button type="button" variant="outline" onClick={onDone}>{t("cancel")}</Button>
      </div>
    </form>
  );
}

export function AlertsCenter() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [authed, setAuthed] = useState(() => typeof window !== "undefined" && getToken() !== null);
  const [editing, setEditing] = useState<AlertRuleItem | null | "new">(null);

  const rules = useQuery({
    queryKey: ["alert-rules"],
    queryFn: api.getAlertRules,
    enabled: authed,
    retry: false,
  });
  const history = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["alert-history"],
    queryFn: ({ pageParam = 1 }) => api.getAlerts(pageParam, 20),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    enabled: authed,
    retry: false,
  });
  const historyItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<number, NonNullable<typeof history.data>["pages"][number]["items"][number]>();
    for (const p of history.data?.pages ?? []) for (const it of p.items) if (!seen.has(it.id)) seen.set(it.id, it);
    return [...seen.values()];
  }, [history.data]);

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["alert-history"] });
    queryClient.invalidateQueries({ queryKey: ["alert-rules"] });
    queryClient.invalidateQueries({ queryKey: ["notif-unread"] });
  };
  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteAlertRule(id),
    onSuccess: invalidate,
  });
  const readMut = useMutation({ mutationFn: api.readAlert, onSuccess: invalidate });
  const readAllMut = useMutation({ mutationFn: api.readAllAlerts, onSuccess: invalidate });
  const archiveMut = useMutation({ mutationFn: api.archiveAlert, onSuccess: invalidate });

  if (!authed) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold">{t("alert_title")}</h1>
        <LoginGate onAuthed={() => setAuthed(true)} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div>
          <h1 className="text-2xl font-bold">{t("alert_title")}</h1>
          <p className="text-sm text-muted-foreground mt-1">{t("alert_history")}</p>
        </div>
        <Button className="ms-auto" onClick={() => setEditing("new")}><Plus className="me-1 h-4 w-4" />{t("alert_newRule")}</Button>
      </div>

      {editing !== null && (
        <Card className="p-4">
          <RuleForm initial={editing === "new" ? null : editing} onDone={() => setEditing(null)} />
        </Card>
      )}

      {rules.isLoading ? <LoadingState rows={3} /> : rules.isError ? <ErrorState onRetry={() => rules.refetch()} /> : (rules.data ?? []).length === 0 ? (
        <EmptyState message={t("alert_noRules")} />
      ) : (
        <div className="space-y-2">
          {(rules.data ?? []).map((r) => (
            <Card key={r.id} className="p-4 flex flex-wrap items-center gap-2">
              <span className="font-medium" dir="auto">{r.name}</span>
              <Badge variant={r.is_enabled ? "default" : "secondary"}>{r.is_enabled ? "on" : "off"}</Badge>
              {r.keywords.map((k) => <Badge key={k} variant="outline" dir="auto">{k}</Badge>)}
              {r.hashtags.map((k) => <Badge key={k} variant="outline" dir="ltr">{k}</Badge>)}
              {r.entity_names.map((k) => <Badge key={k} variant="outline" dir="auto">{k}</Badge>)}
              {r.min_confidence != null && <Badge variant="outline">{t("alert_minConfidence")}: {r.min_confidence}</Badge>}
              {r.breaking_only && <Badge className="bg-red-500/20 text-red-300 border-red-500/40" variant="outline">{t("alert_breakingOnly")}</Badge>}
              {(r.channels ?? []).includes("threat_escalation") && <Badge className="bg-orange-500/20 text-orange-300 border-orange-500/40" variant="outline">{t("alert_threatEscalation")}</Badge>}
              {(r.channels ?? []).includes("source_failure") && <Badge className="bg-amber-500/20 text-amber-300 border-amber-500/40" variant="outline">{t("alert_sourceFailure")}</Badge>}
              <span className="text-xs text-muted-foreground">
                {r.last_evaluated_at ? `${t("rep_lastRun")}: ${formatDate(r.last_evaluated_at, lang)}` : ""}
              </span>
              <span className="ms-auto flex gap-1">
                <Button size="sm" variant="ghost" onClick={() => setEditing(r)} aria-label={t("edit")}><Pencil className="h-4 w-4" /></Button>
                <Button size="sm" variant="ghost" disabled={deleteMut.isPending} onClick={() => deleteMut.mutate(r.id)} aria-label={t("delete")}><Trash2 className="h-4 w-4" /></Button>
              </span>
            </Card>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-semibold flex items-center gap-2"><BellRing className="h-5 w-5" />{t("alert_history")}</h2>
        <Button size="sm" variant="outline" className="ms-auto" disabled={readAllMut.isPending || !historyItems.some((m) => !m.is_read)} onClick={() => readAllMut.mutate()}>
          <CheckCheck className="me-1 h-4 w-4" />{t("notif_readAll")}
        </Button>
      </div>
      {history.isLoading ? <LoadingState rows={3} /> : history.isError ? <ErrorState onRetry={() => history.refetch()} /> : historyItems.length === 0 ? (
        <EmptyState message={t("ai_noAlerts")} />
      ) : (
        <>
          <div className="space-y-2">
            {historyItems.map((m) => (
              <Card key={m.id} className={`p-3.5 flex flex-wrap items-center gap-2 ${m.is_read ? "opacity-70" : "border-primary/40"}`}>
                <Badge variant="outline" dir="ltr">{m.record_type}#{m.record_id}</Badge>
                {m.rule_name && <span className="text-sm font-medium" dir="auto">{m.rule_name}</span>}
                <span className="text-sm text-muted-foreground" dir="auto">{m.match_reason}</span>
                <span className="text-xs text-muted-foreground">{formatDate(m.created_at, lang)}</span>
                <span className="ms-auto flex gap-1">
                  {!m.is_read && (
                    <Button size="sm" variant="ghost" disabled={readMut.isPending} onClick={() => readMut.mutate(m.id)} aria-label={t("notif_unread")}><Eye className="h-4 w-4" /></Button>
                  )}
                  <Button size="sm" variant="ghost" disabled={archiveMut.isPending} onClick={() => archiveMut.mutate(m.id)}>{t("notif_archive")}</Button>
                </span>
              </Card>
            ))}
          </div>
          <InfiniteSentinel hasNext={!!history.hasNextPage} loading={history.isFetchingNextPage} shown={historyItems.length} total={history.data?.pages[0]?.total ?? 0} onLoadMore={() => void history.fetchNextPage()} />
        </>
      )}
    </div>
  );
}
