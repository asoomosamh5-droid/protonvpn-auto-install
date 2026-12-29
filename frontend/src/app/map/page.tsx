"use client";

import { TacticalLayout } from "@/components/tactical-layout";
import dynamic from "next/dynamic";

/* MapLibre is heavy (~200kB+): load the intelligence map as a separate
   client chunk so the route shell renders instantly (Part 29 perf). */
const IntelMap = dynamic(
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

export default function MapPage() {
  return (
    <TacticalLayout>
      <div className="min-h-[60vh]">
        <IntelMap compact />
      </div>
    </TacticalLayout>
  );
}