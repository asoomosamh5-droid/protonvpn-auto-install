"use client";

import { Suspense } from "react";
import { Newspaper } from "lucide-react";

import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function NewsPage() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Newspaper} title={t("nav_news")} subtitle={t("tagline")} />
      <Suspense fallback={<LoadingState />}>
        <NewsFeed />
      </Suspense>
    </div>
  );
}
