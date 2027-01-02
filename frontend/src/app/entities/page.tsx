"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ExternalLink, Network } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
const PAGE_SIZE = 20;

type Rec = Record<string, unknown>;
const str = (v: unknown) => (typeof v === "string" ? v : v === null || v === undefined ? "" : String(v));

export default function EntitiesPage() {
  const { t, lang } = useI18n();
  const [q, setQ] = useState("");
  const [type, setType] = useState("");
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const ENTITY_TYPE_LABEL: Record<string, string> = {
    PERSON: t("ent_type_person"),
    ORGANIZATION: t("ent_type_organization"),
    COUNTRY: t("ent_type_country"),
    CITY: t("ent_type_city"),
    LOCATION: t("ent_type_location"),
    GOVERNMENT: t("ent_type_government"),
    MILITARY_ORGANIZATION: t("ent_type_military_organization"),
    POLITICAL_PARTY: t("ent_type_political_party"),
    COMPANY: t("ent_type_company"),
    MEDIA_ORGANIZATION: t("ent_type_media_organization"),
    EVENT: t("ent_type_event"),
    OTHER: t("ent_type_other"),
  };

  function formatEntityType(type: string): string {
    return ENTITY_TYPE_LABEL[type.toUpperCase()] ?? ENTITY_TYPE_LABEL.OTHER ?? type;
  }

  const entities = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["entities", { q, type }],
    queryFn: ({ pageParam = 1 }) => api.getEntities({ q: q.trim() || undefined, type: type.trim() || undefined, page: pageParam, size: PAGE_SIZE }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
  });
  const entityItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<number, NonNullable<typeof entities.data>["pages"][number]["items"][number]>();
    for (const p of entities.data?.pages ?? []) for (const it of p.items) if (!seen.has(it.id)) seen.set(it.id, it);
    return [...seen.values()];
  }, [entities.data]);

  const detail = useQuery({
    queryKey: ["entity-detail", selectedId],
    queryFn: async () => {
      const d = (await api.getEntityDetail(selectedId!)) as Rec;
      const arts = (await api.getEntityArticles(selectedId!, 1, 10).catch(() => null)) as Rec | null;
      return { d, arts };
    },
    enabled: selectedId !== null,
  });

  const detailRecord = (detail.data?.d ?? null) as Rec | null;
  const detailArticles = ((detail.data?.arts?.items as Rec[] | undefined) ?? []).filter(Boolean);

  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
        <Network className="h-6 w-6 text-primary" />
        {t("nav_entities")}
      </h1>

      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-[2fr_1fr_auto] items-end">
          <div className="space-y-1">
            <label className={labelCls} htmlFor="ent-q">{t("search")}</label>
            <input id="ent-q" className={cn(inputCls, "w-full")} value={q} onChange={(e) => { setQ(e.target.value); }} placeholder={t("searchPlaceholder")} />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="ent-type">{t("ai_entities")}</label>
            <input id="ent-type" className={inputCls} value={type} onChange={(e) => { setType(e.target.value); }} dir="ltr" placeholder={t("ai_entities") + "…" } />
          </div>
          <Button variant="outline" onClick={() => { setQ(""); setType(""); setSelectedId(null); }}>
            {t("clearAll")}
          </Button>
        </div>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2 items-start">
        <div className="space-y-3">
          {entities.isPending ? (
            <LoadingState />
          ) : entities.isError ? (
            <ErrorState onRetry={() => void entities.refetch()} />
          ) : entityItems.length === 0 ? (
            <EmptyState message={t("noResults")} />
          ) : (
            <>
              {entityItems.map((e) => (
                <button
                  key={e.id}
                  type="button"
                  onClick={() => setSelectedId(e.id)}
                  className={cn(
                    "w-full text-start rounded-md border bg-card p-4 transition-colors hover:border-primary/50",
                    selectedId === e.id && "border-primary/60",
                  )}
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold" dir="auto">{e.value}</span>
                    <Badge variant="secondary">{formatEntityType(e.entity_type)}</Badge>
                    {e.language && <Badge variant="outline">{e.language.toUpperCase()}</Badge>}
                  </div>
                  <div className="mt-1 flex flex-wrap gap-x-3 text-xs text-muted-foreground">
                    <span>{t("ai_articleCount")}: {e.article_count}</span>
                    <span>{t("soc_platform")}: {e.social_post_count}</span>
                    {e.aliases.length > 0 && <span dir="auto">{e.aliases.slice(0, 3).join(" · ")}</span>}
                  </div>
                </button>
              ))}
              <InfiniteSentinel hasNext={!!entities.hasNextPage} loading={entities.isFetchingNextPage} shown={entityItems.length} total={entities.data?.pages[0]?.total ?? 0} onLoadMore={() => void entities.fetchNextPage()} />
            </>
          )}
        </div>

        <div className="space-y-3 lg:sticky lg:top-24">
          {selectedId === null ? (
            <Card className="p-4 text-sm text-muted-foreground">{t("empty")}</Card>
          ) : detail.isPending ? (
            <LoadingState rows={3} />
          ) : detail.isError ? (
            <ErrorState onRetry={() => void detail.refetch()} />
          ) : (
            <Card className="p-4 space-y-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-bold text-lg" dir="auto">{str(detailRecord?.value) || str(detailRecord?.name) || `#${selectedId}`}</span>
                {detailRecord?.entity_type ? <Badge variant="secondary">{str(detailRecord.entity_type)}</Badge> : null}
              </div>
              {detailArticles.length > 0 && (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold">{t("ai_articleCount")}</h3>
                  {detailArticles.map((a, i) => (
                    <div key={i} className="flex items-start justify-between gap-2 text-sm border rounded-md p-2">
                      <div className="min-w-0">
                        <p className="truncate" dir="auto">{str(a.title) || str(a.value) || "—"}</p>
                        {(a.published_at || a.time) ? (
                          <p className="text-xs text-muted-foreground">{formatDate(str(a.published_at) || str(a.time), lang)}</p>
                        ) : null}
                      </div>
                      {a.url ? (
                        <a href={str(a.url)} target="_blank" rel="noopener noreferrer" className="text-primary shrink-0" title={t("originalLink")}>
                          <ExternalLink className="h-4 w-4" />
                        </a>
                      ) : null}
                    </div>
                  ))}
                </div>
              )}
              <details className="text-xs text-muted-foreground">
                <summary className="cursor-pointer">{t("media_metadata")}</summary>
                <pre className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap break-words" dir="ltr">
                  {JSON.stringify(detailRecord, null, 2)}
                </pre>
              </details>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
