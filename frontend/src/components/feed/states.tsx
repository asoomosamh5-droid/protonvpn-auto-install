"use client";

import { useEffect, useRef } from "react";

import { SearchX, ShieldAlert } from "lucide-react";  // Batch 78: auto-retry

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

export function LoadingState({ rows = 5 }: { rows?: number }) {
  return (
    <div className="space-y-3" aria-busy="true" role="status">
      {Array.from({ length: rows }).map((_, i) => (
        <Card key={i} className="overflow-hidden p-4">
          <div className="h-4 w-3/4 rounded bg-muted bg-gradient-to-l from-transparent via-white/10 to-transparent bg-[length:200%_100%] animate-pulse" />
          <div className="mt-2 h-3 w-1/2 rounded bg-muted animate-pulse" />
          <div className="mt-3 h-3 w-full rounded bg-muted animate-pulse" />
          <div className="mt-3 flex gap-2">
            <div className="h-5 w-16 rounded-full bg-muted animate-pulse" />
            <div className="h-5 w-20 rounded-full bg-muted animate-pulse" />
          </div>
        </Card>
      ))}
    </div>
  );
}

export function ErrorState({ onRetry }: { onRetry?: () => void }) {
  const { t } = useI18n();
  // Batch 78: auto-retry every 6s while mounted. The usual cause is the
  // free-tier backend waking from sleep or restarting — the page must
  // recover by itself instead of waiting for a manual button press.
  const retryRef = useRef(onRetry);
  retryRef.current = onRetry;
  useEffect(() => {
    const id = window.setInterval(() => retryRef.current?.(), 6000);
    return () => window.clearInterval(id);
  }, []);
  return (
    <Card className="surface-card p-8 text-center space-y-3">
      <ShieldAlert className="mx-auto h-8 w-8 text-destructive/70" aria-hidden="true" />
      <p className="text-destructive font-semibold">{t("errorTitle")}</p>
      <p className="text-sm text-muted-foreground animate-pulse">{t("errorReconnecting")}</p>  {/* Batch 78 */}
      {onRetry && (
        <Button variant="outline" onClick={onRetry}>
          {t("retry")}
        </Button>
      )}
    </Card>
  );
}

export function EmptyState({ message }: { message?: string }) {
  const { t } = useI18n();
  return (
    <Card className="surface-card border-dashed p-8 text-center text-muted-foreground">
      <SearchX className="mx-auto mb-2 h-8 w-8 text-primary/40" aria-hidden="true" />
      {message ?? t("empty")}
    </Card>
  );
}

export function Pagination({
  page, total, size, onChange,
}: {
  page: number; total: number; size: number; onChange: (p: number) => void;
}) {
  const { t, lang } = useI18n();
  const pages = Math.max(1, Math.ceil(total / size));
  const num = (n: number) => new Intl.NumberFormat(lang === "ar" ? "ar" : "en").format(n);
  return (
    <div className="flex items-center justify-center gap-3 pt-2">
      <Button variant="outline" size="sm" disabled={page <= 1} onClick={() => onChange(page - 1)}>
        {t("previous")}
      </Button>
      <span className="text-sm text-muted-foreground">
        {t("page")} {num(page)} {t("of")} {num(pages)}
      </span>
      <Button variant="outline" size="sm" disabled={page >= pages} onClick={() => onChange(page + 1)}>
        {t("next")}
      </Button>
    </div>
  );
}

export function cx(...parts: Array<string | false | undefined>) {
  return cn(...parts);
}
