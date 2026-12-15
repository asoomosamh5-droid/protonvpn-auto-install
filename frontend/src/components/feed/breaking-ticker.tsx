"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Zap } from "lucide-react";

import { api, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

/** Part 22 §9: LIVE breaking-news ticker fed by real breaking articles.
 *  Renders nothing when there are no breaking items (never invented). */
export function BreakingTicker() {
  const { t } = useI18n();
  const enabled = typeof window !== "undefined" && getToken() !== null;
  const breaking = useQuery({
    queryKey: ["news", "ticker"],
    queryFn: () => api.getNews({ is_breaking: true, size: 10, sort: "date_desc" }),
    enabled,
    refetchInterval: 60000,
    retry: false,
  });

  const items = breaking.data?.items ?? [];
  if (!enabled || items.length === 0) return null;

  const doubled = [...items, ...items];
  return (
    <div className="flex items-stretch border-b bg-destructive/10" role="marquee" aria-label={t("nav_breaking")}>
      <span className="flex shrink-0 items-center gap-1.5 bg-destructive px-3 py-1.5 text-xs font-bold text-destructive-foreground">
        <Zap className="h-3.5 w-3.5 animate-pulse" />
        {t("nav_breaking")}
      </span>
      <div className="relative flex-1 overflow-hidden">
        <div className="ticker-track flex w-max items-center gap-8 py-1.5 px-4 whitespace-nowrap">
          {doubled.map((a, i) => (
            <Link
              key={`${a.id}-${i}`}
              href={`/news/${a.id}`}
              className="inline-flex items-center gap-2 text-xs font-medium hover:text-primary"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-destructive" />
              <span dir="auto" className="max-w-md truncate">{a.title}</span>
            </Link>
          ))}
        </div>
      </div>
    </div>
  );
}
