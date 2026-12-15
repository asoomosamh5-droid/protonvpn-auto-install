"use client";

import { Suspense } from "react";
import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { useI18n } from "@/lib/i18n";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_threats")}</h1>
      <Suspense fallback={<LoadingState />}>
        <NewsFeed preset={{ sort: "threat_desc" }} />
      </Suspense>
    </div>
  );
}
