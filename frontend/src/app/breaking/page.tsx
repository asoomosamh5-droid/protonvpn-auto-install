"use client";

import { Suspense } from "react";
import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { useI18n } from "@/lib/i18n";

export default function BreakingPage() {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight text-destructive">
        {t("nav_breaking")}
      </h1>
      <Suspense fallback={<LoadingState />}>
        <NewsFeed presetBreaking />
      </Suspense>
    </div>
  );
}
