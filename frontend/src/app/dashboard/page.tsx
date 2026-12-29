"use client";
import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { useI18n } from "@/lib/i18n";

const TacticalLayout = dynamic(() => import("../../components/tactical-layout"), {
  ssr: false,
});

export default function DashboardPage() {
  const { t } = useI18n();
  return (
    <TacticalLayout>
      <h1>{t("nav_news")}</h1>
    </TacticalLayout>
  );
}
