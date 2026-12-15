"use client";

import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogIn, LogOut, Play, Plus, Power, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { ApiError, api, setToken, type MonitoringRule, type RuleInput } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
const PLATFORMS = ["x", "reddit", "youtube", "telegram", "meta", "tiktok"];

const splitCsv = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean);
const joinCsv = (a: string[] | undefined) => (a ?? []).join(", ");

interface FormState { name: string; keywords: string; hashtags: string; languages: string; interval: number; platforms: string[] }

export function MonitoringRules() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>({ name: "", keywords: "", hashtags: "", languages: "", interval: 60, platforms: ["x"] });
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [me, setMe] = useState<{ email: string } | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const rules = useQuery({
    queryKey: ["rules"],
    queryFn: api.getRules,
    enabled: !!me,
  });

  useEffect(() => {
    api.me().then((u) => setMe({ email: u.email })).catch(() => setMe(null));
  }, []);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["rules"] });
    void queryClient.invalidateQueries({ queryKey: ["social"] });
    void queryClient.invalidateQueries({ queryKey: ["social-jobs"] });
    void queryClient.invalidateQueries({ queryKey: ["media"] });
  };

  const handleError = (err: unknown) => {
    if (err instanceof ApiError && err.status === 401) {
      setMe(null);
      setNotice({ ok: false, text: t("src_authRequired") });
    } else if (err instanceof ApiError) {
      setNotice({ ok: false, text: err.message });
    } else setNotice({ ok: false, text: String(err) });
  };

  const loginMut = useMutation({
    mutationFn: () => api.login(email, password),
    onSuccess: async () => {
      const u = await api.me();
      setMe({ email: u.email });
      setPassword("");
      setNotice(null);
    },
    onError: handleError,
  });

  const createMut = useMutation({
    mutationFn: (input: RuleInput) => api.createRule(input),
    onSuccess: () => {
      setForm({ name: "", keywords: "", hashtags: "", languages: "", interval: 60, platforms: ["x"] });
      setNotice(null);
      invalidate();
    },
    onError: handleError,
  });

  const toggleMut = useMutation({
    mutationFn: (r: MonitoringRule) => api.updateRule(r.id, { is_enabled: !r.is_enabled }),
    onSuccess: invalidate,
    onError: handleError,
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteRule(id),
    onSuccess: invalidate,
    onError: handleError,
  });

  const runMut = useMutation({
    mutationFn: (id: number) => api.runRule(id),
    onSuccess: (s) => {
      setNotice(s.status === "completed"
        ? { ok: true, text: `${t("mon_run")} ✓ · ${t("src_inserted")} ${s.inserted}` }
        : { ok: false, text: `${t("mon_run")} — ${s.results.map((r) => `${r.platform}: ${r.error ?? r.status}`).join(" · ")}` });
      invalidate();
    },
    onError: handleError,
  });

  const submit = () => {
    createMut.mutate({
      name: form.name,
      keywords: splitCsv(form.keywords),
      hashtags: splitCsv(form.hashtags).map((h) => h.replace(/^#/, "")),
      platforms: form.platforms,
      languages: splitCsv(form.languages).map((l) => l.toLowerCase()),
      interval_minutes: form.interval,
      is_enabled: true,
    });
  };

  const togglePlatform = (p: string) =>
    setForm((f) => ({ ...f, platforms: f.platforms.includes(p) ? f.platforms.filter((x) => x !== p) : [...f.platforms, p] }));

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold">{t("mon_title")}</h2>
        {me ? (
          <div className="flex items-center gap-2 text-sm">
            <span className="text-muted-foreground">{t("src_loggedInAs")} <bdi className="font-medium">{me.email}</bdi></span>
            <Button variant="outline" size="sm" onClick={() => { setToken(null); setMe(null); }}>
              <LogOut className="me-1 h-3.5 w-3.5" />{t("src_logout")}
            </Button>
          </div>
        ) : (
          <Badge variant="outline">{t("src_loginTitle")}</Badge>
        )}
      </div>

      {notice && (
        <Card className={cn("p-3 text-sm", notice.ok ? "border-emerald-500/50 text-emerald-400" : "border-destructive/60 text-destructive")}>
          {notice.text}
        </Card>
      )}

      {!me && (
        <Card className="p-4 space-y-3">
          <p className="text-sm text-muted-foreground">{t("src_loginHint")}</p>
          <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end" onSubmit={(e) => { e.preventDefault(); loginMut.mutate(); }}>
            <div className="space-y-1">
              <label className={labelCls} htmlFor="mon-email">{t("src_email")}</label>
              <input id="mon-email" type="email" required className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)} dir="ltr" />
            </div>
            <div className="space-y-1">
              <label className={labelCls} htmlFor="mon-pass">{t("src_password")}</label>
              <input id="mon-pass" type="password" required className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} dir="ltr" />
            </div>
            <Button type="submit" disabled={loginMut.isPending}><LogIn className="me-1 h-4 w-4" />{t("src_login")}</Button>
          </form>
        </Card>
      )}

      {me && (
        <>
          <Card className="p-4 space-y-3">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <label className={labelCls} htmlFor="rule-name">{t("mon_name")}</label>
                <input id="rule-name" className={inputCls} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} dir="auto" />
              </div>
              <div className="space-y-1">
                <label className={labelCls} htmlFor="rule-interval">{t("mon_interval")}</label>
                <input id="rule-interval" type="number" min={5} max={10080} className={inputCls} value={form.interval} onChange={(e) => setForm({ ...form, interval: Number(e.target.value) })} dir="ltr" />
              </div>
              <div className="space-y-1">
                <label className={labelCls} htmlFor="rule-kw">{t("mon_keywords")}</label>
                <input id="rule-kw" className={inputCls} value={form.keywords} onChange={(e) => setForm({ ...form, keywords: e.target.value })} dir="auto" />
              </div>
              <div className="space-y-1">
                <label className={labelCls} htmlFor="rule-tags">{t("mon_hashtags")}</label>
                <input id="rule-tags" className={inputCls} value={form.hashtags} onChange={(e) => setForm({ ...form, hashtags: e.target.value })} dir="ltr" />
              </div>
              <div className="space-y-1">
                <label className={labelCls} htmlFor="rule-langs">{t("mon_languages")}</label>
                <input id="rule-langs" className={inputCls} value={form.languages} onChange={(e) => setForm({ ...form, languages: e.target.value })} dir="ltr" placeholder="ar, en" />
              </div>
              <div className="space-y-1">
                <span className={labelCls}>{t("mon_platforms")}</span>
                <div className="flex flex-wrap gap-2 pt-1">
                  {PLATFORMS.map((p) => (
                    <label key={p} className="flex items-center gap-1 text-sm">
                      <input type="checkbox" checked={form.platforms.includes(p)} onChange={() => togglePlatform(p)} className="h-4 w-4 accent-primary" />
                      <span dir="ltr">{p}</span>
                    </label>
                  ))}
                </div>
              </div>
            </div>
            <Button onClick={submit} disabled={!form.name.trim() || form.platforms.length === 0 || createMut.isPending}>
              <Plus className="me-1 h-4 w-4" />{t("mon_create")}
            </Button>
          </Card>

          {rules.isPending ? (
            <LoadingState rows={2} />
          ) : rules.isError ? (
            <ErrorState onRetry={() => void rules.refetch()} />
          ) : rules.data.length === 0 ? (
            <EmptyState />
          ) : (
            <div className="space-y-3">
              {rules.data.map((r) => (
                <Card key={r.id} className="p-4 space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold" dir="auto">{r.name}</span>
                    <Badge variant={r.is_enabled ? "accent" : "outline"}>{r.is_enabled ? t("mon_enabled") : t("mon_disabled")}</Badge>
                    {r.platforms.map((p) => <Badge key={p} variant="secondary">{p}</Badge>)}
                    <span className="ms-auto flex gap-1.5">
                      <Button size="sm" disabled={runMut.isPending} onClick={() => runMut.mutate(r.id)}>
                        <Play className="me-1 h-3.5 w-3.5" />{t("mon_run")}
                      </Button>
                      <Button size="sm" variant="outline" onClick={() => toggleMut.mutate(r)} title={r.is_enabled ? t("mon_disabled") : t("mon_enabled")}>
                        <Power className="h-3.5 w-3.5" />
                      </Button>
                      <Button size="sm" variant="outline" className="text-destructive hover:text-destructive" onClick={() => deleteMut.mutate(r.id)} title={t("src_delete")}>
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </span>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    {joinCsv(r.keywords) && <span>{t("mon_keywords")}: {joinCsv(r.keywords)} · </span>}
                    {joinCsv(r.hashtags) && <span>#{joinCsv(r.hashtags).replaceAll(",", " #")} · </span>}
                    {t("mon_interval")}: {r.interval_minutes}
                    {" · "}{t("mon_lastRun")}: {r.last_run_at ? formatDate(r.last_run_at, lang) : t("never")}
                    {r.last_run_status ? ` (${r.last_run_status})` : ""}
                  </p>
                </Card>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
