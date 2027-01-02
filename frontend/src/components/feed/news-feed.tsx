"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { LayoutGrid, Rows3, SlidersHorizontal, X } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { NewsCard, type NewsCardLayout } from "@/components/feed/news-card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { api, type NewsListResponse, type NewsQuery } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatNumber, useDebounced } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE_SIZE = 20;
const inputCls =
  "h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

type SortKey = NewsQuery["sort"];

const VERIFICATION_OPTIONS: { value: string; key: DictKey }[] = [
  { value: "verified", key: "verif_verified" },
  { value: "unverified", key: "verif_unverified" },
  { value: "disputed", key: "verif_disputed" },
];
const THREAT_OPTIONS: { value: string; key: DictKey }[] = [
  { value: "CRITICAL", key: "threat_critical" },
  { value: "HIGH", key: "threat_high" },
  { value: "MEDIUM", key: "threat_medium" },
  { value: "LOW", key: "threat_low" },
  { value: "INFORMATIONAL", key: "threat_informational" },
];
const REGION_OPTIONS: { value: string; key: DictKey }[] = [
  { value: "yemen", key: "region_yemen" },
  { value: "arabian_peninsula", key: "region_arabian_peninsula" },
  { value: "middle_east", key: "region_middle_east" },
  { value: "arab_world", key: "region_arab_world" },
  { value: "regional", key: "region_regional" },
  { value: "international", key: "region_international" },
];

