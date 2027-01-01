"use client";

// Batch 82: /news is now the single merged news hub ("الأخبار") —
// Yemen, Middle East and World live here as tabs. The old /yemen,
// /middle-east and /world routes redirect here (?tab=...), and
// NewsFeed preserves the tab param across its filter URL syncs.
// The feed remounts per tab (key) so presets apply cleanly.

import { Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Globe, Globe2, Images, MapPin, Newspaper, Share2 } from "lucide-react";  // Batch 83/84: +Share2 +Images

import { NewsFeed } from "@/components/feed/news-feed";
import { MonitoringRules } from "@/components/feed/monitoring-rules";  // Batch 83: social tab
import { SocialFeed } from "@/components/feed/social-feed";  // Batch 83: social monitoring merged here
import { MediaGallery } from "@/components/feed/media-gallery";  // Batch 84: media center merged here
import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

type NewsTab = "all" | "yemen" | "middle-east" | "world" | "social" | "media";  // Batch 83/84: +social +media

function NewsWithTabs() {
  const { t } = useI18n();
  const sp = useSearchParams();
  const cc = (sp.get("country_code") || "").toUpperCase();
  const rc = sp.get("region_class") || "";
  const sort = sp.get("sort") || "";
  const raw = sp.get("tab") || "";
  const tab: NewsTab =
    raw === "yemen" || raw === "middle-east" || raw === "world" || raw === "social" || raw === "media" ? raw  // Batch 83/84
    : cc === "YE" ? "yemen"
    : rc === "middle_east" ? "middle-east"
    : sort === "fetched_desc" ? "world"
    : "all";
  const preset =
    tab === "yemen" ? { country_code: "YE" }
    : tab === "middle-east" ? { region_class: "middle_east" }
    : tab === "world" ? { sort: "fetched_desc" as const }
    : undefined;
  const tabs: { id: NewsTab; label: string; href: string; icon: typeof Newspaper }[] = [
    { id: "all", label: t("all"), href: "/news", icon: Newspaper },
    { id: "yemen", label: t("nav_yemen"), href: "/news?tab=yemen", icon: MapPin },
    { id: "middle-east", label: t("nav_middleEast"), href: "/news?tab=middle-east", icon: Globe2 },
    { id: "world", label: t("nav_world"), href: "/news?tab=world", icon: Globe },
    { id: "social", label: t("nav_social"), href: "/news?tab=social", icon: Share2 },  // Batch 83
    { id: "media", label: t("nav_media"), href: "/news?tab=media", icon: Images },  // Batch 84
  ];
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2" role="tablist" aria-label={t("nav_news")}>
        {tabs.map(({ id, label, href, icon: Icon }) => (
          <Link
            key={id}
            href={href}
            prefetch={false}
            role="tab"
            aria-selected={tab === id}
            className={cn(
              "inline-flex items-center gap-1.5 rounded-full border px-3.5 py-1.5 text-sm font-semibold transition",
              tab === id
                ? "border-amber-400/70 bg-amber-400/15 text-amber-200"
                : "border-white/10 bg-white/5 text-zinc-300 hover:border-white/25 hover:text-white",
            )}
          >
            <Icon className="h-4 w-4" />
            {label}
          </Link>
        ))}
      </div>
      {tab === "media" ? (  // Batch 84: media center tab
        <MediaGallery />
      ) : tab === "social" ? (
        <div className="space-y-8">
          <SocialFeed />
          <MonitoringRules />
        </div>
      ) : (
        <NewsFeed key={tab} preset={preset} />
      )}
    </>
  );
}

export default function NewsPage() {
  const { t } = useI18n();
  return (
    <div className="page-shell">
      <PageHeader icon={Newspaper} title={t("nav_news")} subtitle={t("tagline")} />
      <Suspense fallback={<LoadingState />}>
        <NewsWithTabs />
      </Suspense>
    </div>
  );
}
