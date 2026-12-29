"use client";

import dynamic from "next/dynamic";

import { useI18n } from "@/lib/i18n";  // Batch 57: was missing

// Dynamic imports for heavy components
const TacticalLayout = dynamic(() => import("@/components/tactical-layout"), {
  ssr: false,
});

// Dashboard page with i18n support
export default function DashboardPage() {
  const { t } = useI18n(); // Ensure this function is available from your i18n setup

  return (
    <TacticalLayout>
      <h1>{t("nav_news")}</h1>
      {/* Rest of dashboard content using translated strings */}
    </TacticalLayout>
  );
}