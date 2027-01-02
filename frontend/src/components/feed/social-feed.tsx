"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ExternalLink, Hash, Play } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { ApiError, api, type SocialPost } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useDebounced, formatDate, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;
const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
const PLATFORMS = ["x", "reddit", "youtube", "telegram", "meta", "tiktok"];

/* Batch 8: recognizable platform identity in every post card. */
const PLATFORM_META: Record<string, { label: string; cls: string; dot: string }> = {
  x: { label: "X", cls: "border-foreground/30 bg-foreground/10 text-foreground", dot: "bg-foreground" },
  telegram: { label: "Telegram", cls: "border-sky-400/40 bg-sky-400/10 text-sky-400", dot: "bg-sky-400" },
  youtube: { label: "YouTube", cls: "border-red-400/40 bg-red-400/10 text-red-400", dot: "bg-red-400" },
  reddit: { label: "Reddit", cls: "border-orange-400/40 bg-orange-400/10 text-orange-400", dot: "bg-orange-400" },
  meta: { label: "Meta", cls: "border-blue-400/40 bg-blue-400/10 text-blue-400", dot: "bg-blue-400" },
  tiktok: { label: "TikTok", cls: "border-pink-400/40 bg-pink-400/10 text-pink-400", dot: "bg-pink-400" },
};

function engagementText(post: SocialPost, lang: "ar" | "en"): string {
  const e = post.engagement || {};
  const parts: string[] = [];
  const like = (e.like_count ?? e.likes ?? e.score) as number | undefined;
  const rt = (e.retweet_count ?? e.shares) as number | undefined;
  const comments = (e.num_comments ?? e.reply_count ?? e.comments) as number | undefined;
  const views = e.view_count as number | undefined;
  const fmt = (n: number) => formatNumber(n, lang);
  if (typeof like === "number") parts.push(`${lang === "ar" ? "إعجاب" : "likes"} ${fmt(like)}`);
  if (typeof rt === "number") parts.push(`${lang === "ar" ? "مشاركات" : "reposts"} ${fmt(rt)}`);
  if (typeof comments === "number") parts.push(`${lang === "ar" ? "تعليقات" : "comments"} ${fmt(comments)}`);
  if (typeof views === "number") parts.push(`${lang === "ar" ? "مشاهدات" : "views"} ${fmt(views)}`);
  return parts.join(" · ");
}

