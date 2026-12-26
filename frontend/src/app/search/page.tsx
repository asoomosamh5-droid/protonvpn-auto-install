"use client";

import { Search } from "lucide-react";

import { Button } from "@/components/ui/button";
import { PageHeader } from "@/components/ui/page-header";
import { useDebounced } from "@/lib/format";
import { api, type AiSearchItem } from "@/lib/api";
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
  const { t } = useI18n();

  const debouncedQuery = useDebounced(query, 400);

  useEffect(() => {
    if (debouncedQuery.trim()) {
      setLoading(true);
      api.aiSearch({ q: debouncedQuery, scope, page, size })
        .then((data) => {
          setResults(data.items);
        })
        .catch((e: Error) => {
          setError(e.message);
          setResults([]);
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
      <div className="surface-card space-y-3 rounded-2xl p-4">
        <input
          value={query}
          placeholder={t("searchPlaceholder")}
          onChange={(e) => { setQuery(e.target.value); setPage(1); }}
          dir="auto"
          className="h-10 w-full rounded-xl border border-input bg-background px-3 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        <select
          value={scope}
          onChange={handleScopeChange}
          className="h-10 rounded-xl border border-input bg-background px-2 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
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
      </div>
      {error && <p className="mt-2 text-destructive text-sm">{error}</p>}

      {loading && <p className="mt-2 text-muted-foreground">{t("loading")}</p>}

      {results.length > 0 && (
        <div className="surface-card mt-4 rounded-2xl p-4">
          <h2 className="font-semibold mb-2">{t("results")}</h2>
          <p className="text-sm text-muted-foreground mb-3">
            {t("page")} {page}
            {results.length > 0 && <> · {results.length}</>}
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
          <div className="mt-4 flex items-center justify-end gap-2">
            <Button variant="outline" size="sm" disabled={page <= 1 || loading} onClick={() => setPage((p) => Math.max(1, p - 1))}>
              {t("previous")}
            </Button>
            <Button variant="outline" size="sm" disabled={loading || results.length < size} onClick={() => setPage((p) => p + 1)}>
              {t("next")}
            </Button>
          </div>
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