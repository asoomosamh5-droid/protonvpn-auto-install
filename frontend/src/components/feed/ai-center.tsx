"use client";

import { useEffect, useRef, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, Check, Copy, ExternalLink, LogIn, Play, Search, Send, User, X } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { ApiError, api, getToken, type ClaimItem, type EntityBrief, type EventBrief } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, useDebounced } from "@/lib/format";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
const CLAIM_STATUSES = ["REPORTED", "CORROBORATED", "CONFLICTING_REPORTS", "UNVERIFIED", "INSUFFICIENT_INFORMATION"];
const claimVariant = (s: string): "default" | "outline" | "destructive" | "secondary" =>
  s === "CORROBORATED" ? "default" : s === "CONFLICTING_REPORTS" ? "destructive" : s === "UNVERIFIED" ? "secondary" : "outline";

/* Localized processing-job labels (Part 30 QA: no raw English slugs). */
const AI_JOB_KEY: Record<string, DictKey> = {
  entity_extraction: "ai_job_entity_extraction",
  entity_resolution: "ai_job_entity_resolution",
  event_clustering: "ai_job_event_clustering",
  summarization: "ai_job_summarization",
  claim_extraction: "ai_job_claim_extraction",
  full_analysis: "ai_job_full_analysis",
};

function JsonView({ data }: { data: unknown }) {
  return (
    <pre className="max-h-96 overflow-auto rounded-md bg-muted/60 p-3 text-xs whitespace-pre-wrap" dir="auto">
      {JSON.stringify(data, null, 2)}
    </pre>
  );
}

