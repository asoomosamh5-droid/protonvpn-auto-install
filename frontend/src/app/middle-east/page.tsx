"use client";

import { Suspense } from "react";
import { Globe2 } from "lucide-react";

import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Globe2} title={t("nav_middleEast")} subtitle={t("page_middle_east_subtitle")} />
      <Suspense fallback={<LoadingState />}>
        <NewsFeed preset={{ region_class: "middle_east" }} />
      </Suspense>
    </div>
  );
}
