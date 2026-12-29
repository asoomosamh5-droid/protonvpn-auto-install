"use client";

import { TacticalLayout } from "@/components/tactical-layout";
import dynamic from "next/dynamic";
import { useState } from "react";
import { useI18n } from "@/lib/i18n";

const SocialMap = dynamic(
  () => import("@/components/feed/intel-map").then((m) => m.IntelMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[60vh] items-center justify-center rounded-xl border bg-card text-sm text-muted-foreground" role="status">
        …
      </div>
    ),
  },
);

export default function SocialPage() {
  const { t } = useI18n();
  const [view, setView] = useState<"map" | "list">("map");

  return (
    <TacticalLayout>
      <div className="min-h-screen flex flex-col">
        <h1 className="tac-heading-2 text-2xl mb-4">
          {t("nav_social")}
        </h1>
        <p className="tac-caption mb-4">
          {t("dash_flash")}
        </p>
        <div className="tac-map-frame">  {/* Batch 59: definite height, was collapsing */}
          <SocialMap compact overlayClassName="tac-map-overlay" />  // Batch 57: name/prop fix
        </div>
        <div className="tac-panel tac-panel-height-96 mt-4">
          <div className="tac-panel-header">
            <h2 className="tac-panel-title">متابعون حاليون</h2>
          </div>
          <div className="tac-panel-body">
            <div className="space-y-2 max-h-64 overflow-y-auto">
              {/* Sample social items in tactical style */}
              <div className="tac-panel tac-panel-hover cursor-pointer p-3 rounded border-t-2" style={{ borderColor: "#ff6b6b" }}>
                <span className="tac-badge tac-badge-critical">حرج</span>
                <span className="truncate w-48 line-clamp-1" dir="auto">
                  حادث على الحدود - مشاركة فورية
                </span>
              </div>
              <div className="tac-panel tac-panel-hover cursor-pointer p-3 rounded border-t-2" style={{ borderColor: "#00ff88" }}>
                <span className="tac-badge tac-badge-high">مرتفع</span>
                <span className="truncate w-48 line-clamp-1" dir="auto">
                  مناورة عسكرية Joint Drill
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </TacticalLayout>
  );
}