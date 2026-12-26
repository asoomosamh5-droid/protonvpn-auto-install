"use client";

import { Suspense } from "react";
import { Globe } from "lucide-react";

import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Globe} title={t("nav_world")} subtitle={t("page_world_subtitle")} />
      <Suspense fallback={<LoadingState />}>
        <NewsFeed preset={{ sort: "fetched_desc" }} />
      </Suspense>
    </div>
  );
}