export function AiCenter() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [authed, setAuthed] = useState(() => getToken() !== null);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [actionMsg, setActionMsg] = useState("");

  const status = useQuery({ queryKey: ["ai-status"], queryFn: () => api.getAiStatus(true), retry: false });
  const stats = useQuery({ queryKey: ["ai-stats"], queryFn: api.getAiStats, retry: false });
  const jobs = useQuery({ queryKey: ["ai-jobs"], queryFn: () => api.getAiJobs(15), enabled: authed, retry: false });
  const summaries = useQuery({ queryKey: ["ai-summaries"], queryFn: () => api.getAiSummaries(1, 10), retry: false });
  const claims = useQuery({ queryKey: ["ai-claims"], queryFn: () => api.getAiClaims(1, 20), retry: false });

  const loginMut = useMutation({
    mutationFn: () => api.login(email, password),
    onSuccess: () => { setAuthed(true); queryClient.invalidateQueries(); },
    onError: (e) => setActionMsg(e instanceof ApiError ? e.message : String(e)),
  });

  const processMut = useMutation({
    mutationFn: (job_type: string) => api.processAi({ job_type }),
    onSuccess: (r) => {
      setActionMsg(`${r.job_type} #${r.id} — ${r.note ?? r.status}`);
      queryClient.invalidateQueries({ queryKey: ["ai-jobs"] });
      queryClient.invalidateQueries({ queryKey: ["ai-stats"] });
    },
    onError: (e) => setActionMsg(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e)),
  });

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold flex items-center gap-2"><Bot className="h-6 w-6 text-primary" />{t("ai_title")}</h1>
        <p className="text-sm text-muted-foreground mt-1">{t("ai_subtitle")}</p>
      </div>

      {status.isLoading ? <LoadingState rows={2} /> : status.isError || !status.data ? (
        <ErrorState onRetry={() => status.refetch()} />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">{t("ai_provider")}</p>
            <p className="font-semibold" dir="ltr">{status.data.active_provider ?? "—"}</p>
            <Badge variant={status.data.configured ? "default" : "destructive"}>
              {status.data.configured ? t("ai_configured") : t("ai_notConfigured")}
            </Badge>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">{t("ai_model")}</p>
            <p className="font-semibold break-all" dir="auto">{status.data.active_model ?? t("ai_notConfigured")}</p>
            <p className="text-xs text-muted-foreground">
              {status.data.providers.map((p) => `${p.name}: ${p.model ?? "—"} (${p.healthy === null ? "?" : p.healthy ? t("ai_healthy") : t("ai_unhealthy")})`).join(" · ")}
            </p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">{t("ai_search")}</p>
            <Badge variant={status.data.semantic_search.available ? "default" : "outline"}>
              {status.data.semantic_search.available ? t("ai_semanticStateOn") : t("ai_semanticStateOff")}
            </Badge>
            <p className="text-xs text-muted-foreground">{status.data.semantic_search.reason}</p>
          </Card>
          <Card className="p-4 space-y-1">
            <p className="text-xs text-muted-foreground">{t("ai_jobs")}</p>
            {stats.data ? (
              <p className="text-sm">
                {t("ai_pending")}: {formatNumber(stats.data.ai_jobs.pending, lang)} · {t("ai_running")}: {formatNumber(stats.data.ai_jobs.running, lang)} · {t("ai_completed")}: {formatNumber(stats.data.ai_jobs.completed, lang)} · {t("ai_failed")}: {formatNumber(stats.data.ai_jobs.failed, lang)}
              </p>
            ) : <p className="text-sm text-muted-foreground">—</p>}
            <p className="text-xs text-muted-foreground">batch={status.data.job_batch_size} · concurrency={status.data.worker_concurrency} · max_attempts={status.data.max_attempts}</p>
          </Card>
        </div>
      )}

      {stats.data && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {[
            [t("ai_entities"), stats.data.entities_total],
            [t("ai_events"), stats.data.events_total],
            [t("ai_articlesProcessed"), `${stats.data.articles_processed}/${stats.data.articles_total}`],
            [t("ai_summaries"), stats.data.summaries_total],
            [t("ai_claims"), stats.data.claims_total],
          ].map(([label, val]) => (
            <Card key={label as string} className="p-4">
              <p className="text-xs text-muted-foreground">{label}</p>
              <p className="text-xl font-bold">{typeof val === "number" ? formatNumber(val, lang) : val}</p>
            </Card>
          ))}
        </div>
      )}

      {!authed ? (
        <Card className="p-5 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="outline">{t("src_loginTitle")}</Badge>
            <p className="text-sm text-muted-foreground">{t("src_loginHint")}</p>
          </div>
          <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end" onSubmit={(e) => { e.preventDefault(); loginMut.mutate(); }}>
            <label className="space-y-1"><span className={labelCls}>{t("src_email")}</span>
              <input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required dir="ltr" /></label>
            <label className="space-y-1"><span className={labelCls}>{t("src_password")}</span>
              <input className={inputCls} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required dir="ltr" /></label>
            <Button type="submit" disabled={loginMut.isPending}><LogIn className="me-1 h-4 w-4" />{t("src_login")}</Button>
          </form>
          {actionMsg && <p className="text-sm text-destructive">{actionMsg}</p>}
        </Card>
      ) : (
        <Card className="p-5 space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{t("ai_process")}</h2>
          </div>
          <div className="flex flex-wrap gap-2">
            {(["entity_extraction", "entity_resolution", "event_clustering", "summarization", "claim_extraction", "full_analysis"] as const).map((jt) => (
              <Button key={jt} size="sm" variant="secondary" disabled={processMut.isPending} onClick={() => processMut.mutate(jt)}>
                <Play className="me-1 h-3.5 w-3.5" />{t(AI_JOB_KEY[jt])}
              </Button>
            ))}
          </div>
          {actionMsg && <p className="text-sm text-muted-foreground" dir="auto">{actionMsg}</p>}
          {jobs.data && jobs.data.jobs.length > 0 && (
            <div className="space-y-1.5">
              <h3 className="text-sm font-medium">{t("ai_jobs")}</h3>
              {jobs.data.jobs.map((j) => (
                <div key={j.id} className="flex flex-wrap items-center gap-2 text-xs border rounded-md px-2.5 py-1.5">
                  <span className="font-mono" dir="ltr">{j.job_type}</span>
                  <Badge variant={j.status === "completed" ? "default" : j.status === "failed" ? "destructive" : "outline"}>{j.status}</Badge>
                  <span className="text-muted-foreground">{j.provider ?? "—"}/{j.model ?? "—"} · x{j.attempts}</span>
                  {j.error_message && <span className="text-destructive" dir="auto">{j.error_message}</span>}
                  <span className="ms-auto text-muted-foreground">{j.created_at ? formatDate(j.created_at, lang) : ""}</span>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}

      <EntitiesSection authed={authed} />
      <EventsSection authed={authed} />

      <section className="space-y-3">
        <h2 className="text-lg font-bold">{t("ai_summaries")}</h2>
        <p className="text-xs text-muted-foreground">{t("ai_summaryScopeNote")}</p>
        {summaries.isLoading ? <LoadingState rows={2} /> : summaries.isError ? <ErrorState onRetry={() => summaries.refetch()} />
          : !summaries.data?.items.length ? <EmptyState />
          : summaries.data.items.map(({ summary, article_title, article_url }) => (
            <Card key={summary.id} className="p-4 space-y-2">
              <a href={article_url} target="_blank" rel="noopener noreferrer" className="font-medium hover:underline inline-flex items-center gap-1" dir="auto">
                {article_title} <ExternalLink className="h-3.5 w-3.5 shrink-0" />
              </a>
              {summary.short_summary && <p className="text-sm" dir="auto">{summary.short_summary}</p>}
              {!!summary.key_points?.length && (
                <ul className="list-disc ps-5 text-sm text-muted-foreground space-y-0.5" dir="auto">
                  {summary.key_points.slice(0, 5).map((k, i) => <li key={i}>{String(k)}</li>)}
                </ul>
              )}
              <p className="text-xs text-muted-foreground" dir="ltr">{summary.provider ?? "—"} / {summary.model ?? "—"} · {summary.generated_at ? formatDate(summary.generated_at, lang) : ""}</p>
            </Card>
          ))}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">{t("ai_claims")}</h2>
        {claims.isLoading ? <LoadingState rows={2} /> : claims.isError ? <ErrorState onRetry={() => claims.refetch()} />
          : !claims.data?.items.length ? <EmptyState />
          : claims.data.items.map((c: ClaimItem) => (
            <Card key={c.id} className="p-4 space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={claimVariant(c.status)}>{c.status}</Badge>
                <span className="text-xs text-muted-foreground" dir="ltr">{c.provider ?? "—"} / {c.model ?? "—"} · {formatDate(c.extracted_at, lang)}</span>
              </div>
              <p className="text-sm" dir="auto">{c.claim_text}</p>
              {c.evidence && <JsonView data={c.evidence} />}
            </Card>
          ))}
      </section>

      <ChatSection authed={authed} />
      <SearchSection />
    </div>
  );
}

function EntitiesSection({ authed }: { authed: boolean }) {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [selected, setSelected] = useState<EntityBrief | null>(null);
  const [mergeInto, setMergeInto] = useState("");
  const [msg, setMsg] = useState("");
  const debouncedQ = useDebounced(q, 400);
  const list = useQuery({
    queryKey: ["entities", debouncedQ, type],
    queryFn: () => api.getEntities({ q: debouncedQ || undefined, type: type || undefined, size: 25 }),
    retry: false,
  });
  const detail = useQuery({ queryKey: ["entity-detail", selected?.id], queryFn: () => api.getEntityDetail(selected!.id), enabled: !!selected, retry: false });
  const mergeMut = useMutation({
    mutationFn: () => api.mergeEntity(selected!.id, Number(mergeInto)),
    onSuccess: () => { setMsg("merged"); setSelected(null); queryClient.invalidateQueries({ queryKey: ["entities"] }); queryClient.invalidateQueries({ queryKey: ["ai-stats"] }); },
    onError: (e) => setMsg(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e)),
  });

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold">{t("ai_entities")}</h2>
      <div className="grid gap-3 sm:grid-cols-[1fr_200px]">
        <input className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchPlaceholder")} />
        <select className={inputCls} value={type} onChange={(e) => setType(e.target.value)} dir="ltr">
          <option value="">{t("all")}</option>
          {["PERSON", "ORGANIZATION", "COUNTRY", "CITY", "LOCATION", "GOVERNMENT", "MILITARY_ORGANIZATION", "POLITICAL_PARTY", "COMPANY", "MEDIA_ORGANIZATION", "EVENT", "OTHER"].map((x) => <option key={x}>{x}</option>)}
        </select>
      </div>
      {list.isLoading ? <LoadingState rows={2} /> : list.isError ? <ErrorState onRetry={() => list.refetch()} />
        : !list.data?.items.length ? <EmptyState />
        : (
          <div className="flex flex-wrap gap-2">
            {list.data.items.map((e) => (
              <button key={e.id} onClick={() => setSelected(e)} className={cn("rounded-md border px-3 py-1.5 text-sm hover:bg-accent", selected?.id === e.id && "bg-primary/15 font-semibold")}>
                <span dir="auto">{e.value}</span>{" "}
                <Badge variant="outline">{e.entity_type}</Badge>{" "}
                <span className="text-xs text-muted-foreground">{formatNumber(e.article_count + e.social_post_count, lang)}</span>
              </button>
            ))}
          </div>
        )}
      {selected && (
        <Card className="p-4 space-y-3">
          <h3 className="font-semibold">{t("ai_entityProfile")}: <span dir="auto">{selected.value}</span></h3>
          {detail.isLoading ? <LoadingState rows={1} /> : detail.data ? <JsonView data={detail.data} /> : null}
          {authed && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="space-y-1"><span className={labelCls}>merge into ID</span>
                <input className={inputCls} value={mergeInto} onChange={(e) => setMergeInto(e.target.value)} inputMode="numeric" dir="ltr" /></label>
              <Button size="sm" variant="outline" disabled={!mergeInto || mergeMut.isPending} onClick={() => mergeMut.mutate()}>{t("src_edit")} (merge)</Button>
            </div>
          )}
          {msg && <p className="text-sm text-muted-foreground">{msg}</p>}
        </Card>
      )}
    </section>
  );
}

function EventsSection({ authed }: { authed: boolean }) {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<EventBrief | null>(null);
  const [msg, setMsg] = useState("");
  const debouncedQ = useDebounced(q, 400);
  const list = useQuery({ queryKey: ["ai-events", debouncedQ], queryFn: () => api.getEvents({ q: debouncedQ || undefined, size: 20 }), retry: false });
  const detail = useQuery({ queryKey: ["event-detail", selected?.id], queryFn: () => api.getEventDetail(selected!.id), enabled: !!selected, retry: false });
  const reviewMut = useMutation({
    mutationFn: (v: { articleId: number; review_status: string }) => api.reviewEventSource(selected!.id, v.articleId, v.review_status),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["event-detail", selected?.id] }); queryClient.invalidateQueries({ queryKey: ["ai-events"] }); },
    onError: (e) => setMsg(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e)),
  });

  const articles: { id: number; title: string; url: string; review_status?: string }[] =
    ((detail.data as { articles?: unknown } | undefined)?.articles as { id: number; title: string; url: string; review_status?: string }[] | undefined) ?? [];

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold">{t("ai_events")}</h2>
      <input className={inputCls} value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchPlaceholder")} />
      {list.isLoading ? <LoadingState rows={2} /> : list.isError ? <ErrorState onRetry={() => list.refetch()} />
        : !list.data?.items.length ? <EmptyState />
        : list.data.items.map((ev) => (
          <Card key={ev.id} className="p-4 space-y-1.5 hover:border-primary/40 cursor-pointer" onClick={() => setSelected(ev)}>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-semibold" dir="auto">{ev.title}</span>
              <Badge variant="outline">{ev.event_status}</Badge>
              <Badge variant="secondary">{ev.verification_status}</Badge>
              <span className="ms-auto text-xs text-muted-foreground">{formatDate(ev.start_at, lang)} · {formatNumber(ev.article_count, lang)} {t("dash_newsLabel")}</span>
            </div>
            {ev.ai_summary && <p className="text-sm text-muted-foreground" dir="auto">{ev.ai_summary}</p>}
            <p className="text-xs text-muted-foreground" dir="ltr">confidence={ev.confidence_score}</p>
          </Card>
        ))}
      {selected && (
        <Card className="p-4 space-y-3">
          <h3 className="font-semibold">{t("ai_eventDetail")}: <span dir="auto">{selected.title}</span></h3>
          {detail.isLoading ? <LoadingState rows={1} /> : detail.data ? (
            <>
              <JsonView data={detail.data} />
              {authed && articles.length > 0 && (
                <div className="space-y-1.5">
                  {articles.map((a) => (
                    <div key={a.id} className="flex flex-wrap items-center gap-2 text-sm border rounded-md px-2.5 py-1.5">
                      <a href={a.url} target="_blank" rel="noopener noreferrer" className="hover:underline inline-flex items-center gap-1" dir="auto">{a.title} <ExternalLink className="h-3 w-3" /></a>
                      <span className="ms-auto flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => reviewMut.mutate({ articleId: a.id, review_status: "confirmed" })}><Check className="h-3.5 w-3.5" />{t("ai_confirm")}</Button>
                        <Button size="sm" variant="ghost" onClick={() => reviewMut.mutate({ articleId: a.id, review_status: "rejected" })}><X className="h-3.5 w-3.5" />{t("ai_reject")}</Button>
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          ) : null}
          {msg && <p className="text-sm text-destructive">{msg}</p>}
        </Card>
      )}
    </section>
  );
}

type ChatTurnMsg = {
  role: "user" | "assistant";
  content: string;
  citations?: { kind?: string; id?: number; title?: string; url?: string | null; published_at?: string | null; threat_score?: number | null; threat_level?: string | null }[];
  windowLabel?: string | null;
  generatedAt?: string | null;
  status?: string;
  note?: string;
};
const CHAT_STORAGE_KEY = "abbad-ai-chat-history-v1";

function loadChatHistory(): ChatTurnMsg[] {
  try {
    const raw = window.localStorage.getItem(CHAT_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as ChatTurnMsg[];
    return Array.isArray(parsed) ? parsed.slice(-40) : [];
  } catch { return []; }
}

function ChatSection({ authed }: { authed: boolean }) {
  const { t, lang } = useI18n();
  const [message, setMessage] = useState("");
  const [turns, setTurns] = useState<ChatTurnMsg[]>(() => (typeof window !== "undefined" ? loadChatHistory() : []));
  const [error, setError] = useState("");
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const el = scrollRef.current;
    if (el) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [turns]);

  useEffect(() => {
    try { window.localStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(turns.slice(-40))); } catch { /* storage unavailable */ }
  }, [turns]);

  useEffect(() => {
    const aid = Number(new URLSearchParams(window.location.search).get("article"));
    if (Number.isFinite(aid) && aid > 0) {
      setMessage(lang === "ar" ? `الخبر رقم ${aid}: لخّص أهم ما ورد فيه مع المصادر` : `Article #${aid}: summarize the key points with sources`);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const chatMut = useMutation({
    mutationFn: ({ msg, history }: { msg: string; history: ChatTurnMsg[] }) => {
      const controller = new AbortController();
      abortRef.current = controller;
      return api.aiChat(msg, history.map((h) => ({ role: h.role, content: h.content })), controller.signal);
    },
    onSuccess: (r, vars) => {
      const assistant: ChatTurnMsg = {
        role: "assistant",
        content: typeof r.answer === "string" && r.answer.trim()
          ? r.answer
          : (typeof r.note === "string" ? r.note : t("ai_insufficient")),
        citations: (r.citations ?? []) as ChatTurnMsg["citations"],
        windowLabel: r.window_label ?? null,
        generatedAt: r.generated_at ?? null,
        status: r.status,
        note: typeof r.note === "string" ? r.note : undefined,
      };
      setTurns((prev) => [...prev, assistant].slice(-40));
      void vars;
    },
    onError: (e) => {
      if (e instanceof DOMException && e.name === "AbortError") { setError(""); return; }
      setError(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e));
    },
  });

  useEffect(() => {
    const el = scrollRef.current;
    if (el && chatMut.isPending) el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
  }, [chatMut.isPending]);

  const send = (msg: string) => {
    const clean = msg.trim();
    if (clean.length < 2 || chatMut.isPending) return;
    setError("");
    const userTurn: ChatTurnMsg = { role: "user", content: clean };
    const history = [...turns, userTurn];
    setTurns(history);
    setMessage("");
    chatMut.mutate({ msg: clean, history: turns });
  };

  const retryLast = () => {
    const lastUser = [...turns].reverse().find((x) => x.role === "user");
    if (!lastUser || chatMut.isPending) return;
    setError("");
    const historyBefore = turns.slice(0, turns.indexOf(lastUser));
    chatMut.mutate({ msg: lastUser.content, history: historyBefore });
  };

  const presets: { key: string; ar: string; en: string }[] = [
    { key: "ai_preset_threat", ar: "ما أعلى خبر تهديداً الآن؟ اذكر الدرجات", en: "What is the highest-threat news now? Include the scores" },
    { key: "ai_preset_summary24", ar: "ملخّص أخبار آخر 24 ساعة", en: "Summary of the last 24 hours of news" },
    { key: "ai_preset_yemen1h", ar: "آخر ساعة في اليمن: أبرز الأخبار", en: "Last hour in Yemen: top news" },
    { key: "ai_todayYemen", ar: "اليوم في اليمن: ما أحدث الأخبار؟", en: "Today in Yemen: latest news?" },
    { key: "ai_last1h", ar: "آخر ساعة: أبرز الأخبار", en: "Last 1 hour: top news" },
    { key: "ai_last6h", ar: "آخر 6 ساعات: أبرز الأخبار", en: "Last 6 hours: top news" },
    { key: "ai_last24h", ar: "آخر 24 ساعة: أبرز الأخبار", en: "Last 24 hours: top news" },
  ];

  return (
    <section className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="text-lg font-bold">{t("ai_chat")}</h2>
        {turns.length > 0 && (
          <Button size="sm" variant="ghost" onClick={() => setTurns([])}>{t("ai_clearChat")}</Button>
        )}
      </div>

      <div className="flex flex-wrap gap-1.5">
        {presets.map((pr) => (
          <Button key={pr.key} size="sm" variant="outline" disabled={!authed || chatMut.isPending} onClick={() => send(lang === "ar" ? pr.ar : pr.en)}>
            {t(pr.key as never)}
          </Button>
        ))}
      </div>

      <div ref={scrollRef} className="space-y-2 max-h-[520px] overflow-y-auto pe-1 scroll-smooth">
        {turns.length === 0 && (
          <div className="flex flex-col items-center gap-2 py-8 text-center">
            <span className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/15 ring-1 ring-primary/40">
              <Bot className="h-6 w-6 text-primary" />
            </span>
            <p className="text-sm font-semibold">{t("chat_assistant")}</p>
            <p className="text-sm text-muted-foreground max-w-md">{t("ai_askPh")}</p>
          </div>
        )}
        {turns.map((turn, i) => (
          <div key={i} className={turn.role === "user" ? "flex justify-start" : "flex justify-end"}>
            <Card className={turn.role === "user" ? "max-w-[85%] bg-primary/10 border-primary/30 p-3" : "max-w-[90%] border-s-2 border-s-primary/60 p-3"}>
              <div className="mb-1.5 flex items-center gap-1.5 text-[11px] font-semibold text-muted-foreground">
                {turn.role === "user" ? <User className="h-3.5 w-3.5 text-primary" /> : <Bot className="h-3.5 w-3.5 text-primary" />}
                <span>{turn.role === "user" ? t("chat_you") : t("chat_assistant")}</span>
              </div>
              <p className="text-sm whitespace-pre-wrap" dir="auto">{turn.content}</p>
              {turn.role === "assistant" && turn.citations && turn.citations.length > 0 && (
                <div className="mt-2 space-y-1 border-t pt-2">
                  <p className="text-xs font-semibold text-muted-foreground">{t("ai_citations")}</p>
                  <ol className="list-decimal ps-5 space-y-0.5 text-xs">
                    {turn.citations.map((c, ci) => (
                      <li key={ci} dir="auto">
                        {c.url ? (
                          <a href={c.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline inline-flex items-center gap-1">
                            {c.title ?? `source ${ci + 1}`} <ExternalLink className="h-3 w-3" />
                          </a>
                        ) : <span>{c.title ?? `source ${ci + 1}`}</span>}
                        {typeof c.threat_score === "number" && (
                          <Badge variant="outline" className="ms-1 border-destructive/50 text-destructive-foreground bg-destructive/15 text-[9px]">
                            {c.threat_level ?? "THREAT"} {c.threat_score}
                          </Badge>
                        )}
                        {c.published_at ? <span className="text-muted-foreground"> · {formatDate(c.published_at, lang)}</span> : null}
                      </li>
                    ))}
                  </ol>
                </div>
              )}
              {turn.role === "assistant" && (
                <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  {turn.windowLabel && <span>{t("ai_window")}: <span dir="ltr">{turn.windowLabel}</span></span>}
                  {turn.generatedAt && <span>{t("ai_generatedAt")}: {formatDate(turn.generatedAt, lang)}</span>}
                  {turn.status && <span dir="ltr">{turn.status}</span>}
                  <Button
                    size="sm"
                    variant="ghost"
                    className="h-6 px-1.5 ms-auto"
                    onClick={async () => {
                      try { await navigator.clipboard.writeText(turn.content); setCopiedIdx(i); } catch { /* clipboard unavailable */ }
                    }}
                  >
                    {copiedIdx === i ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                    <span className="ms-1">{copiedIdx === i ? t("ai_copied") : t("ai_copy")}</span>
                  </Button>
                </div>
              )}
            </Card>
          </div>
        ))}
        {chatMut.isPending && (
          <div className="flex items-center gap-2 text-sm text-muted-foreground" aria-live="polite">
            <Bot className="h-4 w-4 text-primary" />
            <span>{t("chat_typing")}</span>
            <span className="flex gap-1" aria-hidden="true">
              <span className="h-1.5 w-1.5 rounded-full bg-primary animate-bounce" />
              <span className="h-1.5 w-1.5 rounded-full bg-primary animate-bounce [animation-delay:150ms]" />
              <span className="h-1.5 w-1.5 rounded-full bg-primary animate-bounce [animation-delay:300ms]" />
            </span>
          </div>
        )}
      </div>

      {error && (
        <div className="flex items-center gap-2">
          <p className="text-sm text-destructive">{error}</p>
          <Button size="sm" variant="outline" onClick={retryLast}>{t("ai_retry")}</Button>
        </div>
      )}

      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); send(message); }}>
        <input className={inputCls} value={message} onChange={(e) => setMessage(e.target.value)} placeholder={t("ai_askPh")} disabled={!authed} />
        {chatMut.isPending ? (
          <Button type="button" variant="destructive" onClick={() => abortRef.current?.abort()}>{t("ai_stop")}</Button>
        ) : (
          <Button type="submit" disabled={!authed || message.trim().length < 2}><Send className="me-1 h-4 w-4" />{t("ai_ask")}</Button>
        )}
      </form>
      {!authed && <p className="text-xs text-muted-foreground">{t("src_authRequired")}</p>}
    </section>
  );
}

function SearchSection() {
  const { t, lang } = useI18n();
  const [q, setQ] = useState("");
  const [scope, setScope] = useState("all");
  const debouncedQ = useDebounced(q, 400);
  const search = useQuery({
    queryKey: ["ai-search", debouncedQ, scope],
    queryFn: () => api.aiSearch({ q: debouncedQ, scope, size: 20 }),
    enabled: debouncedQ.length >= 2,
    retry: false,
  });
  return (
    <section className="space-y-3">
      <h2 className="text-lg font-bold">{t("ai_search")}</h2>
      <div className="flex gap-2">
        <div className="relative flex-1">
          <Search className="absolute top-2.5 h-4 w-4 text-muted-foreground start-2.5" />
          <input className={cn(inputCls, "ps-8")} value={q} onChange={(e) => setQ(e.target.value)} placeholder={t("searchPlaceholder")} />
        </div>
        <select className={cn(inputCls, "w-40")} value={scope} onChange={(e) => setScope(e.target.value)} dir="ltr">
          {["all", "articles", "social", "entities", "events", "summaries"].map((s) => <option key={s}>{s}</option>)}
        </select>
      </div>
      {search.data && <p className="text-xs text-muted-foreground">{search.data.mode} — {search.data.semantic.reason}</p>}
      {search.isFetching ? <LoadingState rows={1} /> : search.data?.items.map((it) => (
        <Card key={`${it.kind}-${it.id}`} className="p-3 flex items-center gap-2">
          <Badge variant="outline">{it.kind}</Badge>
          {it.url ? (
            <a href={it.url} target="_blank" rel="noopener noreferrer" className="text-sm hover:underline inline-flex items-center gap-1" dir="auto">{it.title} <ExternalLink className="h-3 w-3" /></a>
          ) : <span className="text-sm" dir="auto">{it.title}</span>}
          <span className="ms-auto text-xs text-muted-foreground">{it.published_at ? formatDate(it.published_at, lang) : ""}</span>
        </Card>
      ))}
    </section>
  );
}
