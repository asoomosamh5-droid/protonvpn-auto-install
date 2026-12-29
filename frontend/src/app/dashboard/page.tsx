"use client";

import dynamic from "next/dynamic";
import { useI18n } from "@/lib/i18n"; 

// استيراد المكون بشكل صحيح
const TacticalLayout = dynamic(
  () => import("../components/tactical-layout").then((mod) => mod.TacticalLayout),
  { ssr: false }
);

// Dashboard page with i18n support
export default function DashboardPage() {
  const { t } = useI18n(); 

  return (
    <TacticalLayout>
      <h1>{t("nav_news")}</h1>
    </TacticalLayout>
  );
}