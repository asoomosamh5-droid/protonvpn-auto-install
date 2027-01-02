"use client";

import { Search } from "lucide-react";

import { PageHeader } from "@/components/ui/page-header";
import { timeAgo, useDebounced } from "@/lib/format";
import { isShownArabic } from "@/lib/news-ar";  // Batch 60
import { api, type AiSearchItem, type NewsArticle } from "@/lib/api";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { useState, useEffect } from "react";
import { useI18n } from "@/lib/i18n";

export default function SearchPage() {
  const [query, setQuery] = useState("");
  const [scope, setScope] = useState("all");
  const [results, setResults] = useState<AiSearchItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [size] = useState(20);
  const [hasMore, setHasMore] = useState(false);  // Batch 89: infinite append on scroll
  const { t, lang } = useI18n();
  // Batch 17: the operating picture fills the page from the first paint —
  // latest flash traffic by default, theater presets one click away.
  const [quick, setQuick] = useState<NewsArticle[]>([]);
  const [quickLabel, setQuickLabel] = useState("");

  const loadQuick = (label: string, query: Parameters<typeof api.getNews>[0]) => {
    setQuickLabel(label);
    api.getNews({ ...query, sort: "date_desc", size: 12 })
      .then((d) => setQuick(d.items ?? []))
      .catch(() => setQuick([]));
  };

  useEffect(() => {
    loadQuick("", { is_breaking: true });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const debouncedQuery = useDebounced(query, 400);

  useEffect(() => {
    if (debouncedQuery.trim()) {
      setLoading(true);
      api.aiSearch({ q: debouncedQuery, scope, page, size })
        .then((data) => {
          setHasMore(data.items.length === size);  // Batch 89: full page => more may exist
          setResults((prev) => {
            const base = page === 1 ? [] : prev;
            const seen = new Set(base.map((o) => `${o.kind ?? "item"}-${o.id}`));
            return [...base, ...data.items.filter((ni) => !seen.has(`${ni.kind ?? "item"}-${ni.id}`))];
          });
        })
        .catch((e: Error) => {
          setError(e.message);
          if (page === 1) setResults([]);
          setHasMore(false);
        })
        .finally(() => setLoading(false));
    } else {
      setResults([]);
    }
  }, [debouncedQuery, scope, page, size]);

  const handleScopeChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    setScope(e.target.value);
    setPage(1);
  };

  return (
    <div className="page-shell max-w-4xl">
      <PageHeader icon={Search} title={t("nav_search")} subtitle={t("page_search_subtitle")} />
      <div className="surface-card mil-panel space-y-3 p-4">
        <input
          value={query}
          placeholder={t("searchPlaceholder")}
          onChange={(e) => { setQuery(e.target.value); setPage(1); }}
          dir="auto"
          className="h-10 w-full rounded-[3px] border border-input bg-background px-3 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        <select
          value={scope}
          onChange={handleScopeChange}
          className="h-10 rounded-[3px] border border-input bg-background px-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          <option value="all">{t("all")}</option>
          <option value="articles">{t("scope_articles")}</option>
          <option value="social">{t("scope_social")}</option>
          <option value="entities">{t("scope_entities")}</option>
          <option value="events">{t("scope_events")}</option>
          <option value="summaries">{t("scope_summaries")}</option>
          <option value="cameras">{t("scope_cameras")}</option>
          <option value="satellite">{t("scope_satellite")}</option>
          <option value="locations">{t("scope_locations")}</option>
          <option value="correlations">{t("scope_correlations")}</option>
        </select>
        <div className="flex flex-wrap gap-1.5">
          <button type="button" onClick={() => loadQuick("flash", { is_breaking: true })} className="rounded-[2px] border border-destructive/50 bg-destructive/10 px-2.5 py-1 text-[11px] font-bold text-red-300 transition-colors hover:bg-destructive/20">
            {lang === "ar" ? "آخر العاجل" : "LATEST FLASH"}
          </button>
          <button type="button" onClick={() => loadQuick("yemen", { country_code: "YE" })} className="rounded-[2px] border border-amber-500/50 bg-amber-500/10 px-2.5 py-1 text-[11px] font-bold text-amber-300 transition-colors hover:bg-amber-500/20">
            {t("nav_yemen")}
          </button>
          <button type="button" onClick={() => loadQuick("mideast", { region_class: "middle_east" })} className="rounded-[2px] border border-primary/50 bg-primary/10 px-2.5 py-1 text-[11px] font-bold text-primary transition-colors hover:bg-primary/20">
            {t("nav_middleEast")}
          </button>
        </div>
      </div>

      {!debouncedQuery.trim() && quick.length > 0 && (
        <div className="surface-card mil-panel mt-4 p-4">
          <h2 className="mb-3 font-mono text-[10px] font-bold tracking-[0.25em] text-muted-foreground">
            {quickLabel === "yemen" ? t("nav_yemen") : quickLabel === "mideast" ? t("nav_middleEast") : lang === "ar" ? "آخر البلاغات العاجلة" : "LATEST FLASH TRAFFIC"}
          </h2>
          <ul className="divide-y divide-border/50">
            {quick.map((a) => (
              <li key={a.id}>
                <a href={`/news/${a.id}`} className="group flex items-baseline gap-2 py-2 text-sm">
                  <span className="min-w-0 flex-1">
                    <span className="line-clamp-1 font-bold group-hover:text-primary" dir="auto">
                      {lang === "ar" && a.title_ar ? a.title_ar : a.title}
                    </span>
                    <span className="mt-0.5 block font-mono text-[10px] text-muted-foreground">
                      {a.source?.name ? <span dir="auto">{a.source.name} · </span> : null}
                      {a.published_at ? timeAgo(a.published_at, lang) : ""}
                    </span>
                  </span>
                  {a.is_breaking && <span className="shrink-0 font-mono text-[9px] font-bold tracking-[0.2em] text-destructive">{lang === "ar" ? "عاجل" : "FLASH"}</span>}
                </a>
              </li>
            ))}
          </ul>
        </div>
      )}
      {error && <p className="mt-2 text-destructive text-sm">{error}</p>}

      {loading && <p className="mt-2 text-muted-foreground">{t("loading")}</p>}

      {results.length > 0 && (
        <div className="surface-card mt-4 rounded-2xl p-4">
          <h2 className="font-semibold mb-2">{t("results")}</h2>
          <p className="text-sm text-muted-foreground mb-3">
            {t("results")}: {results.length}
          </p>
          <ul className="space-y-2 text-sm">
            {results.map((r) => (
              <li key={`${r.kind ?? "item"}-${r.id}`}>
                <a href={r.url || "#"} target="_blank" rel="noopener noreferrer">
                  {r.title}
                </a>
                {r.kind && <span className="text-muted-foreground ml-2">({r.kind})</span>}
              </li>
            ))}
          </ul>
          <InfiniteSentinel hasNext={hasMore} loading={loading} shown={results.length} onLoadMore={() => setPage((p) => p + 1)} />
        </div>
      )}

      {!loading && results.length === 0 && !error && debouncedQuery.trim() && (
        <div className="surface-card mt-4 rounded-2xl p-4">
          <p className="text-sm text-muted-foreground">{t("noResults")}</p>
        </div>
      )}
    </div>
  );
}