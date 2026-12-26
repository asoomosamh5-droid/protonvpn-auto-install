"use client";

import { Suspense } from "react";
import { MapPin } from "lucide-react";

import { NewsFeed } from "@/components/feed/news-feed";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function Page() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={MapPin} title={t("nav_yemen")} subtitle={t("page_yemen_subtitle")} />
      <Suspense fallback={<LoadingState />}>
        <NewsFeed preset={{ country_code: "YE", region_class: "yemen" }} />
      </Suspense>
    </div>
  );
}
