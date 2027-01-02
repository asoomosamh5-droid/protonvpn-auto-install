"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { ExternalLink, FileQuestion, Film, Image as ImageIcon, LayoutGrid, List, Music } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { api, type MediaAsset } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useDebounced, formatDate, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 24;
const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

function TypeIcon({ type }: { type: string }) {
  if (type === "image") return <ImageIcon className="h-4 w-4" />;
  if (type === "video") return <Film className="h-4 w-4" />;
  if (type === "audio") return <Music className="h-4 w-4" />;
  return <FileQuestion className="h-4 w-4" />;
}

function Preview({ asset, large = false }: { asset: MediaAsset; large?: boolean }) {
  const cls = large ? "max-h-96 w-full rounded-md object-contain bg-muted" : "h-36 w-full rounded-md object-cover bg-muted";
  if (asset.type === "video") {
    if (asset.thumbnail_url) {
      // eslint-disable-next-line @next/next/no-img-element
      return <img src={asset.thumbnail_url} alt="" className={cls} loading="lazy" />;
    }
    return (
      <video src={asset.url} className={cn(cls, "object-contain")} controls={large} preload="metadata" />
    );
  }
  if (asset.type === "image") {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={asset.url} alt="" className={cls} loading="lazy" />;
  }
  if (asset.thumbnail_url) {
    // eslint-disable-next-line @next/next/no-img-element
    return <img src={asset.thumbnail_url} alt="" className={cls} loading="lazy" />;
  }
  return (
    <div className={cn(cls, "flex flex-col items-center justify-center gap-1 text-muted-foreground")}>
      <TypeIcon type={asset.type} />
      <span className="text-xs" dir="ltr">{asset.type}</span>
    </div>
  );
}

