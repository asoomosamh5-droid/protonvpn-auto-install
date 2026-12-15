"use client";

import { Suspense } from "react";
import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { useI18n } from "@/lib/i18n";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_middleEast")}</h1>
      <Suspense fallback={<LoadingState />}>
        <NewsFeed preset={{ region_class: "middle_east" }} />
      </Suspense>
    </div>
  );
}
