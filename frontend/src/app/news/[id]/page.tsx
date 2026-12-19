"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { ExternalLink, ArrowLeft, ArrowRight, MapPin, Languages, RefreshCw } from "lucide-react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { NewsCard, countryName } from "@/components/feed/news-card";
import { ErrorState, LoadingState } from "@/components/feed/states";
import { ApiError, api, type NewsArticle } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const THREAT_CLS: Record<string, string> = {
  CRITICAL: "bg-red-600 text-white border-red-600",
  HIGH: "bg-orange-500 text-white border-orange-500",
  MEDIUM: "bg-amber-500 text-black border-amber-500",
  LOW: "bg-sky-600 text-white border-sky-600",
  INFORMATIONAL: "bg-slate-500 text-white border-slate-500",
};
const THREAT_KEY: Record<string, DictKey> = {
  CRITICAL: "threat_critical", HIGH: "threat_high", MEDIUM: "threat_medium",
  LOW: "threat_low", INFORMATIONAL: "threat_informational",
};
const VERIF_KEY: Record<string, DictKey> = {
  verified: "verif_verified", unverified: "verif_unverified", disputed: "verif_disputed",
};

/* Human-readable factor values (Part 30 QA): never leak [object Object]. */
function formatFactorValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (Array.isArray(v)) {
    if (v.length === 0) return "[]";
    return v.map((item) => formatFactorValue(item)).join(" · ");
  }
  if (typeof v === "object") {
    const parts = Object.entries(v as Record<string, unknown>).map(([k, val]) => `${k}: ${formatFactorValue(val)}`);
    return parts.length ? `{ ${parts.join(", ")} }` : "{}";
  }
  return String(v);
}

function DetailRow({ label, value }: { label: string; value: string | null }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="font-medium">{value ?? "—"}</dd>
    </div>
  );
}

