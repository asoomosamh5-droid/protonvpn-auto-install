"use client";

import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";  // Batch 60
import { Zap, Languages, Loader2 } from "lucide-react";

import { api, getToken, ApiError, clearTokens } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { isShownArabic, scheduleAutoTranslate } from "@/lib/news-ar";  // Batch 60

/** Part 22 §9: LIVE breaking-news ticker fed by real breaking articles.
 *  Renders nothing when there are no breaking items (never invented). */
export function BreakingTicker() {
  const { t, lang } = useI18n();
  const enabled = typeof window !== "undefined" && getToken() !== null;
  const targetLang = lang === "ar" ? "ar" : "en";
  const breaking = useQuery({
    queryKey: ["news", "ticker"],
    queryFn: async () => {
      try {
        return await api.getNews({ is_breaking: true, size: 120, sort: "date_desc" })  // Batch 73: was 60 — wider pool keeps Arabic items flowing  // Batch 69: wider pool for Arabic-titled breaking items;
      } catch (err) {
        // التicker واجهة اختيارية: 401 (توكن منتهي/غير صالح) أو أي خطأ Netzwerk
        // لا يجب أن يُسقط الصفحة. إعادة نتيجة فارغة تخفي الشريط بصمت.
        if (err instanceof ApiError && err.status === 401) {
          clearTokens();
        }
        return null;
      }
    },
    enabled,
    refetchInterval: 60000,
    retry: false,
  });

  const rawItems = breaking.data?.items ?? [];  // Batch 60: filtered after translations state below

  const tickerQ = useQuery({
    queryKey: ["geo-ticker"],
    queryFn: () => api.getTicker(),
    enabled,
    refetchInterval: 300000,
    retry: false,
  });

  // All hooks must run unconditionally, above every early return —
  // otherwise the hook count changes between renders when breaking
  // items appear/disappear and React throws #310, blanking the shell.
  const [translating, setTranslating] = useState<Set<number>>(new Set());
  const [translations, setTranslations] = useState<Map<number, string>>(new Map());
  // Batch 60: Arabic UI shows only translated / Arabic-script breaking news;
  // the rest trigger one automatic translation attempt and appear later.
  const arItems = rawItems.filter((a) => translations.has(a.id) || isShownArabic(a));
  const items = arItems.length >= 3 ? arItems : [...arItems, ...rawItems.filter((a) => !translations.has(a.id) && !isShownArabic(a))];  // Batch 69: Arabic-first on this Arabic-first platform
  useEffect(() => {
    if (scheduleAutoTranslate(rawItems, 12) > 0) {  // Batch 73: was 5 attempts; Batch 69: always attempt (dashboard is Arabic-first)
      const id = setTimeout(() => void breaking.refetch(), 15000);  // Batch 61: show once stored
      return () => clearTimeout(id);
    }
  }, [rawItems, lang]);

  const extras = [
    ...(tickerQ.data?.quakes ?? []).map((q) => ({
      key: `q-${q.place}`,
      dot: q.mag >= 6 ? "bg-red-500" : q.mag >= 5 ? "bg-orange-500" : "bg-yellow-500",
      text: `M${q.mag.toFixed(1)} · ${q.place}`,
    })),
    ...(tickerQ.data?.prices ?? []).map((pr) => ({
      key: `p-${pr.symbol}`,
      dot: pr.change_24h >= 0 ? "bg-emerald-400" : "bg-red-400",
      text: `${pr.symbol} $${pr.price.toLocaleString(undefined, { maximumFractionDigits: pr.price >= 1000 ? 0 : 2 })} ${pr.change_24h >= 0 ? "▲" : "▼"}${Math.abs(pr.change_24h).toFixed(1)}%`,
    })),
  ];

  if (!enabled || (items.length === 0 && extras.length === 0)) return null;

  const handleTranslate = async (articleId: number, sourceLang: string | null | undefined) => {
    const src = sourceLang || "ar";
    if (src === targetLang) return;

    // Reuse a stored translation instead of enqueuing a duplicate job.
    const existing = await api.getTranslation(articleId, targetLang);
    if (existing.available && existing.translated_title) {
      setTranslations((prev) => new Map(prev).set(articleId, existing.translated_title ?? ""));
      return;
    }

    setTranslating((prev) => new Set([...prev, articleId]));
    try {
      await api.translateArticle(articleId, targetLang);
      // poll for result up to ~60 seconds (AI timeout is up to 120s)
      for (let i = 0; i < 30; i++) {
        await new Promise((r) => setTimeout(r, 2000));
        const tr = await api.getTranslation(articleId, targetLang);
        if (tr.available && tr.translated_title) {
          setTranslations((prev) => new Map(prev).set(articleId, tr.translated_title ?? ""));
          setTranslating((prev) => {
            const n = new Set(prev);
            n.delete(articleId);
            return n;
          });
          return;
        }
      }
    } catch {
      // translation not configured or failed — silently skip
    } finally {
      setTranslating((prev) => {
        const n = new Set(prev);
        n.delete(articleId);
        return n;
      });
    }
  };

  const tickerDur = `${Math.round(Math.min(240, Math.max(75, (items.length + extras.length) * 5)) / 15) * 15}s`;  // Batch 73: readable speed scales with content (was fixed 45s)
  const doubled = [...items, ...items];
  const doubledExtras = [...extras, ...extras];
  return (
    <div className="flex items-stretch border-b bg-destructive/10" role="marquee" aria-label={t("nav_breaking")}>
      <span className="flex shrink-0 items-center gap-1.5 bg-destructive px-3 py-1.5 text-xs font-bold text-destructive-foreground">
        <Zap className="h-3.5 w-3.5 animate-pulse" />
        {t("nav_breaking")}
      </span>
      <div className="relative flex-1 overflow-hidden">
        <div className="ticker-track flex w-max items-center gap-8 py-1.5 px-4 whitespace-nowrap" style={{ animationDuration: tickerDur }}>
          {doubled.map((a, i) => {
            const translated = translations.get(a.id);
            const isTranslating = translating.has(a.id);
            // Batch 9: stored Arabic title leads in Arabic UI; the
            // manual on-demand translation still wins when present.
            const storedTitle = lang === "ar" ? a.title_ar : null;
            const mainTitle = translated || storedTitle || a.title;
            const showOriginal = mainTitle !== a.title;
            return (
              <div key={`${a.id}-${i}`} className="flex items-center gap-2">
                <Link
                  href={`/news/${a.id}`}
                  className="inline-flex items-center gap-2 text-xs font-medium hover:text-primary"
                >
                  <span className="h-1.5 w-1.5 rounded-full bg-destructive" />
                  <span dir="auto" className="max-w-md truncate" title={showOriginal ? a.title : undefined}>{mainTitle}</span>
                </Link>
                {!translated && !storedTitle && a.language && a.language !== targetLang && (
                  <button
                    type="button"
                    onClick={() => void handleTranslate(a.id, a.language)}
                    disabled={isTranslating}
                    className="flex h-5 w-5 items-center justify-center rounded border border-input text-[10px] hover:bg-accent disabled:opacity-50"
                    title={t("tr_translate")}
                  >
                    {isTranslating ? <Loader2 className="h-3 w-3 animate-spin" /> : <Languages className="h-3 w-3" />}
                  </button>
                )}
              </div>
            );
          })}
          {doubledExtras.map((x, i) => (
            <span key={`${x.key}-${i}`} className="inline-flex items-center gap-2 text-xs font-medium">
              <span className={`h-1.5 w-1.5 rounded-full ${x.dot}`} />
              <span dir="auto">{x.text}</span>
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
