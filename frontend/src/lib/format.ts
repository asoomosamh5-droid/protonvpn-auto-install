import { useCallback, useEffect, useState } from "react";

/** Locale-aware formatting (Intl). Locale "ar" renders Arabic with Arabic-Indic digits. */

export type UiLang = "ar" | "en";
export const localeOf = (lang: UiLang) => (lang === "ar" ? "ar" : "en");

export function formatDate(iso: string | null | undefined, lang: UiLang): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return new Intl.DateTimeFormat(localeOf(lang), {
    year: "numeric", month: "short", day: "numeric",
    hour: "2-digit", minute: "2-digit",
  }).format(d);
}

export function formatNumber(n: number, lang: UiLang): string {
  return new Intl.NumberFormat(localeOf(lang)).format(n);
}

export function timeAgo(iso: string | null | undefined, lang: UiLang): string {
  if (!iso) return "—";
  const diff = Date.now() - new Date(iso).getTime();
  const minutes = Math.floor(diff / 60000);
  if (minutes < 1) return lang === "ar" ? "الآن" : "just now";
  if (minutes < 60) {
    return lang === "ar"
      ? `قبل ${formatNumber(minutes, lang)} دقيقة`
      : `${minutes} min ago`;
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    return lang === "ar"
      ? `قبل ${formatNumber(hours, lang)} ساعة`
      : `${hours} h ago`;
  }
  const days = Math.floor(hours / 24);
  return lang === "ar"
    ? `قبل ${formatNumber(days, lang)} يوم`
    : `${days} d ago`;
}

/** Debounce a value (used for the news search box). */
export function useDebounced<T>(value: T, delay = 400): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = setTimeout(() => setDebounced(value), delay);
    return () => clearTimeout(id);
  }, [value, delay]);
  return debounced;
}

export function useNow(intervalMs = 30000): number {
  const [now, setNow] = useState(() => Date.now());
  const tick = useCallback(() => setNow(Date.now()), []);
  useEffect(() => {
    const id = setInterval(tick, intervalMs);
    return () => clearInterval(id);
  }, [intervalMs, tick]);
  return now;
}
