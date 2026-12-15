"use client";

import { SocialFeed } from "@/components/feed/social-feed";
import { MonitoringRules } from "@/components/feed/monitoring-rules";

export default function SocialPage() {
  return (
    <div className="space-y-8">
      <SocialFeed />
      <MonitoringRules />
    </div>
  );
}
