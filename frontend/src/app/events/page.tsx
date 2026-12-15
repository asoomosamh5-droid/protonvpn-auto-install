"use client";

import { Suspense } from "react";
import { EventTimeline } from "@/components/feed/event-timeline";
import { LoadingState } from "@/components/feed/states";
import { useI18n } from "@/lib/i18n";

export default function EventsPage() {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_events")}</h1>
      <Suspense fallback={<LoadingState />}>
        <EventTimeline />
      </Suspense>
    </div>
  );
}
