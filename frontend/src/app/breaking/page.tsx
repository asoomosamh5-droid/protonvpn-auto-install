"use client";

import { Suspense } from "react";
import { Zap } from "lucide-react";

import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function BreakingPage() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Zap} tone="destructive" title={t("nav_breaking")} subtitle={t("page_breaking_subtitle")} />
      <Suspense fallback={<LoadingState />}>
        <NewsFeed presetBreaking />
      </Suspense>
    </div>
  );
}