export function SocialPostCard({ post, onSelect }: { post: SocialPost; onSelect: (p: SocialPost) => void }) {
  const { t, lang } = useI18n();
  const eng = engagementText(post, lang);
  const thumb = post.platform === "youtube" ? post.media_urls?.[0] : undefined;
  const pm = PLATFORM_META[post.platform] ?? { label: post.platform, cls: "", dot: "bg-muted-foreground" };
  return (
    <Card className="surface-card lift-hover p-4 space-y-2">
      <div className="flex flex-wrap items-center gap-1.5 text-xs">
        <Badge variant="outline" className={cn("gap-1.5", pm.cls)}><span className={cn("h-1.5 w-1.5 rounded-full", pm.dot)} aria-hidden="true" />{pm.label}</Badge>
        <span className="font-semibold" dir="auto">{post.account_name}</span>
        {post.language && <Badge variant="outline">{post.language.toUpperCase()}</Badge>}
        <span className="ms-auto text-muted-foreground">{formatDate(post.published_at, lang)}</span>
      </div>
      {thumb && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={thumb} alt="" className="max-h-56 w-full rounded-xl object-cover" loading="lazy" />
      )}
      <p className="text-sm whitespace-pre-wrap line-clamp-4" dir="auto">{post.post_text}</p>
      {!!post.hashtags?.length && (
        <div className="flex flex-wrap gap-1">
          {post.hashtags.map((h) => (
            <Badge key={h} variant="outline" className="gap-0.5"><Hash className="h-3 w-3" />{String(h).replace(/^#/, "")}</Badge>
          ))}
        </div>
      )}
      {!!post.media_urls?.length && post.platform !== "youtube" && (
        <div className="flex flex-wrap gap-2">
          {post.media_urls.slice(0, 4).map((u) => (
            // eslint-disable-next-line @next/next/no-img-element
            <img key={u} src={u} alt="" className="h-20 w-28 rounded-xl object-cover" loading="lazy" />
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-muted-foreground">
        {eng && <span>{t("soc_engagement")}: {eng}</span>}
        <span className="ms-auto flex gap-2">
          <Button variant="ghost" size="sm" onClick={() => onSelect(post)}>{t("soc_details")}</Button>
          <a href={post.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline">
            {t("soc_viewOriginal")} <ExternalLink className="h-3 w-3" />
          </a>
        </span>
      </div>
    </Card>
  );
}

export function SocialFeed() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [platform, setPlatform] = useState("");
  const [search, setSearch] = useState("");
  const [hashtag, setHashtag] = useState("");
  const [language, setLanguage] = useState("");
  const [account, setAccount] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [sort, setSort] = useState<"date_desc" | "date_asc">("date_desc");
  const [selected, setSelected] = useState<SocialPost | null>(null);

  const debouncedSearch = useDebounced(search, 400);
  const debouncedHashtag = useDebounced(hashtag, 400);
  const debouncedAccount = useDebounced(account, 400);

  const stats = useQuery({ queryKey: ["social-stats"], queryFn: api.getSocialStats });
  const jobs = useQuery({ queryKey: ["social-jobs"], queryFn: () => api.getSocialJobs(15) });
  const detail = useQuery({
    queryKey: ["social-detail", selected?.id],
    queryFn: () => api.getSocialDetail(selected!.id),
    enabled: !!selected,
  });

  const baseQuery = {  // Batch 89: page moves to pageParam
    size: PAGE_SIZE,
    platform: platform || undefined,
    q: debouncedSearch.trim() || undefined,
    hashtag: debouncedHashtag.trim() || undefined,
    account: debouncedAccount.trim() || undefined,
    language: language || undefined,
    date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
    date_to: dateTo ? new Date(new Date(dateTo).getTime() + 86399999).toISOString() : undefined,
    sort,
  };
  const feed = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["social", baseQuery],
    queryFn: ({ pageParam = 1 }) => api.getSocial({ ...baseQuery, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
  });
  const feedItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<string, NonNullable<typeof feed.data>["pages"][number]["items"][number]>();
    for (const p of feed.data?.pages ?? []) for (const it of p.items) { const k = String(it.id); if (!seen.has(k)) seen.set(k, it); }
    return [...seen.values()];
  }, [feed.data]);

  // One-off collect form
  const [cPlatform, setCPlatform] = useState("x");
  const [cQuery, setCQuery] = useState("");
  const [cSubreddit, setCSubreddit] = useState("");
  const [cChannel, setCChannel] = useState("");
  const [cLimit, setCLimit] = useState(25);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const collectMut = useMutation({
    mutationFn: () => api.collectSocial({
      platform: cPlatform, query: cQuery || null,
      subreddit: cSubreddit || null, channel_id: cChannel || null, limit: cLimit,
    }),
    onSuccess: (s) => {
      setNotice(s.status === "completed"
        ? { ok: true, text: `${t("src_collectOk")}: ${t("src_inserted")} ${s.inserted} · ${t("src_skipped")} ${s.skipped}` }
        : { ok: false, text: `${t("src_collectFail")}: ${s.error ?? ""}` });
      void queryClient.invalidateQueries({ queryKey: ["social"] });
      void queryClient.invalidateQueries({ queryKey: ["social-jobs"] });
      void queryClient.invalidateQueries({ queryKey: ["social-stats"] });
      void queryClient.invalidateQueries({ queryKey: ["media"] });
    },
    onError: (e) => setNotice({
      ok: false,
      text: e instanceof ApiError && e.status === 401 ? t("src_authRequired") : e instanceof ApiError ? e.message : String(e),
    }),
  });

  const reset = (fn: () => void) => () => { fn(); };  // Batch 89: filters reset via queryKey
  const num = (n: number) => formatNumber(n, lang);

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{t("soc_title")}</h1>
        <p className="text-sm text-muted-foreground">{t("soc_subtitle")}</p>
      </div>

      {stats.data && (
        <div className="grid gap-3 sm:grid-cols-3">
          {[
            { label: t("soc_total"), value: stats.data.total_posts },
            { label: t("soc_24h"), value: stats.data.collected_24h },
            { label: t("soc_accounts"), value: stats.data.distinct_accounts },
          ].map((s) => (
            <Card key={s.label} className="surface-card p-4">
              <p className="text-xs text-muted-foreground">{s.label}</p>
              <p className="text-2xl font-bold">{num(s.value)}</p>
            </Card>
          ))}
        </div>
      )}

      <Card className="p-4 space-y-2">
        <h2 className="font-semibold">{t("collectionStatus")}</h2>
        <div className="grid gap-2 md:grid-cols-2">
          {(stats.data?.platforms ?? []).map((p) => (
            <div key={p.platform} className="flex items-start gap-2 rounded-md border border-border p-2">
              <Badge variant={p.configured ? "accent" : "destructive"}>{p.platform}</Badge>
              <div className="min-w-0 text-xs">
                <p className="font-medium">
                  {p.configured ? t("soc_configured") : t("soc_notConfigured")}
                  {p.permission_required && <> · {t("soc_permission")}</>}
                  {p.healthy === false && p.configured ? ` · ${t("src_statusError")}` : ""}
                </p>
                <p className={cn("truncate text-muted-foreground")} dir="ltr">{p.env_var}</p>
                <p className="text-muted-foreground" dir="auto">{p.notes}</p>
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card className="surface-card p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="space-y-1 sm:col-span-2 lg:col-span-4">
            <label className={labelCls} htmlFor="soc-search">{t("soc_searchPh")}</label>
            <input id="soc-search" className={inputCls} value={search} placeholder={t("soc_searchPh")}
              onChange={(e) => reset(() => setSearch(e.target.value))()} dir="auto" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-platform">{t("soc_platform")}</label>
            <select id="soc-platform" className={inputCls} value={platform} onChange={(e) => reset(() => setPlatform(e.target.value))()}>
              <option value="">{t("all")}</option>
              {PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-hashtag">{t("soc_hashtag")}</label>
            <input id="soc-hashtag" className={inputCls} value={hashtag} onChange={(e) => reset(() => setHashtag(e.target.value))()} dir="ltr" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-account">{t("soc_account")}</label>
            <input id="soc-account" className={inputCls} value={account} onChange={(e) => reset(() => setAccount(e.target.value))()} dir="auto" />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-lang">{t("languageFilter")}</label>
            <select id="soc-lang" className={inputCls} value={language} onChange={(e) => reset(() => setLanguage(e.target.value))()}>
              <option value="">{t("all")}</option>
              {(stats.data?.by_language.map((l) => l.language) ?? ["ar", "en"]).map((l) => (
                <option key={l} value={l}>{l.toUpperCase()}</option>
              ))}
            </select>
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-from">{t("dateFrom")}</label>
            <input id="soc-from" type="date" className={inputCls} value={dateFrom} onChange={(e) => reset(() => setDateFrom(e.target.value))()} />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-to">{t("dateTo")}</label>
            <input id="soc-to" type="date" className={inputCls} value={dateTo} onChange={(e) => reset(() => setDateTo(e.target.value))()} />
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="soc-sort">{t("sort")}</label>
            <select id="soc-sort" className={inputCls} value={sort} onChange={(e) => reset(() => setSort(e.target.value as "date_desc" | "date_asc"))()}>
              <option value="date_desc">{t("dateDesc")}</option>
              <option value="date_asc">{t("dateAsc")}</option>
            </select>
          </div>
        </div>
      </Card>

      {notice && (
        <Card className={cn("p-3 text-sm", notice.ok ? "border-emerald-500/50 text-emerald-400" : "border-destructive/60 text-destructive")}>
          {notice.text}
        </Card>
      )}

      <Card className="p-4 space-y-3">
        <h2 className="flex items-center gap-2 font-semibold"><Play className="h-4 w-4" />{t("soc_collectNow")}</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="space-y-1">
            <label className={labelCls} htmlFor="c-platform">{t("soc_platform")}</label>
            <select id="c-platform" className={inputCls} value={cPlatform} onChange={(e) => setCPlatform(e.target.value)}>
              {PLATFORMS.map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </div>
          <div className="space-y-1">
            <label className={labelCls} htmlFor="c-query">{t("soc_query")}</label>
            <input id="c-query" className={inputCls} value={cQuery} onChange={(e) => setCQuery(e.target.value)} dir="auto" />
          </div>
          {cPlatform === "reddit" && (
            <div className="space-y-1">
              <label className={labelCls} htmlFor="c-sub">{t("soc_subreddit")}</label>
              <input id="c-sub" className={inputCls} value={cSubreddit} onChange={(e) => setCSubreddit(e.target.value)} dir="ltr" />
            </div>
          )}
          {cPlatform === "youtube" && (
            <div className="space-y-1">
              <label className={labelCls} htmlFor="c-chan">{t("soc_channelId")}</label>
              <input id="c-chan" className={inputCls} value={cChannel} onChange={(e) => setCChannel(e.target.value)} dir="ltr" />
            </div>
          )}
          <div className="space-y-1">
            <label className={labelCls} htmlFor="c-limit">{t("soc_limit")}</label>
            <input id="c-limit" type="number" min={1} max={100} className={inputCls} value={cLimit} onChange={(e) => setCLimit(Number(e.target.value))} dir="ltr" />
          </div>
          <div className="flex items-end">
            <Button onClick={() => collectMut.mutate()} disabled={collectMut.isPending}>
              <Play className="me-1 h-4 w-4" />{collectMut.isPending ? "…" : t("src_collect")}
            </Button>
          </div>
        </div>
        <p className="text-xs text-muted-foreground">{t("src_loginHint")}</p>
      </Card>

      {selected && (
        <Card className="p-4 space-y-3 border-primary/40">
          <div className="flex items-center gap-2">
            <h2 className="font-semibold">{t("soc_details")}</h2>
            <Button variant="ghost" size="sm" className="ms-auto" onClick={() => setSelected(null)}>✕</Button>
          </div>
          {detail.isPending ? <LoadingState rows={2} /> : detail.isError ? (
            <ErrorState onRetry={() => void detail.refetch()} />
          ) : detail.data && (
            <div className="space-y-3 text-sm">
              <SocialPostCard post={detail.data.post} onSelect={() => undefined} />
              {detail.data.country && (
                <p className="text-muted-foreground">
                  {t("country")}: {lang === "ar" && detail.data.country.name_ar?.trim() ? detail.data.country.name_ar : detail.data.country.name_en}
                </p>
              )}
              <div>
                <p className="font-medium">{t("soc_relatedMedia")}</p>
                {detail.data.media_assets.length === 0 ? (
                  <p className="text-muted-foreground">{t("soc_noMedia")}</p>
                ) : (
                  <div className="mt-1 flex flex-wrap gap-2">
                    {detail.data.media_assets.map((m) => (
                      <a key={m.id} href={m.url} target="_blank" rel="noopener noreferrer" className="hover:underline" dir="ltr">
                        {m.thumbnail_url ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img src={m.thumbnail_url} alt="" className="h-16 w-24 rounded object-cover" loading="lazy" />
                        ) : (
                          <Badge variant="outline">{m.type} · {m.platform ?? ""}</Badge>
                        )}
                      </a>
                    ))}
                  </div>
                )}
              </div>
              {!!detail.data.same_account_recent.length && (
                <div>
                  <p className="font-medium">{t("soc_sameAccount")}</p>
                  <ul className="mt-1 space-y-1">
                    {detail.data.same_account_recent.map((p) => (
                      <li key={p.id} className="flex gap-2">
                        <span className="text-muted-foreground">{formatDate(p.published_at, lang)}</span>
                        <button className="min-w-0 truncate text-start hover:text-primary" onClick={() => setSelected(p)} dir="auto">
                          {p.post_text ?? p.account_name}
                        </button>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}
        </Card>
      )}

      {feed.isPending ? (
        <LoadingState />
      ) : feed.isError ? (
        <ErrorState onRetry={() => void feed.refetch()} />
      ) : feedItems.length === 0 ? (
        <EmptyState message={t("noResults")} />
      ) : (
        <>
          <div className="grid gap-3 lg:grid-cols-2">
            {feedItems.map((p) => <SocialPostCard key={p.id} post={p} onSelect={setSelected} />)}
          </div>
          <InfiniteSentinel hasNext={!!feed.hasNextPage} loading={feed.isFetchingNextPage} shown={feedItems.length} total={feed.data?.pages[0]?.total ?? 0} onLoadMore={() => void feed.fetchNextPage()} />
        </>
      )}

      {!!jobs.data?.jobs.length && (
        <Card className="p-4 space-y-2">
          <h2 className="font-semibold">{t("soc_jobs")}</h2>
          <div className="space-y-1 text-sm">
            {jobs.data.jobs.map((j) => (
              <div key={j.id} className="flex flex-wrap items-center gap-2">
                <Badge variant={j.status === "completed" ? "accent" : j.status === "failed" ? "destructive" : "secondary"}>
                  {j.status === "completed" ? t("job_completed") : j.status === "failed" ? t("job_failed") : j.status}
                </Badge>
                <span>{j.source_name ?? j.job_type}</span>
                {j.source_type && <Badge variant="outline">{j.source_type}</Badge>}
                <span className="text-muted-foreground">
                  {j.finished_at ? `${formatDate(j.finished_at, lang)} · ` : ""}
                  {t("src_inserted")} {num(j.items_collected)}
                  {j.error_message ? ` · ${j.error_message}` : ""}
                </span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
