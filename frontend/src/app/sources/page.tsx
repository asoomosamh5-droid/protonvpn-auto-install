"use client";

import { useEffect, useMemo, useState } from "react";  // Batch 81
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ChevronDown, LogIn, LogOut, Pencil, Play, Plus, Power, Search, Trash2 } from "lucide-react";  // Batch 81

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { ApiError, api, setToken, type Source, type SourceInput } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

interface FormState { name: string; type: string; url: string; language: string; configText: string }

const emptyForm: FormState = { name: "", type: "rss", url: "", language: "", configText: "" };

export default function SourcesPage() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [form, setForm] = useState<FormState>(emptyForm);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [me, setMe] = useState<{ email: string } | null>(null);
  const [collectingId, setCollectingId] = useState<number | null>(null);
  const [query, setQuery] = useState("");  // Batch 81: filter + pagination
  const [typeFilter, setTypeFilter] = useState("all");
  const [visibleCount, setVisibleCount] = useState(40);  // Batch 89: infinite reveal (was page flipping)
  const [stateFilter, setStateFilter] = useState("all");  // Batch 89: operational-state filter
  const [bulkDisabling, setBulkDisabling] = useState(false);  // Batch 90

  const sources = useQuery({ queryKey: ["sources"], queryFn: api.getSources });
  const connectors = useQuery({ queryKey: ["connectors"], queryFn: api.getConnectors });
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });

  // Batch 81: client-side search/type filter. Batch 89: continuous
  // scroll reveal instead of page flipping + operational-state filter
  // so failing sources are one click away.
  const allSources = sources.data ?? [];
  const sourceTypes = useMemo(() => Array.from(new Set(allSources.map((s) => s.type))).sort(), [allSources]);
  const srcState = (s: Source): string =>
    !s.is_active ? "disabled"
    : (s.sync_status === "error" || (s.consecutive_failures ?? 0) >= 3) ? "failed"
    : s.sync_status === "ok" ? ((s.consecutive_failures ?? 0) > 0 || s.error_count > 0 ? "degraded" : "active")
    : "unknown";
  const failedSources = allSources.filter((s) => srcState(s) === "failed");  // Batch 90
  const bulkDisableFailed = async () => {
    if (!failedSources.length || bulkDisabling) return;
    if (!window.confirm(lang === "ar" ? `تعطيل ${failedSources.length} مصدر فاشل؟` : `Disable ${failedSources.length} failed sources?`)) return;
    setBulkDisabling(true);
    let ok = 0;
    for (const s of failedSources) {
      try { await api.updateSource(s.id, { is_active: false }); ok += 1; } catch { /* keep going */ }
    }
    setBulkDisabling(false);
    setNotice({ ok: true, text: `${lang === "ar" ? "تم تعطيل" : "Disabled"} ${ok}/${failedSources.length}` });
    invalidate();
  };
  useEffect(() => { setVisibleCount(40); }, [query, typeFilter, stateFilter]);
  const filtered = allSources.filter((s) =>
    (typeFilter === "all" || s.type === typeFilter) &&
    (stateFilter === "all" || srcState(s) === stateFilter) &&
    (!query.trim() || `${s.name} ${s.url}`.toLowerCase().includes(query.trim().toLowerCase())));
  const visible = filtered.slice(0, visibleCount);

  useEffect(() => {
    api.me().then((u) => setMe({ email: u.email })).catch(() => setMe(null));
  }, []);

  const invalidate = () => {
    void queryClient.invalidateQueries({ queryKey: ["sources"] });
    void queryClient.invalidateQueries({ queryKey: ["stats"] });
    void queryClient.invalidateQueries({ queryKey: ["meta"] });
  };

  const handleError = (err: unknown) => {
    if (err instanceof ApiError && err.status === 401) {
      setMe(null);
      setNotice({ ok: false, text: t("src_authRequired") });
    } else if (err instanceof ApiError) {
      setNotice({ ok: false, text: err.message });
    } else {
      setNotice({ ok: false, text: String(err) });
    }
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

  const saveMut = useMutation({
    mutationFn: (input: SourceInput) =>
      editingId ? api.updateSource(editingId, input) : api.createSource(input),
    onSuccess: () => {
      setForm(emptyForm);
      setEditingId(null);
      setFormOpen(false);
      setNotice(null);
      invalidate();
    },
    onError: handleError,
  });

  const toggleMut = useMutation({
    mutationFn: (s: Source) => api.updateSource(s.id, { is_active: !s.is_active }),
    onSuccess: invalidate,
    onError: handleError,
  });

  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteSource(id),
    onSuccess: invalidate,
    onError: handleError,
  });

  const collectMut = useMutation({
    mutationFn: (id: number) => api.collectSource(id),
    onSuccess: (summary, id) => {
      setCollectingId(null);
      if (summary.status === "completed") {
        setNotice({
          ok: true,
          text: `${t("src_collectOk")}: ${t("src_inserted")} ${summary.inserted} · ${t("src_skipped")} ${summary.skipped}`,
        });
      } else {
        setNotice({ ok: false, text: `${t("src_collectFail")}: ${summary.error ?? ""}` });
      }
      void id;
      invalidate();
    },
    onError: (err) => {
      setCollectingId(null);
      handleError(err);
    },
  });

  const startEdit = (s: Source) => {
    setEditingId(s.id);
    setFormOpen(true);
    setForm({
      name: s.name,
      type: s.type,
      url: s.url,
      language: s.language ?? "",
      configText: s.config ? JSON.stringify(s.config, null, 2) : "",
    });
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const submit = () => {
    let config: Record<string, unknown> | null = null;
    const text = form.configText.trim();
    if (text) {
      try {
        config = JSON.parse(text) as Record<string, unknown>;
      } catch {
        setNotice({ ok: false, text: "JSON ✕" });
        return;
      }
    }
    // RSS convenience: if no config.url, reuse the source URL as feed URL.
    if (form.type === "rss" && config && !config.url) config.url = form.url;
    if (form.type === "rss" && !config) config = { url: form.url };
    // X convenience: extract a query/username from an X (Twitter) page URL so
    // the connector can actually fetch instead of failing with "requires config.query".
    if (form.type === "x") {
      const m = form.url.match(/(?:x\.com|twitter\.com)\/([A-Za-z0-9_]{1,15})(?:\/|$|\?)/);
      config = { ...(config ?? {}), query: m ? `from:${m[1]}` : form.url };
    }
    saveMut.mutate({
      name: form.name,
      type: form.type,
      url: form.url,
      language: form.language || null,
      config,
    });
  };

  const syncBadge = (s: Source) => {
    /* Derived operational state (Part 29): DISABLED > FAILED > DEGRADED > ACTIVE. */
    if (!s.is_active) return <Badge variant="outline">{t("src_stateDisabled")}</Badge>;
    if (s.sync_status === "error" || (s.consecutive_failures ?? 0) >= 3) return <Badge variant="destructive">{t("src_stateFailed")}</Badge>;
    if (s.sync_status === "ok" && ((s.consecutive_failures ?? 0) > 0 || s.error_count > 0)) return <Badge variant="secondary" className="border-warning/60 text-warning">{t("src_stateDegraded")}</Badge>;
    if (s.sync_status === "ok") return <Badge variant="accent">{t("src_stateActive")}</Badge>;
    return <Badge variant="secondary">{t("src_statusUnknown")}</Badge>;
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold tracking-tight">{t("src_title")}</h1>
        {me ? (
          <div className="flex items-center gap-2 text-sm">
            <span className="text-muted-foreground">{t("src_loggedInAs")} <bdi className="font-medium text-foreground">{me.email}</bdi></span>
            <Button variant="outline" size="sm" onClick={() => { setToken(null); setMe(null); }}>
              <LogOut className="h-3.5 w-3.5 me-1" />
              {t("src_logout")}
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
          <div>
            <h2 className="font-semibold">{t("src_loginTitle")}</h2>
            <p className="text-sm text-muted-foreground">{t("src_loginHint")}</p>
          </div>
          <form
            className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end"
            onSubmit={(e) => { e.preventDefault(); loginMut.mutate(); }}
          >
            <div className="space-y-1">
              <label className={labelCls} htmlFor="login-email">{t("src_email")}</label>
              <input id="login-email" type="email" required className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)} dir="ltr" />
            </div>
            <div className="space-y-1">
              <label className={labelCls} htmlFor="login-pass">{t("src_password")}</label>
              <input id="login-pass" type="password" required className={inputCls} value={password} onChange={(e) => setPassword(e.target.value)} dir="ltr" />
            </div>
            <Button type="submit" disabled={loginMut.isPending}>
              <LogIn className="h-4 w-4 me-1" />
              {t("src_login")}
            </Button>
          </form>
        </Card>
      )}

      <Card className="p-4 space-y-3">
        <button
          type="button"
          className="flex w-full items-center gap-2 font-semibold text-start"
          aria-expanded={formOpen}
          onClick={() => setFormOpen((v) => !v)}
        >
          {editingId ? <Pencil className="h-4 w-4" /> : <Plus className="h-4 w-4" />}
          {editingId ? t("src_edit") : t("src_new")}
          <ChevronDown className={`ms-auto h-4 w-4 transition-transform ${formOpen ? "rotate-180" : ""}`} />
        </button>
        {formOpen && (
          <>
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-1">
            <label className={labelCls} htmlFor="src-name">{t("src_name")}</label>
            <input id="src-name" className={inputCls} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} dir="auto" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="src-type">{t("src_type")}</label>
            <select id="src-type" className={inputCls} value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
              {(connectors.data?.connectors ?? ["gdelt", "newsapi", "rss", "x", "reddit", "youtube"]).map((c) => (
                <option key={c} value={c}>{c}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1 sm:col-span-2">
            <label className={labelCls} htmlFor="src-url">{t("src_url")}</label>
            <input id="src-url" className={inputCls} value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} dir="ltr" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="src-lang">{t("src_language")}</label>
            <select id="src-lang" className={inputCls} value={form.language} onChange={(e) => setForm({ ...form, language: e.target.value })}>
              <option value="">—</option>
              {(meta.data?.languages ?? ["ar", "en"]).map((l) => (
                <option key={l} value={l}>{l.toUpperCase()}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1 sm:col-span-2">
            <label className={labelCls} htmlFor="src-config">{t("src_configJson")}</label>
            <textarea
              id="src-config"
              className="w-full rounded-md border border-input bg-background px-3 py-2 text-sm font-mono focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring"
              rows={3}
              value={form.configText}
              onChange={(e) => setForm({ ...form, configText: e.target.value })}
              dir="ltr"
              placeholder={'{"query": "world"}'}
            />
            <p className="text-xs text-muted-foreground">{t("src_configHint")}</p>
          </div>
        </div>
        <div className="flex gap-2">
          <Button onClick={submit} disabled={!form.name || !form.url || saveMut.isPending}>
            {editingId ? t("src_save") : t("src_create")}
          </Button>
          {editingId && (
            <Button variant="outline" onClick={() => { setEditingId(null); setForm(emptyForm); setFormOpen(false); }}>
              {t("src_cancel")}
            </Button>
          )}
        </div>
          </>
        )}
      </Card>

      {sources.isPending ? (
        <LoadingState rows={3} />
      ) : sources.isError ? (
        <ErrorState onRetry={() => void sources.refetch()} />
      ) : sources.data.length === 0 ? (
        <EmptyState />
      ) : (
        <div className="space-y-2">
        <Card className="p-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative min-w-52 flex-1">
              <Search className="absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
              <input className={inputCls + " ps-9"} value={query} onChange={(e) => setQuery(e.target.value)} placeholder={lang === "ar" ? "بحث باسم المصدر أو الرابط…" : "Search by name or URL…"} dir="auto" />
            </div>
            <select className={inputCls + " w-44"} value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} aria-label={lang === "ar" ? "نوع المصدر" : "Source type"}>
              <option value="all">{lang === "ar" ? "كل الأنواع" : "All types"}</option>
              {sourceTypes.map((tp) => <option key={tp} value={tp}>{tp}</option>)}
            </select>
            <select className={inputCls + " w-44"} value={stateFilter} onChange={(e) => setStateFilter(e.target.value)} aria-label={lang === "ar" ? "حالة المصدر" : "Source state"}>
              <option value="all">{lang === "ar" ? "كل الحالات" : "All states"}</option>
              <option value="active">{t("src_stateActive")}</option>
              <option value="failed">{t("src_stateFailed")}</option>
              <option value="degraded">{t("src_stateDegraded")}</option>
              <option value="disabled">{t("src_stateDisabled")}</option>
              <option value="unknown">{t("src_statusUnknown")}</option>
            </select>
            <span className="text-xs text-muted-foreground">{lang === "ar" ? `عرض ${filtered.length} من ${allSources.length}` : `Showing ${filtered.length} of ${allSources.length}`}</span>
            {failedSources.length > 0 && (  // Batch 90: one-click cleanup of the red wall
              <Button variant="outline" size="sm" className="text-destructive hover:text-destructive" disabled={bulkDisabling} onClick={() => void bulkDisableFailed()}>
                {lang === "ar" ? `تعطيل الفاشلة (${failedSources.length})` : `Disable failed (${failedSources.length})`}
              </Button>
            )}
          </div>
        </Card>
          {visible.map((s) => (
            <Card key={s.id} className="p-3">  {/* Batch 81: compact row */}
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold" dir="auto">{s.name}</span>
                <Badge variant="secondary">{s.type}</Badge>
                {syncBadge(s)}
                {s.language && <Badge variant="outline">{s.language.toUpperCase()}</Badge>}
                <span className="ms-auto flex flex-wrap gap-1.5">
                  <Button
                    size="sm"
                    variant="default"
                    disabled={!s.is_active || collectingId === s.id}
                    onClick={() => { setCollectingId(s.id); setNotice(null); collectMut.mutate(s.id); }}
                  >
                    <Play className="h-3.5 w-3.5 me-1" />
                    {collectingId === s.id ? "…" : t("src_collect")}
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => startEdit(s)} title={t("src_edit")}>
                    <Pencil className="h-3.5 w-3.5" />
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => toggleMut.mutate(s)} title={s.is_active ? t("src_deactivate") : t("src_activate")}>
                    <Power className="h-3.5 w-3.5" />
                  </Button>
                  <Button size="sm" variant="outline" className="text-destructive hover:text-destructive" onClick={() => deleteMut.mutate(s.id)} title={t("src_delete")}>
                    <Trash2 className="h-3.5 w-3.5" />
                  </Button>
                </span>
              </div>
              <p className="mt-1 truncate text-xs text-muted-foreground" dir="ltr">{s.url}</p>
              <p className="mt-1 text-xs text-muted-foreground">
                {t("lastSync")}: {s.last_sync_at ? `${formatDate(s.last_sync_at, lang)} (${timeAgo(s.last_sync_at, lang)})` : t("never")}
                {s.error_count > 0 && <> · {t("errors")}: {s.error_count}</>}
              </p>
              {s.last_error && srcState(s) === "failed" && (  // Batch 90: why it fails (403/timeout/DNS…)
                <p className="mt-0.5 truncate text-[11px] text-destructive/70" dir="auto" title={s.last_error}>{s.last_error}</p>
              )}
            </Card>
          ))}
          {filtered.length === 0 && <EmptyState message={lang === "ar" ? "لا توجد مصادر مطابقة للفلتر" : "No sources match the filter"} />}
          <InfiniteSentinel
            hasNext={visibleCount < filtered.length}
            loading={false}
            shown={visible.length}
            total={filtered.length}
            onLoadMore={() => setVisibleCount((v) => v + 40)}
          />
        </div>
      )}
    </div>
  );
}
