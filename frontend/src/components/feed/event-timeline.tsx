"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ExternalLink } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { api, type EventBrief } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate, formatNumber } from "@/lib/format";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

interface EventSourceLink {
  id: number; title?: string; platform?: string; account_name?: string | null;
  url: string | null; published_at: string | null; relation?: string; review_status?: string;
}
interface EventDetailData {
  event?: EventBrief;
  country?: { id: number; name_en: string; name_ar: string | null } | null;
  location?: { id: number; city: string | null; place_name: string | null } | null;
  coordinates_note?: string;
  articles?: EventSourceLink[];
  social_posts?: EventSourceLink[];
}

function confidenceBadge(score: number, t: ReturnType<typeof useI18n>["t"]) {
  const cls = score >= 0.8 ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" : score >= 0.5 ? "bg-amber-500/20 text-amber-300 border-amber-500/40" : "bg-red-500/20 text-red-300 border-red-500/40";
  return <Badge className={cls} variant="outline">{t("ai_confidence")}: {score.toFixed(2)}</Badge>;
}

export function EventTimeline() {
  const { t, lang } = useI18n();
  const [countryId, setCountryId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [openId, setOpenId] = useState<number | null>(null);

  const meta = useQuery({ queryKey: ["meta"], queryFn: api.getMeta, retry: false });
  const events = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["tl-events", countryId, categoryId, status, q, dateFrom, dateTo],
    queryFn: ({ pageParam = 1 }) =>
      api.getEvents({
        page: pageParam, size: 20,
        country_id: countryId ? Number(countryId) : undefined,
        category_id: categoryId ? Number(categoryId) : undefined,
        event_status: status || undefined,
        q: q || undefined,
        date_from: dateFrom || undefined,
        date_to: dateTo || undefined,
        sort: "date_desc",
      }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    retry: false,
  });

  const detail = useQuery({
    queryKey: ["tl-event", openId],
    queryFn: () => api.getEventDetail(openId as number) as Promise<EventDetailData>,
    enabled: openId !== null,
    retry: false,
  });

  const items: EventBrief[] = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<string, NonNullable<typeof events.data>["pages"][number]["items"][number]>();
    for (const p of events.data?.pages ?? []) for (const it of p.items) { const k = String(it.id); if (!seen.has(k)) seen.set(k, it); }
    return [...seen.values()];
  }, [events.data]);
  const resetPage = (fn: (v: string) => void) => (v: string) => { fn(v); };  // Batch 89: filters reset via queryKey
  const countryName = (c: { name_en: string; name_ar: string | null } | null | undefined) =>
    c ? (lang === "ar" && c.name_ar ? c.name_ar : c.name_en) : "";

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-2xl font-bold">{t("tl_title")}</h1>
        <p className="text-sm text-muted-foreground mt-1">{t("tl_subtitle")}</p>
      </div>

      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
          <label className="space-y-1"><span className={labelCls}>{t("country")}</span>
            <select className={inputCls} value={countryId} onChange={(e) => resetPage(setCountryId)(e.target.value)}>
              <option value="">{t("all")}</option>
              {meta.data?.countries.map((c) => <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar ? c.name_ar : c.name_en}</option>)}
            </select></label>
          <label className="space-y-1"><span className={labelCls}>{t("category")}</span>
            <select className={inputCls} value={categoryId} onChange={(e) => resetPage(setCategoryId)(e.target.value)}>
              <option value="">{t("all")}</option>
              {meta.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select></label>
          <label className="space-y-1"><span className={labelCls}>{t("ai_events")}</span>
            <select className={inputCls} value={status} onChange={(e) => resetPage(setStatus)(e.target.value)} dir="ltr">
              <option value="">{t("all")}</option>
              {["detected", "ongoing", "resolved", "closed"].map((s) => <option key={s}>{s}</option>)}
            </select></label>
          <label className="space-y-1"><span className={labelCls}>{t("dateFrom")}</span>
            <input className={inputCls} type="date" value={dateFrom} onChange={(e) => resetPage(setDateFrom)(e.target.value)} /></label>
          <label className="space-y-1"><span className={labelCls}>{t("dateTo")}</span>
            <input className={inputCls} type="date" value={dateTo} onChange={(e) => resetPage(setDateTo)(e.target.value)} /></label>
          <label className="space-y-1"><span className={labelCls}>{t("search")}</span>
            <input className={inputCls} type="search" value={q} onChange={(e) => resetPage(setQ)(e.target.value)} dir="auto" /></label>
        </div>
      </Card>

      {events.isLoading ? <LoadingState rows={4} /> : events.isError ? <ErrorState onRetry={() => events.refetch()} /> : items.length === 0 ? (
        <EmptyState message={t("ai_noEvents")} />
      ) : (
        <>
          <div className="relative space-y-3 ps-6">
            <div className="absolute start-[7px] top-2 bottom-2 w-px bg-border" aria-hidden />
            {items.map((ev) => {
              const open = openId === ev.id;
              const d = open ? detail.data : undefined;
              return (
                <div key={ev.id} className="relative">
                  <span className="absolute -start-6 top-4 h-3.5 w-3.5 rounded-full border-2 border-background bg-primary" aria-hidden />
                  <Card className="p-4 space-y-2 hover:border-primary/40">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-xs font-medium text-muted-foreground">{ev.start_at ? formatDate(ev.start_at, lang) : "—"}</span>
                      <Badge variant="outline" dir="ltr">{ev.event_status}</Badge>
                      <Badge variant="secondary" dir="ltr">{ev.verification_status}</Badge>
                      {ev.is_confirmed && <Badge className="bg-emerald-500/20 text-emerald-300 border-emerald-500/40" variant="outline">{t("ai_verified")}</Badge>}
                      {confidenceBadge(ev.confidence_score, t)}
                    </div>
                    <h3 className="font-semibold" dir="auto">{ev.title}</h3>
                    {ev.ai_summary && (
                      <p className="text-sm" dir="auto"><Badge variant="outline">AI</Badge> {ev.ai_summary}</p>
                    )}
                    {ev.description && !ev.ai_summary && <p className="text-sm text-muted-foreground" dir="auto">{ev.description}</p>}
                    <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                      <span>{t("ai_articleCount")}: {formatNumber(ev.source_count, lang)} {t("source")}</span>
                      <span>· {formatNumber(ev.article_count, lang)} {t("dash_newsLabel")}</span>
                      <span>· {formatNumber(ev.social_post_count, lang)} {t("nav_social")}</span>
                      {ev.end_at && <span>· {formatDate(ev.end_at, lang)}</span>}
                      {open && d?.country && <span>· <span dir="auto">{countryName(d.country)}</span>{d.location?.city ? ` · ${d.location.city}` : d.location?.place_name ? ` · ${d.location.place_name}` : ""}</span>}
                    </div>
                    <button type="button" className="text-sm text-primary hover:underline"
                      onClick={() => setOpenId(open ? null : ev.id)}>
                      {open ? t("collapse") : t("ai_viewEvent")}
                    </button>
                    {open && (
                      <div className="pt-1 space-y-1.5">
                        {detail.isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p>
                          : detail.isError ? <p className="text-sm text-destructive">{detail.error instanceof Error ? detail.error.message : ""}</p>
                          : <>
                              {(d?.articles ?? []).map((s) => (
                                <div key={`a-${s.id}`} className="flex flex-wrap items-center gap-2 text-sm border-t pt-1.5">
                                  <span dir="auto">{s.title}</span>
                                  {s.url && (
                                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                                      {t("originalLink")} <ExternalLink className="h-3.5 w-3.5" />
                                    </a>
                                  )}
                                  <span className="ms-auto text-xs text-muted-foreground">{s.published_at ? formatDate(s.published_at, lang) : ""}</span>
                                </div>
                              ))}
                              {(d?.social_posts ?? []).map((s) => (
                                <div key={`s-${s.id}`} className="flex flex-wrap items-center gap-2 text-sm border-t pt-1.5">
                                  <Badge variant="outline" dir="ltr">{s.platform}</Badge>
                                  <span dir="auto">{s.account_name ?? ""}</span>
                                  {s.url && (
                                    <a href={s.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                                      {t("originalLink")} <ExternalLink className="h-3.5 w-3.5" />
                                    </a>
                                  )}
                                  <span className="ms-auto text-xs text-muted-foreground">{s.published_at ? formatDate(s.published_at, lang) : ""}</span>
                                </div>
                              ))}
                              {d?.coordinates_note && <p className="text-xs text-muted-foreground" dir="ltr">{d.coordinates_note}</p>}
                            </>}
                      </div>
                    )}
                  </Card>
                </div>
              );
            })}
          </div>
          <InfiniteSentinel hasNext={!!events.hasNextPage} loading={events.isFetchingNextPage} shown={items.length} total={events.data?.pages[0]?.total ?? 0} onLoadMore={() => void events.fetchNextPage()} />
        </>
      )}
    </div>
  );
}
