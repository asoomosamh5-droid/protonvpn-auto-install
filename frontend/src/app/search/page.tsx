"use client";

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

  useEffect(() => {
    if (query.trim()) {
      setLoading(true);
      api.aiSearch({ q: query, scope, page, size })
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
  }, [query, scope, page, size]);

  const handleScopeChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    setScope(e.target.value);
    setPage(1);
  };

  return (
    <div className="space-y-4 max-w-4xl mx-auto">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_search")}</h1>
      <div className="card space-y-3 p-4">
        <input
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("searchPlaceholder")}
          className="border rounded p-2 w-full"
        />
        <select
          value={scope}
          onChange={handleScopeChange}
          className="border rounded p-1"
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
        <div className="mt-4 p-3 bg-muted rounded">
          <h2 className="font-semibold mb-2">{t("results")}</h2>
          <p className="text-sm text-muted-foreground mb-3">
            {t("page")} {page} {t("of")} {Math.ceil(results.length / size)}
          </p>
          <ul className="space-y-2 text-sm">
            {results.map((r) => (
              <li key={r.id}>
                <a href={r.url || "#"} target="_blank" rel="noopener noreferrer">
                  {r.title}
                </a>
                {r.kind && <span className="text-muted-foreground ml-2">({r.kind})</span>}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!loading && results.length === 0 && !error && query.trim() && (
        <div className="mt-4 p-3 bg-muted rounded">
          <p className="text-sm text-muted-foreground">{t("noResults")}</p>
        </div>
      )}
    </div>
  );
}