export function MediaGallery() {
  const { t, lang } = useI18n();
  const [type, setType] = useState("");
  const [platform, setPlatform] = useState("");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState<"date_desc" | "date_asc">("date_desc");
  const [view, setView] = useState<"grid" | "list">("grid");
  const [selected, setSelected] = useState<MediaAsset | null>(null);

  const debouncedSearch = useDebounced(search, 400);

  const stats = useQuery({ queryKey: ["media-stats"], queryFn: api.getMediaStats });
  const types = useQuery({ queryKey: ["media-types"], queryFn: api.getMediaTypes });
  const detail = useQuery({
    queryKey: ["media-detail", selected?.id],
    queryFn: () => api.getMediaDetail(selected!.id),
    enabled: !!selected,
  });

  const baseQuery = {  // Batch 89: page moves to pageParam
    size: PAGE_SIZE,
    type: type || undefined,
    platform: platform || undefined,
    q: debouncedSearch.trim() || undefined,
    date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
    date_to: dateTo ? new Date(new Date(dateTo).getTime() + 86399999).toISOString() : undefined,
    sort,
  };
  const feed = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["media", baseQuery],
    queryFn: ({ pageParam = 1 }) => api.getMedia({ ...baseQuery, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
  });
  const feedItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<string, NonNullable<typeof feed.data>["pages"][number]["items"][number]>();
    for (const p of feed.data?.pages ?? []) for (const it of p.items) { const k = String(it.id); if (!seen.has(k)) seen.set(k, it); }
    return [...seen.values()];
  }, [feed.data]);

  const reset = (fn: () => void) => () => { fn(); };  // Batch 89: filters reset via queryKey
  const num = (n: number) => formatNumber(n, lang);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{t("media_title")}</h1>
        <p className="text-sm text-muted-foreground">{t("media_subtitle")}</p>
      </div>

      {stats.data && (
        <div className="grid gap-3 sm:grid-cols-3">
          <Card className="p-4">
            <p className="text-xs text-muted-foreground">{t("media_total")}</p>
            <p className="text-2xl font-bold">{num(stats.data.total_assets)}</p>
          </Card>
          <Card className="p-4">
            <p className="text-xs text-muted-foreground">{t("media_relatedArticle")}</p>
            <p className="text-2xl font-bold">{num(stats.data.linked_articles)}</p>
          </Card>
          <Card className="p-4">
            <p className="text-xs text-muted-foreground">{t("media_relatedPost")}</p>
            <p className="text-2xl font-bold">{num(stats.data.linked_social_posts)}</p>
          </Card>
        </div>
      )}

      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1 sm:col-span-2 lg:col-span-4">
            <label className={labelCls} htmlFor="media-search">{t("searchPlaceholder")}</label>
            <input id="media-search" className={inputCls} value={search} placeholder={t("searchPlaceholder")}
              onChange={(e) => reset(() => setSearch(e.target.value))()} dir="auto" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="m-type">{t("media_type")}</label>
            <select id="m-type" className={inputCls} value={type} onChange={(e) => reset(() => setType(e.target.value))()}>
              <option value="">{t("all")}</option>
              {(types.data?.types.map((x) => x.type) ?? ["image", "video", "audio", "link"]).map((x) => (
                <option key={x} value={x}>{x} ({types.data?.types.find((y) => y.type === x)?.count ?? ""})</option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="m-platform">{t("media_attribution")}</label>
            <select id="m-platform" className={inputCls} value={platform} onChange={(e) => reset(() => setPlatform(e.target.value))()}>
              <option value="">{t("all")}</option>
              {(stats.data?.by_platform.map((p) => p.platform) ?? []).map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="m-from">{t("dateFrom")}</label>
            <input id="m-from" type="date" className={inputCls} value={dateFrom} onChange={(e) => reset(() => setDateFrom(e.target.value))()} />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="m-to">{t("dateTo")}</label>
            <input id="m-to" type="date" className={inputCls} value={dateTo} onChange={(e) => reset(() => setDateTo(e.target.value))()} />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="m-sort">{t("sort")}</label>
            <select id="m-sort" className={inputCls} value={sort} onChange={(e) => reset(() => setSort(e.target.value as "date_desc" | "date_asc"))()}>
              <option value="date_desc">{t("dateDesc")}</option>
              <option value="date_asc">{t("dateAsc")}</option>
            </select>
          </div>
          <div className="flex items-end gap-1">
            <Button variant={view === "grid" ? "default" : "outline"} size="sm" onClick={() => setView("grid")}>
              <LayoutGrid className="me-1 h-4 w-4" />{t("media_grid")}
            </Button>
            <Button variant={view === "list" ? "default" : "outline"} size="sm" onClick={() => setView("list")}>
              <List className="me-1 h-4 w-4" />{t("media_list")}
            </Button>
          </div>
        </div>
      </Card>

      {selected && (
        <Card className="p-4 space-y-3 border-primary/40">
          <div className="flex items-center gap-2">
            <Badge>{selected.type}</Badge>
            {selected.platform && <Badge variant="outline">{selected.platform}</Badge>}
            <Button variant="ghost" size="sm" className="ms-auto" onClick={() => setSelected(null)}>✕</Button>
          </div>
          {detail.isPending ? <LoadingState rows={2} /> : detail.isError ? (
            <ErrorState onRetry={() => void detail.refetch()} />
          ) : detail.data && (
            <div className="space-y-3 text-sm">
              <Preview asset={detail.data.asset} large />
              {detail.data.asset.caption && <p dir="auto">{detail.data.asset.caption}</p>}
              <p className="break-all text-xs text-muted-foreground" dir="ltr">{detail.data.asset.url}</p>
              <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
                {detail.data.asset.mime_type && <span dir="ltr">MIME: {detail.data.asset.mime_type}</span>}
                {detail.data.asset.duration_seconds != null && <span>{formatNumber(detail.data.asset.duration_seconds, lang)}s</span>}
                {detail.data.asset.created_at && <span>{formatDate(detail.data.asset.created_at, lang)}</span>}
                <a href={detail.data.asset.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
                  {t("media_openOriginal")} <ExternalLink className="h-3 w-3" />
                </a>
              </div>
              {detail.data.related_article && (
                <p>
                  <span className="font-medium">{t("media_relatedArticle")}: </span>
                  <a href={detail.data.related_article.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline" dir="auto">
                    {detail.data.related_article.title}
                  </a>
                </p>
              )}
              {detail.data.related_social_post && (
                <p>
                  <span className="font-medium">{t("media_relatedPost")}: </span>
                  <a href={detail.data.related_social_post.url} target="_blank" rel="noopener noreferrer" className="text-primary hover:underline" dir="auto">
                    {detail.data.related_social_post.account_name} ({detail.data.related_social_post.platform})
                  </a>
                </p>
              )}
              {!!Object.keys(detail.data.metadata).length && (
                <div>
                  <p className="font-medium">{t("media_metadata")}</p>
                  <pre className="mt-1 max-h-48 overflow-auto rounded bg-muted p-2 text-xs" dir="ltr">
                    {JSON.stringify(detail.data.metadata, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {feed.isPending ? (
        <LoadingState rows={6} />
      ) : feed.isError ? (
        <ErrorState onRetry={() => void feed.refetch()} />
      ) : feedItems.length === 0 ? (
        <EmptyState message={t("noResults")} />
      ) : view === "grid" ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {feedItems.map((m) => (
              <Card key={m.id} className="space-y-2 p-3">
                <button className="block w-full text-start" onClick={() => setSelected(m)}>
                  <Preview asset={m} />
                </button>
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <Badge variant="secondary"><TypeIcon type={m.type} /> {m.type}</Badge>
                  {m.platform && <Badge variant="outline">{m.platform}</Badge>}
                  <span className="ms-auto text-muted-foreground">{m.created_at ? formatDate(m.created_at, lang) : ""}</span>
                </div>
                {m.caption && <p className="line-clamp-2 text-xs text-muted-foreground" dir="auto">{m.caption}</p>}
                <a href={m.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
                  {t("media_openOriginal")} <ExternalLink className="h-3 w-3" />
                </a>
              </Card>
            ))}
          </div>
          <InfiniteSentinel hasNext={!!feed.hasNextPage} loading={feed.isFetchingNextPage} shown={feedItems.length} total={feed.data?.pages[0]?.total ?? 0} onLoadMore={() => void feed.fetchNextPage()} />
        </>
      ) : (
        <>
          <div className="space-y-2">
            {feedItems.map((m) => (
              <Card key={m.id} className="flex items-center gap-3 p-3">
                <button className="h-14 w-20 shrink-0" onClick={() => setSelected(m)}>
                  <Preview asset={m} />
                </button>
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-1.5 text-xs">
                    <Badge variant="secondary">{m.type}</Badge>
                    {m.platform && <Badge variant="outline">{m.platform}</Badge>}
                    <span className="text-muted-foreground">{m.created_at ? formatDate(m.created_at, lang) : ""}</span>
                  </div>
                  <p className="mt-1 truncate text-sm" dir="auto">{m.caption ?? m.url}</p>
                </div>
                <a href={m.url} target="_blank" rel="noopener noreferrer" className="shrink-0 text-primary hover:underline">
                  <ExternalLink className="h-4 w-4" />
                </a>
              </Card>
            ))}
          </div>
          <InfiniteSentinel hasNext={!!feed.hasNextPage} loading={feed.isFetchingNextPage} shown={feedItems.length} total={feed.data?.pages[0]?.total ?? 0} onLoadMore={() => void feed.fetchNextPage()} />
        </>
      )}
    </div>
  );
}