export function NewsFeed({
  presetBreaking = false,
  preset,
}: {
  presetBreaking?: boolean;
  preset?: NewsQuery;
}) {
  const { t, lang, categoryLabel } = useI18n();
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const get = (k: string) => searchParams.get(k) || "";

  const [search, setSearch] = useState(() => get("q"));
  const [countryId, setCountryId] = useState(() => get("country_id"));
  const [categoryId, setCategoryId] = useState(() => get("category_id"));
  const [sourceId, setSourceId] = useState(() => get("source_id"));
  const [language, setLanguage] = useState(() => get("language"));
  const [dateFrom, setDateFrom] = useState(() => get("date_from").slice(0, 10));
  const [dateTo, setDateTo] = useState(() => get("date_to").slice(0, 10));
  const [sort, setSort] = useState<SortKey>(
    () => ((get("sort") as SortKey) || preset?.sort || "date_desc"),
  );
  const [breakingOnly, setBreakingOnly] = useState(() => presetBreaking || get("is_breaking") === "1");
  const [verification, setVerification] = useState(() => get("verification_status"));
  const [threatLevel, setThreatLevel] = useState(() => get("threat_level"));
  const [regionClass, setRegionClass] = useState(() => preset?.region_class || get("region_class"));
  // Batch 82: country_code as state (preset OR ?country_code=YE URL)
  // so the merged /news hub tabs and deep links both filter Yemen.
  const [countryCode, setCountryCode] = useState(() => preset?.country_code || get("country_code").toUpperCase());
  const [minThreat, setMinThreat] = useState(() => get("min_threat_score"));
  const [hasGeo, setHasGeo] = useState(() => get("has_geo") === "1");
  const [bookmarksOnly, setBookmarksOnly] = useState(() => get("bookmarks") === "1");
  const [view, setView] = useState<NewsCardLayout>("list");
  // Batch 33: advanced filters live in a right-side popup window,
  // opened by a floating side button (not a top-of-page bar).
  const [filtersOpen, setFiltersOpen] = useState(false);

  useEffect(() => {
    try {
      const saved = window.localStorage.getItem("abbad-news-view");
      const fromUrl = get("view");
      if (fromUrl === "grid" || fromUrl === "list") setView(fromUrl);
      else if (saved === "grid" || saved === "list") setView(saved);
    } catch { /* default list */ }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const debouncedSearch = useDebounced(search, 400);

  const meta = useQuery({ queryKey: ["meta"], queryFn: api.getMeta });

  // Persist filters in the URL (Part 22 §13: survives navigation/refresh).
  const firstSync = useRef(true);
  const tabRef = useRef(get("tab"));  // Batch 82: keep the merged-hub ?tab= across filter syncs
  useEffect(() => {
    try { window.localStorage.setItem("abbad-news-view", view); } catch { /* noop */ }
    const params = new URLSearchParams();
    if (debouncedSearch.trim()) params.set("q", debouncedSearch.trim());
    if (countryId) params.set("country_id", countryId);
    if (categoryId) params.set("category_id", categoryId);
    if (sourceId) params.set("source_id", sourceId);
    if (language) params.set("language", language);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (sort && sort !== "date_desc") params.set("sort", sort);
    if (breakingOnly) params.set("is_breaking", "1");
    if (verification) params.set("verification_status", verification);
    if (threatLevel) params.set("threat_level", threatLevel);
    if (regionClass && regionClass !== preset?.region_class) params.set("region_class", regionClass);
    if (countryCode) params.set("country_code", countryCode);  // Batch 82
    if (tabRef.current) params.set("tab", tabRef.current);  // Batch 82
    if (minThreat) params.set("min_threat_score", minThreat);
    if (hasGeo) params.set("has_geo", "1");
    if (bookmarksOnly) params.set("bookmarks", "1");
    params.set("view", view);
    const qs = params.toString();
    const target = qs ? `${pathname}?${qs}` : pathname;
    if (firstSync.current) {
      firstSync.current = false;
      // Normalize the URL once on mount without a redundant navigation loop.
      if (target !== `${pathname}?${searchParams.toString()}`) router.replace(target, { scroll: false });
      return;
    }
    router.replace(target, { scroll: false });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch, countryId, categoryId, sourceId, language, dateFrom, dateTo, sort,
      breakingOnly, verification, threatLevel, regionClass, minThreat, hasGeo, bookmarksOnly, countryCode, view]);

  const baseQuery: NewsQuery = {
    ...preset,
    size: PAGE_SIZE,
    q: debouncedSearch.trim() || undefined,
    country_id: countryId ? Number(countryId) : undefined,
    category_id: categoryId ? Number(categoryId) : undefined,
    source_id: sourceId ? Number(sourceId) : undefined,
    language: language || undefined,
    date_from: dateFrom ? new Date(dateFrom).toISOString() : undefined,
    date_to: dateTo ? new Date(new Date(dateTo).getTime() + 86399999).toISOString() : undefined,
    is_breaking: breakingOnly || undefined,
    verification_status: verification || undefined,
    threat_level: threatLevel || undefined,
    region_class: preset?.region_class || (regionClass || undefined),
    country_code: countryCode || undefined,  // Batch 82
    min_threat_score: minThreat ? Number(minThreat) : undefined,
    has_geo: hasGeo || undefined,
    sort,
  };

  // Continuous scroll: pages append automatically as the sentinel nears
  // the viewport — no page navigation needed to browse all results.
  const news = useInfiniteQuery({
    queryKey: ["news-inf", baseQuery, bookmarksOnly],
    queryFn: ({ pageParam = 1 }) =>
      bookmarksOnly ? api.listBookmarks(pageParam, PAGE_SIZE) : api.getNews({ ...baseQuery, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * PAGE_SIZE < last.total ? last.page + 1 : undefined),
  });

  const items = useMemo(() => {
    const seen = new Map<number, NonNullable<typeof news.data>["pages"][number]["items"][number]>();
    for (const p of news.data?.pages ?? []) for (const a of p.items) if (!seen.has(a.id)) seen.set(a.id, a);
    const all = [...seen.values()];
    // Preset-country purity (e.g. the Yemen page): drop any item whose
    // resolved country disagrees with the preset, even when ingest
    // miscategorised the source.
    if (countryCode) {  // Batch 82: was preset-only
      const code = countryCode.toUpperCase();
      return all.filter((a) => {
        if (a.country && a.country.code?.toUpperCase() !== code) return false;
        // Batch 18: drop pre-fix code-substring artifacts (bare 2-letter
        // geo match) and geo country/location disagreements.
        const m = (a.geo_matched_country ?? "").trim();
        if (m.length === 1 || m.length === 2) return false;
        if (a.location && a.country && a.location.country_id != null && a.location.country_id !== a.country.id) return false;
        return true;
      });
    }
    return all;
  }, [news.data, countryCode]);  // Batch 82
  const totalResults = news.data?.pages[0]?.total ?? 0;

  // Batch 91: 30s live cycle. Refreshes ONLY page 1 (newest headlines)
  // and merges it into the infinite cache — deep scrolls never
  // re-download history. Driven by a 30s timer AND the WS "collection
  // completed" event (use-live dispatches abbad:news-refresh; its
  // ["news"] invalidation never matched this ["news-inf"] key).
  const queryClient = useQueryClient();
  const refreshFirstPage = useCallback(async () => {
    if (bookmarksOnly) return;  // bookmarks change only via user action
    const fresh = await api.getNews({ ...baseQuery, page: 1 }).catch(() => null);
    if (!fresh) return;
    queryClient.setQueryData<{ pages: NewsListResponse[]; pageParams: number[] }>(
      ["news-inf", baseQuery, bookmarksOnly],
      (old) => (old && old.pages.length ? { ...old, pages: old.pages.map((pg, i) => (i === 0 ? fresh : pg)) } : old),
    );
  }, [baseQuery, bookmarksOnly, queryClient]);
  useEffect(() => {
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") void refreshFirstPage();
    }, 30_000);  // Batch 91: every 30s
    const onWs = () => void refreshFirstPage();
    window.addEventListener("abbad:news-refresh", onWs);
    return () => { clearInterval(timer); window.removeEventListener("abbad:news-refresh", onWs); };
  }, [refreshFirstPage]);

  const sentinelRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    const el = sentinelRef.current;
    if (!el) return;
    const obs = new IntersectionObserver(
      (entries) => { if (entries[0]?.isIntersecting && news.hasNextPage && !news.isFetchingNextPage) void news.fetchNextPage(); },
      { rootMargin: "600px 0px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [news.hasNextPage, news.isFetchingNextPage, news.fetchNextPage, items.length]);

  const resetPage = (fn: () => void) => () => { fn(); };

  const clearFilters = () => {
    setSearch(""); setCountryId(""); setCategoryId(""); setSourceId("");
    setLanguage(""); setDateFrom(""); setDateTo(""); setSort(preset?.sort || "date_desc");
    setBreakingOnly(presetBreaking); setVerification(""); setThreatLevel("");
    setRegionClass(preset?.region_class || ""); setMinThreat(""); setHasGeo(false);
    setCountryCode(preset?.country_code || "");  // Batch 82
    setBookmarksOnly(false);
  };

  const chips = useMemo(() => {
    const list: { label: string; clear: () => void }[] = [];
    const lookup = (id: string, name?: string) => name || id;
    if (debouncedSearch.trim()) list.push({ label: `"${debouncedSearch.trim()}"`, clear: () => resetPage(() => setSearch(""))() });
    if (countryId) {
      const c = meta.data?.countries.find((x) => String(x.id) === countryId);
      list.push({ label: `${t("country")}: ${lookup(countryId, c ? (lang === "ar" && c.name_ar?.trim() ? c.name_ar : c.name_en) : undefined)}`, clear: () => resetPage(() => setCountryId(""))() });
    }
    if (countryCode) {  // Batch 82
      list.push({ label: `${t("country")}: ${countryCode}`, clear: preset?.country_code ? () => undefined : () => resetPage(() => setCountryCode(""))() });
    }
    if (categoryId) {
      const c = meta.data?.categories.find((x) => String(x.id) === categoryId);
      list.push({ label: `${t("category")}: ${lookup(categoryId, c ? categoryLabel(c.slug, c.name) : undefined)}`, clear: () => resetPage(() => setCategoryId(""))() });
    }
    if (sourceId) {
      const s = meta.data?.sources.find((x) => String(x.id) === sourceId);
      list.push({ label: `${t("source")}: ${lookup(sourceId, s?.name)}`, clear: () => resetPage(() => setSourceId(""))() });
    }
    if (language) list.push({ label: `${t("languageFilter")}: ${language.toUpperCase()}`, clear: () => resetPage(() => setLanguage(""))() });
    if (breakingOnly) list.push({ label: t("breakingOnly"), clear: presetBreaking ? () => undefined : () => resetPage(() => setBreakingOnly(false))() });
    if (verification) {
      const opt = VERIFICATION_OPTIONS.find((o) => o.value === verification);
      list.push({ label: `${t("filterVerification")}: ${opt ? t(opt.key) : verification}`, clear: () => resetPage(() => setVerification(""))() });
    }
    if (threatLevel) {
      const opt = THREAT_OPTIONS.find((o) => o.value === threatLevel.toUpperCase());
      list.push({ label: `${t("filterThreatLevel")}: ${opt ? t(opt.key) : threatLevel}`, clear: () => resetPage(() => setThreatLevel(""))() });
    }
    if (regionClass) {
      const opt = REGION_OPTIONS.find((o) => o.value === regionClass);
      list.push({ label: `${t("filterRegion")}: ${opt ? t(opt.key) : regionClass}`, clear: preset?.region_class ? () => undefined : () => resetPage(() => setRegionClass(""))() });
    }
    if (minThreat) list.push({ label: `${t("filterMinThreat")}: ${minThreat}+`, clear: () => resetPage(() => setMinThreat(""))() });
    if (hasGeo) list.push({ label: t("filterHasGeo"), clear: () => resetPage(() => setHasGeo(false))() });
    if (bookmarksOnly) list.push({ label: t("bookmarksOnly"), clear: () => resetPage(() => setBookmarksOnly(false))() });
    if (dateFrom) list.push({ label: `${t("dateFrom")}: ${dateFrom}`, clear: () => resetPage(() => setDateFrom(""))() });
    if (dateTo) list.push({ label: `${t("dateTo")}: ${dateTo}`, clear: () => resetPage(() => setDateTo(""))() });
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [debouncedSearch, countryId, categoryId, sourceId, language, breakingOnly, verification, threatLevel,
      regionClass, minThreat, hasGeo, bookmarksOnly, dateFrom, dateTo, meta.data, lang, presetBreaking, countryCode, preset?.country_code, preset?.region_class]);  // Batch 82: +countryCode

  return (
    <div className="space-y-4">
      <button
        type="button"
        onClick={() => setFiltersOpen((v) => !v)}
        aria-label={t("advancedFilters")}
        title={t("advancedFilters")}
        className={cn(
          "fixed end-3 top-[138px] z-40 inline-flex h-11 items-center gap-2 border px-3.5 text-sm font-bold shadow-lg shadow-black/50 backdrop-blur-md transition-colors",  // Batch 35: top, opposite the page title
          filtersOpen
            ? "border-primary bg-primary text-black"
            : "border-primary/60 bg-black/70 text-primary hover:bg-primary/25",
        )}
      >
        <SlidersHorizontal className="h-6 w-6" />
        <span>{t("advancedFilters")}</span>
        {chips.length > 0 && (
          <span className="absolute -end-2 -top-2 flex h-5 min-w-5 items-center justify-center rounded-full bg-red-500 px-1 font-mono text-[10px] font-bold text-white">
            {chips.length}
          </span>
        )}
      </button>

      {filtersOpen && (
        <Card className="surface-card fixed end-3 top-[190px] z-50 max-h-[calc(100dvh-210px)] w-[min(380px,92vw)] overflow-y-auto p-4 shadow-[0_0_50px_rgba(0,0,0,0.65)]">
          <div className="mb-3 flex items-center justify-between border-b border-primary/15 pb-2">
            <span className="flex items-center gap-2 text-sm font-bold">
              <SlidersHorizontal className="h-4 w-4 text-primary" />
              {t("advancedFilters")}
            </span>
            <button type="button" onClick={() => setFiltersOpen(false)} aria-label="close" className="text-muted-foreground transition-colors hover:text-foreground">
              <X className="h-4 w-4" />
            </button>
          </div>
          <div className="flex flex-col gap-3">
          <div className="space-y-1">
            <label className={labelCls} htmlFor="news-search">{t("searchPlaceholder")}</label>
            <input
              id="news-search"
              className={cn(inputCls, "w-full")}
              value={search}
              placeholder={t("searchPlaceholder")}
              onChange={(e) => resetPage(() => setSearch(e.target.value))()}
            />
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-country">{t("country")}</label>
            <select id="f-country" className={inputCls} value={countryId} onChange={(e) => resetPage(() => setCountryId(e.target.value))()}>
              <option value="">{t("all")}</option>
              {meta.data?.countries.map((c) => (
                <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar?.trim() ? c.name_ar : c.name_en}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-category">{t("category")}</label>
            <select id="f-category" className={inputCls} value={categoryId} onChange={(e) => resetPage(() => setCategoryId(e.target.value))()}>
              <option value="">{t("all")}</option>
              {meta.data?.categories.map((c) => (
                <option key={c.id} value={c.id}>{categoryLabel(c.slug, c.name)}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-source">{t("source")}</label>
            <select id="f-source" className={inputCls} value={sourceId} onChange={(e) => resetPage(() => setSourceId(e.target.value))()}>
              <option value="">{t("all")}</option>
              {meta.data?.sources.map((s) => (
                <option key={s.id} value={s.id}>{s.name}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-language">{t("languageFilter")}</label>
            <select id="f-language" className={inputCls} value={language} onChange={(e) => resetPage(() => setLanguage(e.target.value))()}>
              <option value="">{t("all")}</option>
              {meta.data?.languages.map((l) => (
                <option key={l} value={l}>{l.toUpperCase()}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-verification">{t("filterVerification")}</label>
            <select id="f-verification" className={inputCls} value={verification} onChange={(e) => resetPage(() => setVerification(e.target.value))()}>
              <option value="">{t("all")}</option>
              {VERIFICATION_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{t(o.key)}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-threat">{t("filterThreatLevel")}</label>
            <select id="f-threat" className={inputCls} value={threatLevel} onChange={(e) => resetPage(() => setThreatLevel(e.target.value))()}>
              <option value="">{t("all")}</option>
              {THREAT_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{t(o.key)}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-region">{t("filterRegion")}</label>
            <select
              id="f-region"
              className={inputCls}
              value={regionClass}
              disabled={!!preset?.region_class}
              onChange={(e) => resetPage(() => setRegionClass(e.target.value))()}
            >
              <option value="">{t("all")}</option>
              {REGION_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>{t(o.key)}</option>
              ))}
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-min-threat">{t("filterMinThreat")}</label>
            <select id="f-min-threat" className={inputCls} value={minThreat} onChange={(e) => resetPage(() => setMinThreat(e.target.value))()}>
              <option value="">{t("all")}</option>
              <option value="25">25+</option>
              <option value="50">50+</option>
              <option value="75">75+</option>
              <option value="90">90+</option>
            </select>
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-from">{t("dateFrom")}</label>
            <input id="f-from" type="date" className={inputCls} value={dateFrom} onChange={(e) => resetPage(() => setDateFrom(e.target.value))()} />
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-to">{t("dateTo")}</label>
            <input id="f-to" type="date" className={inputCls} value={dateTo} onChange={(e) => resetPage(() => setDateTo(e.target.value))()} />
          </div>

          <div className="space-y-1">
            <label className={labelCls} htmlFor="f-sort">{t("sort")}</label>
            <select id="f-sort" className={inputCls} value={sort} onChange={(e) => resetPage(() => setSort(e.target.value as SortKey))()}>
              <option value="date_desc">{t("dateDesc")}</option>
              <option value="date_asc">{t("dateAsc")}</option>
              <option value="threat_desc">{t("sortThreat")}</option>
              <option value="importance_desc">{t("sortImportance")}</option>
              <option value="fetched_desc">{t("sortFetched")}</option>
            </select>
          </div>

          <div className="flex items-end flex-wrap gap-x-4 gap-y-2 pb-1">
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={breakingOnly} disabled={presetBreaking} onChange={(e) => resetPage(() => setBreakingOnly(e.target.checked))()} className="h-4 w-4 accent-red-500" />
              {t("breakingOnly")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={hasGeo} onChange={(e) => resetPage(() => setHasGeo(e.target.checked))()} className="h-4 w-4 accent-emerald-500" />
              {t("filterHasGeo")}
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={bookmarksOnly} onChange={(e) => resetPage(() => setBookmarksOnly(e.target.checked))()} className="h-4 w-4 accent-primary" />
              {t("bookmarksOnly")}
            </label>
          </div>

          <div className="flex items-end justify-between gap-2">
            <div className="flex items-center gap-1" role="group" aria-label={t("viewList")}>
              <Button type="button" size="sm" variant={view === "list" ? "default" : "outline"} onClick={() => setView("list")}>
                <Rows3 className="h-4 w-4 me-1" />{t("viewList")}
              </Button>
              <Button type="button" size="sm" variant={view === "grid" ? "default" : "outline"} onClick={() => setView("grid")}>
                <LayoutGrid className="h-4 w-4 me-1" />{t("viewGrid")}
              </Button>
            </div>
            <Button variant="ghost" size="sm" onClick={clearFilters}>
              {t("clearAll")} ✕
            </Button>
          </div>
          </div>
        </Card>
      )}

      {chips.length > 0 && (
          <div className="surface-card flex flex-wrap items-center gap-1.5 px-3 py-2">
            <span className="text-xs text-muted-foreground">{t("activeFilters")}:</span>
            {chips.map((chip, i) => (
              <button
                key={`${chip.label}-${i}`}
                type="button"
                onClick={chip.clear}
                className="inline-flex items-center gap-1 rounded-full border border-primary/25 bg-primary/15 px-2.5 py-0.5 text-xs font-medium text-primary hover:bg-primary/25"
              >
                <span dir="auto">{chip.label}</span>
                <X className="h-3 w-3" />
              </button>
            ))}
          </div>
      )}

      {news.isPending ? (
        <LoadingState />
      ) : news.isError ? (
        <ErrorState onRetry={() => void news.refetch()} />
      ) : items.length === 0 ? (
        <EmptyState message={t("noResults")} />
      ) : (
        <>
          {view === "grid" ? (
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
              {items.map((a) => (
                <NewsCard key={a.id} article={a} layout="grid" />
              ))}
            </div>
          ) : (
            <div className="space-y-3">
              {items.map((a) => (
                <NewsCard key={a.id} article={a} layout="list" />
              ))}
            </div>
          )}
          <div ref={sentinelRef} aria-hidden="true" />
          <div className="flex flex-col items-center gap-2 pt-4 text-center">
            <p className="text-xs text-muted-foreground" aria-live="polite">
              {t("news_showing")} {formatNumber(items.length, lang)} {t("news_of")} {formatNumber(totalResults, lang)}
            </p>
            {news.hasNextPage ? (
              <Button variant="outline" size="sm" disabled={news.isFetchingNextPage} onClick={() => void news.fetchNextPage()}>
                {news.isFetchingNextPage ? t("news_loadingMore") : t("news_loadMore")}
              </Button>
            ) : (
              <p className="text-xs text-muted-foreground">{t("news_endList")}</p>
            )}
            {news.isFetchingNextPage && <LoadingState rows={2} />}
          </div>
        </>
      )}
    </div>
  );
}
