"use client";

import { Suspense } from "react";
import { History } from "lucide-react";

import { EventTimeline } from "@/components/feed/event-timeline";
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";

export default function EventsPage() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={History} title={t("nav_events")} subtitle={t("tagline")} />
      <Suspense fallback={<LoadingState />}>
        <EventTimeline />
      </Suspense>
    </div>
  );
}
