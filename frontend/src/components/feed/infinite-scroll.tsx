"use client";

import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";

/**
 * Batch 89: platform-wide continuous-scroll sentinel (same pattern as
 * the news feed). Rendered at a list's end: when it nears the viewport
 * it calls onLoadMore so the next page appends automatically — no
 * page-flipping anywhere. A quiet button remains as fallback for
 * keyboard/touch users. The effect re-arms whenever `shown` grows, so
 * short lists keep filling until the viewport is covered.
 */
export function InfiniteSentinel({
  hasNext,
  loading,
  shown = 0,
  total,
  onLoadMore,
}: {
  hasNext: boolean;
  loading: boolean;
  shown?: number;
  total?: number;
  onLoadMore: () => void;
}) {
  const { t } = useI18n();
  const ref = useRef<HTMLDivElement | null>(null);
  const cbRef = useRef(onLoadMore);
  cbRef.current = onLoadMore;
  const enabled = hasNext && !loading;

  useEffect(() => {
    const el = ref.current;
    if (!el || !enabled) return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) cbRef.current();
      },
      { rootMargin: "600px 0px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [enabled, shown, total]);

  if (!hasNext) {
    return shown > 0 ? (
      <p className="pt-2 text-center text-[11px] text-muted-foreground">{t("listEnd")}</p>
    ) : null;
  }
  return (
    <div ref={ref} className="flex flex-col items-center gap-2 pt-3">
      {loading && <p className="text-xs text-muted-foreground">{t("loading")}</p>}
      <Button variant="outline" size="sm" disabled={loading} onClick={() => cbRef.current()}>
        {t("loadMore")}
      </Button>
    </div>
  );
}
