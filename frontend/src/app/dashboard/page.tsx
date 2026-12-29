"use client";
import { useEffect } from "react";
import dynamic from "next/dynamic";
import { useI18n } from "@/lib/i18n";
import { TacticalLayout } from "../../components/tactical-layout";

export default function DashboardPage() {
  const { t } = useI18n();
  return (
    <TacticalLayout>
      <h1>{t("nav_news")}</h1>
    </TacticalLayout>
  );
}