function ReviewPanel({ article }: { article: NewsArticle }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [status, setStatus] = useState(article.verification_status);
  const [score, setScore] = useState("");
  const [msg, setMsg] = useState("");

  const mut = useMutation({
    mutationFn: (input: { verification_status?: string; manual_threat_score?: number; clear_manual_threat?: boolean }) =>
      api.reviewArticle(article.id, input),
    onSuccess: () => {
      setMsg(t("detail_saved"));
      queryClient.invalidateQueries({ queryKey: ["news-detail", article.id] });
      queryClient.invalidateQueries({ queryKey: ["news"] });
    },
    onError: (e) => setMsg(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e)),
  });

  return (
    <Card className="p-4 space-y-3">
      <div>
        <h3 className="font-semibold">{t("detail_reviewTitle")}</h3>
        <p className="text-xs text-muted-foreground">{t("detail_reviewHint")}</p>
      </div>
      <div className="grid gap-3 sm:grid-cols-3 items-end">
        <label className="space-y-1 text-sm">
          <span className="text-xs text-muted-foreground">{t("filterVerification")}</span>
          <select className={cn(inputCls, "w-full")} value={status} onChange={(e) => setStatus(e.target.value)}>
            {Object.entries(VERIF_KEY).map(([v, k]) => (
              <option key={v} value={v}>{t(k)}</option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span className="text-xs text-muted-foreground">{t("threat_score")} (0-100)</span>
          <input className={inputCls} type="number" min={0} max={100} value={score} onChange={(e) => setScore(e.target.value)} dir="ltr" placeholder={article.threat_score === null ? "—" : String(article.threat_score)} />
        </label>
        <div className="flex gap-1.5">
          <Button
            size="sm"
            disabled={mut.isPending}
            onClick={() => mut.mutate({
              verification_status: status,
              ...(score !== "" ? { manual_threat_score: Math.min(100, Math.max(0, Number(score))) } : {}),
            })}
          >
            {t("detail_saveReview")}
          </Button>
          {article.threat_manual && (
            <Button size="sm" variant="outline" disabled={mut.isPending} onClick={() => mut.mutate({ clear_manual_threat: true })}>
              {t("detail_clearManual")}
            </Button>
          )}
        </div>
      </div>
      {msg && <p className="text-sm text-muted-foreground" dir="auto">{msg}</p>}
    </Card>
  );
}

export default function NewsDetailPage({ params }: { params: { id: string } }) {
  const { t, lang, dir, categoryLabel } = useI18n();
  const id = Number(params.id);
  const query = useQuery({
    queryKey: ["news-detail", id],
    queryFn: () => api.getNewsDetail(id),
    enabled: Number.isFinite(id),
  });

  const BackIcon = dir === "rtl" ? ArrowRight : ArrowLeft;

  if (query.isPending) return <LoadingState rows={3} />;
  if (query.isError || !query.data) return <ErrorState onRetry={() => void query.refetch()} />;

  const { article: a, related } = query.data;
  const country = countryName(lang, a.country);
  const threatKey = a.threat_level ? THREAT_KEY[a.threat_level.toUpperCase()] : undefined;
  const verifKey = VERIF_KEY[a.verification_status];
  const hasGeo = a.location && a.location.latitude !== null && a.location.longitude !== null;
  const fetchedIso = a.fetched_at || a.first_seen_at;
  const factors = a.threat_factors && typeof a.threat_factors === "object" ? a.threat_factors : null;

  const targetLang = lang === "ar" ? "ar" : "en";
  const [trData, setTrData] = useState<{
    translated_title: string | null;
    translated_summary: string | null;
    translated_content: string | null;
    provider: string | null;
    model: string | null;
  } | null>(null);
  const [trLoading, setTrLoading] = useState(false);
  const [trError, setTrError] = useState<string | null>(null);

  useEffect(() => {
    if (!a || a.language === targetLang) return;
    let cancelled = false;
    let pollTimer: NodeJS.Timeout | null = null;
    const start = async () => {
      setTrLoading(true);
      setTrError(null);
      try {
        await api.translateArticle(id, targetLang);
        pollTimer = setInterval(async () => {
          if (cancelled) return;
          try {
            const tr = await api.getTranslation(id, targetLang);
            if (tr.available && tr.translated_title) {
              setTrData({
                translated_title: tr.translated_title,
                translated_summary: tr.translated_summary,
                translated_content: tr.translated_content,
                provider: tr.provider,
                model: tr.model,
              });
              setTrLoading(false);
              if (pollTimer) clearInterval(pollTimer);
            }
          } catch {
            // keep polling
          }
        }, 2000);
        setTimeout(() => { if (pollTimer) clearInterval(pollTimer); setTrLoading(false); }, 25000);
      } catch (e) {
        setTrError(e instanceof ApiError ? `${e.status}: ${e.message}` : String(e));
        setTrLoading(false);
      }
    };
    void start();
    return () => { cancelled = true; if (pollTimer) clearInterval(pollTimer); };
  }, [id, a, targetLang]);

  const ts = (v: string | null) => (v ? `${formatDate(v, lang)} · ${timeAgo(v, lang)}` : null);

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <Link href="/news" className="inline-flex items-center gap-1 text-sm text-primary hover:underline">
        <BackIcon className="h-4 w-4" />
        {t("backToNews")}
      </Link>

      <div className="space-y-3">
        <div className="flex flex-wrap gap-1.5">
          {a.is_breaking && <Badge variant="destructive" className="animate-pulse">{t("breaking")}</Badge>}
          {threatKey && a.threat_level && (
            <Badge className={THREAT_CLS[a.threat_level.toUpperCase()] ?? undefined}>
              {t("threat_score")}: {t(threatKey)}
              {a.threat_score !== null && ` · ${formatNumber(a.threat_score, lang)}`}
            </Badge>
          )}
          {a.threat_manual && <Badge variant="outline" className="border-amber-500 text-amber-400">{t("threat_manual")}</Badge>}
          {verifKey && (
            <Badge
              variant="outline"
              className={cn(
                a.verification_status === "verified" && "border-emerald-500 text-emerald-400",
                a.verification_status === "disputed" && "border-destructive text-destructive",
              )}
            >
              {t(verifKey)}
            </Badge>
          )}
          {a.category && (
            <Badge variant="outline" style={a.category.color ? { borderColor: a.category.color } : undefined}>
              {categoryLabel(a.category.slug, a.category.name)}
            </Badge>
          )}
          {a.language && <Badge variant="outline">{a.language.toUpperCase()}</Badge>}
          {a.dedup_count > 1 && (
            <Badge variant="outline" title={t("coverageSources")}>
              {t("coverageSources")}: {formatNumber(a.dedup_count, lang)}
            </Badge>
          )}
          {hasGeo && (
            <Link href={`/map?article=${a.id}`} className="inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs hover:bg-accent">
              <MapPin className="h-3 w-3 text-emerald-400" />
              {t("nav_map")}
            </Link>
          )}
        </div>

        <h1 className="text-2xl font-bold leading-snug lg:text-3xl" dir="auto">{a.title}</h1>

        <dl className="grid gap-2 rounded-lg border bg-card p-4 text-sm sm:grid-cols-2">
          {a.source && (
            <div>
              <dt className="text-muted-foreground">{t("source")}</dt>
              <dd className="font-medium">{a.source.name} <span className="text-muted-foreground">({a.source.type})</span></dd>
            </div>
          )}
          <DetailRow
            label={t("publishedAt")}
            value={a.published_at ? ts(a.published_at) : t("noSourceDate")}
          />
          {a.published_at_source && (
            <DetailRow label={t("detail_publishedSource")} value={a.published_at_source} />
          )}
          <DetailRow label={t("detail_firstSeen")} value={ts(a.first_seen_at)} />
          <DetailRow label={t("fetchedAt")} value={ts(fetchedIso)} />
          <DetailRow label={t("detail_lastChecked")} value={ts(a.last_checked_at)} />
          <DetailRow label={t("detail_sourceUpdated")} value={ts(a.source_updated_at)} />
          {a.collection_delay_seconds !== null && (
            <DetailRow label={t("collectionDelay")} value={`${formatNumber(a.collection_delay_seconds, lang)} ${lang === "ar" ? "ثانية" : "s"}`} />
          )}
          {a.importance_score !== null && (
            <DetailRow label={t("detail_importance")} value={formatNumber(a.importance_score, lang)} />
          )}
          {country && (
            <div>
              <dt className="text-muted-foreground">{t("country")}</dt>
              <dd className="font-medium">{country}{a.location?.city ? ` — ${a.location.city}` : ""}</dd>
            </div>
          )}
          {a.location?.coordinate_source && (
            <DetailRow label={t("map_provenance")} value={`${a.location.coordinate_source}${a.location.precision ? ` · ${a.location.precision}` : ""}`} />
          )}
          {a.author && (
            <div>
              <dt className="text-muted-foreground">{lang === "ar" ? "الكاتب" : "Author"}</dt>
              <dd className="font-medium" dir="auto">{a.author}</dd>
            </div>
          )}
        </dl>

        {factors && Object.keys(factors).length > 0 && (
          <Card className="p-4 space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("detail_threatFactors")}</p>
            <div className="flex flex-wrap gap-1.5">
              {Object.entries(factors).map(([k, v]) => (
                <Badge key={k} variant="secondary" dir="ltr">{k}: {formatFactorValue(v)}</Badge>
              ))}
            </div>
            {a.threat_manual && <p className="text-xs text-amber-400">{t("threat_manual")}</p>}
          </Card>
        )}

        {a.thumbnail_url && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={a.thumbnail_url} alt="" className="w-full rounded-lg object-cover max-h-96" />
        )}

        {a.summary && (
          <p className="text-base leading-relaxed text-foreground/90" dir="auto">{a.summary}</p>
        )}

        <Card className="p-4">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
            {t("originalContent")}
          </p>
          {a.content && a.content !== a.summary ? (
            <p className="whitespace-pre-line leading-relaxed" dir="auto">{a.content}</p>
          ) : (
            <p className="text-sm text-muted-foreground" dir="auto">{t("noContent")}</p>
          )}
          <a
            href={a.url}
            target="_blank"
            rel="noopener noreferrer"
            className="mt-4 inline-flex items-center gap-1 text-sm font-medium text-primary hover:underline"
          >
            {t("originalLink")}
            <ExternalLink className="h-4 w-4" />
          </a>
        </Card>

        {a.language && a.language !== targetLang && (
          <Card className="p-4 space-y-3 border-l-4 border-l-primary">
            <div className="flex items-center gap-2">
              <Languages className="h-4 w-4 text-primary" />
              <span className="font-semibold text-sm">{t("tr_ai_translation")}</span>
              {trLoading && (
                <span className="ml-auto text-xs text-muted-foreground animate-pulse">{t("tr_translate_to")} {targetLang.toUpperCase()}…</span>
              )}
              {!trLoading && !trData && !trError && (
                <button
                  onClick={() => {
                    setTrLoading(true);
                    void api.translateArticle(id, targetLang).catch(() => {});
                  }}
                  className="flex h-6 w-6 items-center justify-center rounded border border-input text-xs hover:bg-accent"
                  title={t("tr_translate")}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            {trError && (
              <p className="text-xs text-destructive" dir="auto">{t("tr_translation_error")}: {trError}</p>
            )}
            {trData && (
              <div className="space-y-2 text-sm leading-relaxed" dir="auto">
                {trData.translated_title && (
                  <>
                    <p className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">{t("tr_translated")}</p>
                    <p className="font-semibold">{trData.translated_title}</p>
                  </>
                )}
                {trData.translated_summary && (
                  <p className="leading-relaxed">{trData.translated_summary}</p>
                )}
                {trData.translated_content && trData.translated_content !== trData.translated_summary && (
                  <details className="border rounded p-2 text-xs">
                    <summary className="cursor-pointer font-medium">{t("originalContent")}</summary>
                    <p className="mt-2 whitespace-pre-line leading-relaxed">{trData.translated_content}</p>
                  </details>
                )}
                {trData.provider && trData.model && (
                  <p className="text-[10px] text-muted-foreground">{`${t("tr_translated")} • ${trData.provider} ${trData.model}`}</p>
                )}
              </div>
            )}
            {!trData && !trLoading && !trError && a.language !== targetLang && (
              <p className="text-xs text-muted-foreground">{t("tr_no_translation")}</p>
            )}
          </Card>
        )}

        <ReviewPanel article={a} />
      </div>

      {related.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-lg font-semibold">{t("related")}</h2>
          {related.map((r) => (
            <NewsCard key={r.id} article={r} />
          ))}
        </section>
      )}
    </div>
  );
}
