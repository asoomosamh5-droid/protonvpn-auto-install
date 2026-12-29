"use client";

import { useEffect, useState, type ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useQueryClient } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import {
  Activity,
  ArrowLeft,
  Clock3,
  MapPin,
  Newspaper,
  Play,
  Tv,
  Users,
  Video,
  Zap,
} from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { IntelMap } from "@/components/feed/intel-map";
import type { GlobeRange } from "@/components/feed/globe-map";

// Batch 21: 3D globe (three-globe) as the command-screen centerpiece.
// Lazy client-only chunk; any failure falls back to the 2D IntelMap.
const GlobeMap = dynamic(
  () => import("@/components/feed/globe-map").then((m) => m.GlobeMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full items-center justify-center font-mono text-[10px] tracking-[0.3em] text-muted-foreground" dir="ltr">
        INITIALIZING GLOBE…
      </div>
    ),
  }
);
import { LIVE_CHANNELS } from "@/components/feed/live-tv";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { AuthedImg } from "@/components/feed/authed-img";
import { CameraViewer } from "@/components/feed/camera-viewer";
import { GlobePointPopup } from "@/components/feed/globe-point-popup";  // Batch 56
import { api, ApiError, type CameraItem, type DashboardStats, type NewsArticle, type MapPoint } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo, type UiLang } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Batch 15 — OPS WALL (inspired by Palantir Gotham / World Monitor
 * command displays): Yemen theater bar, then a mosaic grid — intel
 * feed rail, a BIG central tactical map, flash traffic + system
 * status — and a bottom strip with live broadcast, real surveillance
 * snapshots and indicator charts. HUD panels with corner brackets.
 */

type FilterKey = "all" | "yemen" | "breaking" | "mideast" | "world" | "bookmarks";

const FILTERS: { key: FilterKey; label: DictKey }[] = [
  { key: "all", label: "nav_news" },
  { key: "yemen", label: "nav_yemen" },
  { key: "breaking", label: "nav_breaking" },
  { key: "mideast", label: "nav_middleEast" },
  { key: "world", label: "nav_world" },
  { key: "bookmarks", label: "nav_bookmarks" },
];

/**
 * Batch 18 — Yemen purity v2. The backend matcher fix stops NEW
 * miscategorisation, but rows ingested under the old substring bug
 * carry a bare 2-letter code as geo_matched_country ("YE" matched
 * inside "yesterday") — that fingerprint is dropped here, along with
 * region/location country disagreements.
 */
const YEMEN_TOKENS_AR = [
  "اليمن", "صنعاء", "عدن", "تعز", "الحديدة", "المكلا", "مأرب", "صعدة",
  "ذمار", "لحج", "حجة", "الحوثي", "الحوثيين", "المهرة", "سيئون", "عتق",
  "زنجبار", "الغيضة", "الحوطة",
];
const YEMEN_WORDS_EN = new Set([
  "yemen", "yemeni", "sanaa", "aden", "taiz", "hodeidah", "mukalla",
  "marib", "saada", "dhamar", "ibb", "lahij", "hajjah", "houthi",
  "houthis", "sayun", "ataq", "zinjibar", "ghaydah",
]);

/** Batch 25: demonstrable Yemen relevance in the visible text.
 * Batch 24 screenshot: a Chilean letter about the Mapocho river
 * ("El día después de mañana", La Tercera) topped the Yemen strip —
 * it passed country/region signals without mentioning Yemen at all.
 * The rail/hero now require an explicit Yemen mention (title or
 * summary, AR or EN) or a verified Yemen city location. */
function yemenMentioned(a: NewsArticle, parts: (string | null | undefined)[]): boolean {
  const hay = parts.filter(Boolean).join(" ").toLowerCase();
  if (!hay) return false;
  if (YEMEN_TOKENS_AR.some((t) => hay.includes(t))) return true;
  const words = new Set(hay.split(/[^a-z']+/).filter(Boolean));
  for (const w of YEMEN_WORDS_EN) if (words.has(w)) return true;
  return hay.includes("al-mahra") || hay.includes("al mahra") || hay.includes("sana'a");
}

function yemenClean(a: NewsArticle): boolean {
  const code = a.country?.code?.toUpperCase();
  if (a.country && code && code !== "YE") return false;
  // Batch 23: region_class is derived from the SOURCE country at
  // ingest, so a Reuters/AP Yemen story carries "international" —
  // rejecting on it starved the rail. With country=YE assigned by
  // the gazetteer, country wins; region only gates country-less rows.
  if (!a.country && a.region_class && a.region_class !== "yemen") return false;
  if (a.location && a.country && a.location.country_id != null && a.location.country_id !== a.country.id) return false;
  const m = (a.geo_matched_country ?? "").trim();
  if (m.length === 1 || m.length === 2) {
    // Bare-code fingerprint of the pre-fix pollution ("YE" inside
    // "yesterday") — unless a Yemen city location corroborates it.
    const corroborated =
      a.location?.country_id != null && a.country != null && a.location.country_id === a.country.id;
    if (!corroborated) return false;
  }
  // Batch 25 v4 required a mention OR a Yemen location; the
  // Batch 26 screenshot proved the location exemption still admits
  // the Chilean Mapocho letter (its content matched a Yemeni city).
  // v5: the HEADLINE itself must signal Yemen, or a Yemen-located
  // article must at least mention Yemen in its summary.
  const locatedYemen =
    a.location?.country_id != null && a.country != null && a.location.country_id === a.country.id;
  const titleHit = yemenMentioned(a, [a.title, a.title_ar]);
  const summaryHit = yemenMentioned(a, [a.summary, a.summary_ar]);
  if (!titleHit && !(locatedYemen && summaryHit)) return false;
  return true;
}

/** Batch 23: both backend doors to Yemen rows (country + region
 * class), merged/deduped, guard-filtered once — shared by the hero
 * strip and the intel rail so they can never disagree/starve
 * independently. */
async function fetchYemenClean(): Promise<NewsArticle[]> {
  const [byCountry, byRegion] = await Promise.allSettled([
    api.getNews({ country_code: "YE", sort: "date_desc", size: 100 }),
    api.getNews({ region_class: "yemen", sort: "date_desc", size: 100 }),
  ]);
  const merged = new Map<number, NewsArticle>();
  for (const r of [byCountry, byRegion]) {
    if (r.status === "fulfilled") {
      for (const a of r.value.items ?? []) merged.set(a.id, a);
    }
  }
  return [...merged.values()]
    .filter(yemenClean)
    .sort((x, y) =>
      (y.published_at ?? y.fetched_at ?? "").localeCompare(x.published_at ?? x.fetched_at ?? ""),
    );
}

async function fetchFilter(f: FilterKey): Promise<NewsArticle[]> {
  switch (f) {
    case "yemen":
      // Batch 23: shared merged fetch (country + region doors),
      // guard-filtered, then sliced for the rail.
      return (await fetchYemenClean()).slice(0, 14);
    case "breaking":
      return (await api.getNews({ is_breaking: true, sort: "date_desc", size: 14 })).items ?? [];
    case "mideast":
      return (await api.getNews({ region_class: "middle_east", sort: "date_desc", size: 14 })).items ?? [];
    case "world":
      return (await api.getNews({ region_class: "international", sort: "date_desc", size: 14 })).items ?? [];
    case "bookmarks":
      return (await api.listBookmarks(1, 14)).items ?? [];
    default:
      return (await api.getNews({ sort: "date_desc", size: 14 })).items ?? [];
  }
}

function articleTitle(a: NewsArticle, lang: UiLang): string {
  return (lang === "ar" && a.title_ar) || a.title;
}

function countryLabel(a: NewsArticle, lang: UiLang): string | null {
  if (!a.country) return null;
  return lang === "ar" ? a.country.name_ar || a.country.name_en : a.country.name_en;
}

function UtcClock() {
  const MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"];
  const DAYS = ["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"];
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const p2 = (n: number) => String(n).padStart(2, "0");
  return (
    <span dir="ltr">
      {DAYS[now.getUTCDay()]}, {p2(now.getUTCDate())} {MONTHS[now.getUTCMonth()]} {now.getUTCFullYear()} · {p2(now.getUTCHours())}:{p2(now.getUTCMinutes())}:{p2(now.getUTCSeconds())} UTC
    </span>
  );
}

function HudPanel({
  title,
  kicker,
  icon: Icon,
  href,
  className,
  children,
}: {
  title: string;
  kicker?: string;
  icon: typeof Zap;
  href?: string;
  className?: string;
  children: ReactNode;
}) {
  const { t } = useI18n();
  return (
    <section className={cn("surface-card mil-panel relative flex h-full flex-col", className)}>
      <header className="flex shrink-0 items-center justify-between gap-2 border-b border-primary/15 bg-primary/5 px-3 py-2">
        <h2 className="flex min-w-0 items-center gap-2 text-[13px] font-black tracking-tight">
          <Icon className="h-4 w-4 shrink-0 text-primary" />
          <span className="truncate">{title}</span>
          {kicker && (
            <span className="hidden shrink-0 font-mono text-[8px] font-bold tracking-[0.3em] text-muted-foreground sm:inline" dir="ltr">
              {kicker}
            </span>
          )}
        </h2>
        {href && (
          <Link href={href} className="inline-flex shrink-0 items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
            {t("all")}
            <ArrowLeft className="h-3 w-3" />
          </Link>
        )}
      </header>
      {children}
    </section>
  );
}

function NewsRow({ article, lang }: { article: NewsArticle; lang: UiLang }) {
  const threat = article.threat_level;
  const country = countryLabel(article, lang);
  return (
    <Link
      href={`/news/${article.id}`}
      className={cn(
        "group -mx-1 flex items-start gap-2.5 rounded-[3px] border-s-2 border-transparent px-2 py-2.5 transition-colors hover:bg-primary/5",
        threat === "CRITICAL" && "border-s-red-500",
        threat === "HIGH" && "border-s-orange-400",
        threat === "MEDIUM" && "border-s-amber-400",
        threat === "LOW" && "border-s-primary/60",
      )}
      aria-label={articleTitle(article, lang)}
    >
      {article.thumbnail_url ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={article.thumbnail_url} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.display = "none"; }} className="h-14 w-20 shrink-0 rounded-[3px] object-cover ring-1 ring-border/60" />
      ) : null}
      <div className="min-w-0 flex-1">
        <h3 className="line-clamp-2 text-[13px] font-bold leading-snug group-hover:text-primary" dir="auto">
          {articleTitle(article, lang)}
        </h3>
        <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 font-mono text-[10px] text-muted-foreground">
          {article.source && <span dir="auto">{article.source.name}</span>}
          {article.published_at && (
            <span className="inline-flex items-center gap-1">
              <Clock3 className="h-3 w-3" />
              <time>{timeAgo(article.published_at, lang)}</time>
            </span>
          )}
          {country && <span dir="auto">{country}</span>}
          {article.is_breaking && (
            <span className="inline-flex items-center gap-1 font-bold text-destructive">
              <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-destructive" aria-hidden="true" />
              {lang === "ar" ? "عاجل" : "FLASH"}
            </span>
          )}
        </p>
      </div>
    </Link>
  );
}

function StatusRow({ healthy, label }: { healthy: boolean | null; label: string }) {
  const { t } = useI18n();
  const color = healthy === null ? "bg-muted-foreground/50" : healthy ? "bg-success" : "bg-destructive";
  const text = healthy === null ? "—" : healthy ? t("health_healthy") : t("health_unhealthy");
  const txtColor = healthy === null ? "text-muted-foreground" : healthy ? "text-success" : "text-destructive";
  return (
    <div className="flex items-center gap-1.5 text-[11px]" title={label}>
      <span className={cn("h-2 w-2 shrink-0 rounded-[1px]", color)} />
      <span className={cn("font-mono tabular-nums", txtColor)}>{text}</span>
      <span className="truncate text-muted-foreground">{label}</span>
    </div>
  );
}

function OperationalStatus({
  stats,
  health,
  ready,
  lang,
  t,
}: {
  stats: DashboardStats;
  health: { status: string; environment: string } | null;
  ready: { status: string; checks: { name: string; healthy: boolean; detail: string }[] } | null;
  lang: UiLang;
  t: (key: DictKey) => string;
}) {
  const activeSources = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;
  const dbHealthy = ready?.checks.find((c) => c.name === "database")?.healthy ?? null;
  const redisHealthy = ready?.checks.find((c) => c.name === "redis")?.healthy ?? null;
  const backendOk = health?.status === "ok";
  const pct = stats.total_sources ? Math.min(100, Math.round((activeSources / stats.total_sources) * 100)) : 0;

  return (
    <section className="surface-card mil-panel relative p-4">
      <div className="mb-3 flex items-center justify-between">
        <h2 className="flex items-center gap-1.5 text-sm font-black">
          <Activity className="h-4 w-4 text-primary" />
          {t("health_title")}
        </h2>
        <Link href="/system-health" className="inline-flex items-center gap-1 font-mono text-[10px] font-bold tracking-wider text-primary hover:underline">
          {t("js_details")}
          <ArrowLeft className="h-3 w-3" />
        </Link>
      </div>
      <div className="space-y-1">
        <StatusRow healthy={backendOk} label={t("health_title")} />
        <StatusRow healthy={dbHealthy} label={t("health_db")} />
        <StatusRow healthy={redisHealthy} label={t("health_redis")} />
      </div>
      <div className="mt-3 border-t border-border/50 pt-3">
        <div className="flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_activeSources")}</span>
          <Badge variant="secondary">{activeSources} / {stats.total_sources}</Badge>
        </div>
        <div className="mt-1.5 h-1.5 overflow-hidden rounded-[2px] bg-accent/60" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
          <div className="h-full rounded-[2px] bg-gradient-to-r from-primary to-success transition-all duration-700" style={{ width: `${pct}%` }} />
        </div>
        <div className="mt-2.5 flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_lastSuccess")}</span>
          <span className="num font-mono text-primary">
            {stats.last_successful_collection
              ? `${formatDate(stats.last_successful_collection, lang)} (${timeAgo(stats.last_successful_collection, lang)})`
              : t("never")}
          </span>
        </div>
        <div className="mt-1.5 flex items-center justify-between text-[11px]">
          <span className="text-muted-foreground">{t("dash_recentFailed")}</span>
          <Badge variant={stats.failed_jobs_24h > 20 ? "destructive" : "secondary"}>
            {formatNumber(stats.failed_jobs_24h, lang)}
          </Badge>
        </div>
      </div>
    </section>
  );
}

export default function DashboardPage() {
  const { t, lang } = useI18n();
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [yemenHero, setYemenHero] = useState<NewsArticle[]>([]);
  const [health, setHealth] = useState<{ status: string; environment: string } | null>(null);
  const [ready, setReady] = useState<{ status: string; checks: { name: string; healthy: boolean; detail: string }[] } | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<FilterKey>("yemen");
  const [news, setNews] = useState<NewsArticle[]>([]);
  const [newsLoading, setNewsLoading] = useState(true);
  const [newsError, setNewsError] = useState(false);
  const [reloadTick, setReloadTick] = useState(0);
  const [flashNews, setFlashNews] = useState<NewsArticle[]>([]);
  const [cameras, setCameras] = useState<CameraItem[]>([]);
  const [camLoading, setCamLoading] = useState(true);
  const [liveIdx, setLiveIdx] = useState(0);
  const [globeFailed, setGlobeFailed] = useState(false);
  const [globeError, setGlobeError] = useState<string | null>(null);
  const [globeRetry, setGlobeRetry] = useState(0);
  const [globeRange, setGlobeRange] = useState<GlobeRange>("all");
  // Batch 31: bottom trio becomes dock-toggled floating popups (xl).
  const [openPanel, setOpenPanel] = useState<"live" | "cams" | "insights" | "intel" | "status" | null>(null);
  const [liveVideoId, setLiveVideoId] = useState<string | null | undefined>(undefined);
  const [viewingCam, setViewingCam] = useState<CameraItem | null>(null);
  const [pickedPoint, setPickedPoint] = useState<MapPoint | null>(null);  // Batch 56
  const handlePointPick = (p: MapPoint) => {
    const cam = (p as { _camera?: CameraItem })._camera;
    if (p.kind === "camera" && cam) { setViewingCam(cam); return; }
    setPickedPoint(p);
  };  // Batch 42 live viewer  // Batch 40: undefined=poster, null=offline, string=embed id
  const router = useRouter();
  const queryClient = useQueryClient();

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [s, y] = await Promise.all([
          api.getStats(),
          fetchYemenClean().catch(() => [] as NewsArticle[]),
        ]);
        if (!cancelled) {
          setStats(s);
          setYemenHero(y.slice(0, 20));
        }
      } catch (e) {
        if (!cancelled) {
          const status = e instanceof ApiError ? e.status : 0;
          if (status === 401 || status === 403) {
            setError("auth-required");
          } else {
            setError("فشل تحميل بيانات لوحة التحكم");
          }
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [h, r] = await Promise.all([api.getHealth(), api.getHealthReady()]);
        if (!cancelled) {
          setHealth(h);
          setReady(r);
        }
      } catch { /* keep existing */ }
    })();
    return () => { cancelled = true; };
  }, []);

  // On-demand intel: refetch whenever the segmented filter changes.
  useEffect(() => {
    let cancelled = false;
    setNewsLoading(true);
    setNewsError(false);
    fetchFilter(filter)
      .then((items) => { if (!cancelled) setNews(items); })
      .catch(() => {
        if (!cancelled) {
          setNews([]);
          setNewsError(true);
        }
      })
      .finally(() => { if (!cancelled) setNewsLoading(false); });
    return () => { cancelled = true; };
  }, [filter, reloadTick]);

  // Flash traffic rail (latest breaking).
  useEffect(() => {
    let cancelled = false;
    fetchFilter("breaking")
      .then((items) => { if (!cancelled) setFlashNews(items.slice(0, 6)); })
      .catch(() => { /* rail stays empty silently */ });
    return () => { cancelled = true; };
  }, []);

  // Surveillance snapshots (HK TD refreshes every ~2 min server-side.
  // Batch 39: no ?v= cache-busting — unique URLs per minute got the
  // origin to throttle the popup mosaic to black (the /cameras page
  // with raw URLs kept working).
  useEffect(() => {
    let cancelled = false;
    api.getCameras({ enabled_only: true, size: 100 })  // Batch 47: see ARGUS streams beyond page 1
      .then((r) => { if (!cancelled) { const all = r.items ?? []; all.sort((a, b) => Number(!!b.stream_url) - Number(!!a.stream_url)); setCameras(all.slice(0, 6)); } })  // Batch 43: video cameras lead the tile wall
      .catch(() => { /* panel shows empty state */ })
      .finally(() => { if (!cancelled) setCamLoading(false); });
    return () => { cancelled = true; };
  }, []);

  useEffect(() => {
    if (error === "auth-required") router.replace("/login");
  }, [error, router]);

  if (loading) return (
    <div className="mx-auto max-w-6xl py-12">
      <LoadingState rows={6} />
    </div>
  );
  if (error === "auth-required") return null;
  if (error) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;
  if (!stats) return <ErrorState onRetry={() => void queryClient.invalidateQueries()} />;

  const activeCount = stats.sources.filter((s) => s.is_active && s.sync_status === "ok").length;
  const heroTop = yemenHero[0];
  const liveCh = LIVE_CHANNELS[liveIdx] ?? LIVE_CHANNELS[0];
  const countryMax = Math.max(1, ...stats.by_country.slice(0, 5).map((c) => c.count));


  return (
    <div className="flex w-full flex-col gap-3 p-2.5 lg:p-3 xl:relative xl:h-[calc(100dvh-124px)] xl:min-h-[620px]">
      {/* THEATER 01 — Yemen strip (slim, reference proportions) */}
      <section className="hero-yemen surface-card relative flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 px-4 py-1.5 sm:px-5 xl:z-20">
        <span className="flex items-center gap-2">
          <MapPin className="h-4 w-4 shrink-0 text-amber-400" />
          <span className="text-xl font-black tracking-tight text-amber-300">{t("nav_yemen")}</span>
          <span className="font-mono text-[9px] font-bold tracking-[0.35em] text-amber-500/80" dir="ltr">YEMEN OPS</span>
        </span>
        {heroTop ? (
          <Link href={`/news/${heroTop.id}`} className="group min-w-0 flex-1 basis-64">
            <p className="line-clamp-1 text-[13px] font-bold leading-snug group-hover:text-amber-200" dir="auto">
              {articleTitle(heroTop, lang)}
            </p>
            <p className="flex flex-wrap items-center gap-x-2 font-mono text-[10px] text-muted-foreground">
              {heroTop.source && <span dir="auto">{heroTop.source.name}</span>}
              {heroTop.published_at && <span>{timeAgo(heroTop.published_at, lang)}</span>}
              {heroTop.is_breaking && <span className="font-bold text-red-400">BREAKING</span>}
            </p>
          </Link>
        ) : (
          <p className="min-w-0 flex-1 text-sm text-muted-foreground">{t("dash_yemen_sub")}</p>
        )}
        <span className="hidden shrink-0 items-center gap-2 lg:flex">
          <span className="font-mono text-[11px] font-bold tracking-wider text-foreground/90"><UtcClock /></span>
          <span className="bg-primary px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.2em] text-primary-foreground" dir="ltr">{globeFailed ? "2D" : "3D"}</span>
          <Link href="/map" className="chamfer inline-flex items-center gap-1 bg-primary/15 px-2 py-1 font-mono text-[10px] font-bold tracking-wider text-primary ring-1 ring-primary/40 transition-colors hover:bg-primary hover:text-primary-foreground">
            {t("dash_open_tacmap")}
            <ArrowLeft className="h-3.5 w-3.5" />
          </Link>
        </span>
        <Link
          href="/yemen"
          className="chamfer inline-flex shrink-0 items-center gap-1.5 bg-amber-500 px-3 py-1.5 text-xs font-black text-black transition-colors hover:bg-amber-400"
        >
          {t("dash_all_yemen")}
          <ArrowLeft className="h-3.5 w-3.5" />
        </Link>
      </section>

      {/* Batch 31 — panel dock: small buttons on the map's left edge;
          clicking one floats its window over the globe (exclusive). */}
      <div className="absolute left-3 top-1/2 z-40 hidden -translate-y-1/2 flex-col gap-2 xl:flex" role="tablist" aria-label="Panels">
        {([
          ["intel", Newspaper, t("dash_on_demand")],
          ["status", Zap, t("dash_flash")],
          ["live", Tv, t("nav_live_tv")],
          ["cams", Video, t("dash_webcams")],
          ["insights", Activity, t("dash_indicators")],
        ] as const).map(([key, Icon, label]) => (
          <button
            key={key}
            type="button"
            role="tab"
            aria-selected={openPanel === key}
            aria-label={label}
            title={label}
            onClick={() => setOpenPanel((cur) => (cur === key ? null : key))}
            className={cn(
              "flex h-11 w-11 items-center justify-center border backdrop-blur-md transition-colors",
              openPanel === key
                ? "border-primary bg-primary text-black"
                : "border-primary/40 bg-black/60 text-primary hover:bg-primary/25",
            )}
          >
            <Icon className="h-5 w-5" />
          </button>
        ))}
      </div>

      {/* OPS WALL GRID: intel rail | BIG tactical map | flash + status */}
      <div className="relative flex min-h-0 flex-col xl:absolute xl:inset-0 xl:block xl:flex-1">
        {/* START rail: on-demand intel feed */}
        <HudPanel title={t("dash_on_demand")} kicker="INTEL FEED" icon={Newspaper} href="/news" className={cn("order-2 z-20 mt-3 min-h-0 bg-card/85 backdrop-blur-md xl:mt-0 xl:h-auto xl:w-[320px]", openPanel === "intel" ? "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px] xl:z-30 xl:shadow-[0_0_50px_rgba(0,0,0,0.65)]" : "xl:hidden")}>
          <div className="grid grid-cols-3 gap-px border-b border-border/70 bg-border/70" role="tablist" aria-label={t("dash_on_demand")}>
            {FILTERS.map((f) => {
              const active = filter === f.key;
              const yemenChip = f.key === "yemen";
              return (
                <button
                  key={f.key}
                  type="button"
                  role="tab"
                  aria-selected={active}
                  onClick={() => setFilter(f.key)}
                  className={cn(
                    "px-2 py-2 text-[11px] font-bold transition-colors",
                    active
                      ? yemenChip
                        ? "bg-amber-500 text-black"
                        : "bg-primary text-primary-foreground"
                      : "bg-card text-muted-foreground hover:bg-accent hover:text-foreground",
                  )}
                >
                  {t(f.label)}
                </button>
              );
            })}
          </div>
          <div className="min-h-0 flex-1 overflow-y-auto px-2.5 py-1">
            {newsLoading ? (
              <LoadingState rows={5} />
            ) : newsError ? (
              <ErrorState onRetry={() => setReloadTick((n) => n + 1)} />
            ) : news.length === 0 ? (
              <EmptyState message={t("noResults")} />
            ) : (
              <div className="divide-y divide-border/50">
                {news.map((a) => (
                  <NewsRow key={a.id} article={a} lang={lang} />
                ))}
              </div>
            )}
          </div>
        </HudPanel>

        {/* CENTER: big tactical map */}
        <section className="order-1 surface-card mil-panel flex h-[440px] min-h-0 min-w-0 flex-col overflow-hidden xl:absolute xl:inset-0 xl:h-full xl:border-0 xl:bg-transparent xl:shadow-none" aria-label={t("nav_map")}>
          <div className="flex shrink-0 items-center gap-3 border-b border-primary/15 bg-primary/5 px-3 py-1.5 xl:hidden">
            <h2 className="flex min-w-0 items-center gap-2 text-[13px] font-black">
              <span className="h-1.5 w-1.5 shrink-0 animate-pulse rounded-full bg-red-500 shadow-[0_0_8px_hsl(358,78%,56%/0.9)]" aria-hidden="true" />
              <span className="truncate">{t("nav_map")}</span>
              <span className="hidden shrink-0 font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground md:inline" dir="ltr">GLOBAL SITUATION</span>
            </h2>
            <span className="mx-auto hidden font-mono text-[12px] font-bold tracking-[0.18em] text-foreground/90 lg:block">
              <UtcClock />
            </span>
            <span className="ms-auto flex shrink-0 items-center gap-1.5 lg:ms-0">
              <span className="bg-primary px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.2em] text-primary-foreground" dir="ltr">{globeFailed ? "2D" : "3D"}</span>
              <Link href="/map" className="chamfer inline-flex items-center gap-1 bg-primary/15 px-2.5 py-1 font-mono text-[10px] font-bold tracking-wider text-primary ring-1 ring-primary/40 transition-colors hover:bg-primary hover:text-primary-foreground">
                {t("dash_open_tacmap")}
                <ArrowLeft className="h-3 w-3" />
              </Link>
            </span>
          </div>
          <div className="relative min-h-0 flex-1">
            {globeFailed ? (
              <IntelMap compact overlayClassName="xl:start-[340px]" />
            ) : (
              <GlobeMap key={globeRetry} range={globeRange} onFallback={(r) => { setGlobeError(r ?? "UNKNOWN"); setGlobeFailed(true); }} onPointPick={handlePointPick} />
            )}
            {globeFailed && globeError && (
              <div className="absolute bottom-3 start-3 z-30 flex items-center gap-2 border border-red-500/50 bg-black/70 px-2 py-1 font-mono text-[9px] tracking-wider text-red-300 backdrop-blur-md" dir="ltr">
                <span className="max-w-[min(600px,78vw)] whitespace-normal break-words text-left">GLOBE OFFLINE: {globeError}</span>
                <button
                  type="button"
                  onClick={() => { setGlobeError(null); setGlobeFailed(false); setGlobeRetry((n) => n + 1); }}
                  className="shrink-0 bg-red-500/20 px-1.5 py-px font-bold text-red-200 transition-colors hover:bg-red-500/40"
                >
                  RETRY
                </button>
              </div>
            )}
          </div>
          <div className="flex shrink-0 flex-wrap items-center justify-center gap-x-4 gap-y-1 border-t border-primary/15 bg-black/40 px-3 py-1.5 font-mono text-[9px] font-bold tracking-[0.18em] text-muted-foreground xl:hidden">
            <span dir="ltr">LEGEND</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#d64545" }} />{lang === "ar" ? "حرج" : "CRITICAL"}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#e07b39" }} />{lang === "ar" ? "مرتفع" : "HIGH"}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#d9a441" }} />{lang === "ar" ? "متوسط" : "MEDIUM"}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#f59e0b" }} />{t("ai_events")}</span>
            <span className="inline-flex items-center gap-1.5"><span className="h-2 w-2 shrink-0 rounded-full" style={{ background: "#10b981" }} />{t("cam_cameras")}</span>
            <span className="ms-auto hidden font-mono text-[9px] tracking-[0.2em] xl:inline" dir="ltr">{globeFailed ? "2D FALLBACK // GLOBE OFFLINE" : "3D GLOBE // LIVE"}</span>
          </div>
        </section>

        {/* END rail: flash traffic + system status */}
        <div className={cn("order-3 z-20 mt-3 flex flex-col gap-3 xl:mt-0 xl:w-[300px]", openPanel === "status" ? "xl:fixed xl:left-[60px] xl:top-[206px] xl:bottom-[64px] xl:z-30 xl:shadow-[0_0_50px_rgba(0,0,0,0.65)]" : "xl:hidden")}>
          <HudPanel title={t("dash_flash")} kicker="FLASH TRAFFIC" icon={Zap} href="/breaking" className="min-h-0 flex-1">
            <div className="min-h-0 flex-1 overflow-y-auto px-2.5 py-1">
              {flashNews.length === 0 ? (
                <EmptyState message={t("noResults")} />
              ) : (
                <div className="divide-y divide-border/50">
                  {flashNews.map((a) => (
                    <NewsRow key={a.id} article={a} lang={lang} />
                  ))}
                </div>
              )}
            </div>
          </HudPanel>
          <div>
            <OperationalStatus stats={stats} health={health} ready={ready} lang={lang} t={t} />
          </div>
        </div>
      </div>

      {/* TIMELINE — reference scrubber strip; range chips drive the globe feed */}
      <div className="flex shrink-0 items-center gap-3 border-y border-primary/15 bg-black/40 px-3 py-1.5 xl:absolute xl:bottom-3 xl:end-3 xl:start-[64px] xl:border xl:border-primary/20 xl:bg-black/50 xl:backdrop-blur-md">
        <span className="shrink-0 font-mono text-[9px] font-bold tracking-[0.25em] text-muted-foreground" dir="ltr">TIMELINE</span>
        <div className="hidden flex-1 items-start justify-between md:flex" aria-hidden="true">
          {Array.from({ length: 25 }, (_, i) => (
            <span key={i} className="flex flex-col items-center gap-0.5">
              <span className={`block w-px ${i % 3 === 0 ? "h-2 bg-primary/60" : "h-1 bg-border/60"}`} />
              {i % 3 === 0 && <span className="font-mono text-[7px] leading-none text-muted-foreground">{String(i).padStart(2, "0")}</span>}
            </span>
          ))}
        </div>
        <span className="hidden shrink-0 items-center gap-2 font-mono text-[8px] font-bold tracking-wider text-muted-foreground xl:flex" dir="ltr">
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: "#d64545" }} />CRITICAL</span>
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: "#e07b39" }} />HIGH</span>
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: "#d9a441" }} />MEDIUM</span>
          <span className="inline-flex items-center gap-1"><span className="h-1.5 w-1.5 rounded-full" style={{ background: "#10b981" }} />CAM</span>
        </span>
        <span className="ms-auto flex shrink-0 gap-1 md:ms-0" role="tablist" aria-label="Globe time range">
          {(([
            ["24h", "24H"],
            ["7d", "7D"],
            ["all", "ALL"],
          ]) as [GlobeRange, string][]).map(([k, label]) => (
            <button
              key={k}
              type="button"
              role="tab"
              aria-selected={globeRange === k}
              onClick={() => setGlobeRange(k)}
              className={
                globeRange === k
                  ? "bg-primary px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.15em] text-primary-foreground"
                  : "border border-border/70 px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.15em] text-muted-foreground transition-colors hover:text-foreground"
              }
              dir="ltr"
            >
              {label}
            </button>
          ))}
        </span>
        <span className="ms-auto hidden shrink-0 items-center gap-2 md:ms-0 lg:flex" dir="ltr">
          <span className="font-mono text-[8px] font-bold tracking-[0.15em] text-muted-foreground">TIME</span>
          <input
            type="range"
            min={1}
            max={7}
            step={1}
            value={globeRange === "all" ? 7 : globeRange === "7d" ? 7 : Math.min(7, Math.max(1, Math.round(parseInt(globeRange, 10) / 24) || 1))}
            onChange={(e) => { const d = Number(e.target.value); setGlobeRange(d <= 1 ? "24h" : d >= 7 ? "7d" : (`${d * 24}h` as GlobeRange)); }}
            className="h-1 w-24 cursor-pointer accent-primary"
            aria-label="Timeline days"
          />
          <span className="font-mono text-[9px] font-bold tracking-[0.15em] text-muted-foreground">{globeRange === "all" ? "ALL" : globeRange.toUpperCase()}</span>
        </span>
      </div>

      {/* BOTTOM MOSAIC — LIVE NEWS | LIVE WEBCAMS | AI INSIGHTS (reference row) */}
      <div className="grid shrink-0 grid-cols-1 items-stretch gap-3 lg:grid-cols-3 xl:relative xl:z-20 xl:h-[192px]">
        <HudPanel
          title={t("nav_live_tv")}
          kicker="LIVE NEWS"
          icon={Tv}
          href="/live"
          className={cn(
            openPanel === "live"
              ? "xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-auto xl:max-h-[calc(100dvh-282px)] xl:w-[440px] xl:shadow-[0_0_50px_rgba(0,0,0,0.65)]"
              : "xl:hidden",
          )}
        >
          <div className="flex min-h-0 flex-1 flex-col p-3 pt-2">
            <div className="scrollbar-hide flex shrink-0 gap-1 overflow-x-auto pb-2" role="tablist" aria-label={t("nav_live_tv")}>
              {LIVE_CHANNELS.map((ch, idx) => (
                <button
                  key={ch.channelId}
                  type="button"
                  role="tab"
                  aria-selected={idx === liveIdx}
                  onClick={() => { setLiveIdx(idx); setLiveVideoId(undefined); }}
                  className={cn(
                    "shrink-0 border px-2 py-1 font-mono text-[9px] font-bold tracking-[0.12em] transition-colors",
                    idx === liveIdx
                      ? "border-destructive bg-destructive text-white"
                      : "border-border/60 text-muted-foreground hover:border-primary/50 hover:text-foreground",
                  )}
                >
                  <span dir="auto">{ch.name}</span>
                </button>
              ))}
            </div>
            <div className="scanlines relative h-[96px] w-full shrink-0 overflow-hidden rounded-[2px] border border-primary/20 bg-black xl:h-auto xl:aspect-video">
              {liveVideoId ? (
                <iframe
                  key={liveCh.channelId}
                  src={`https://www.youtube.com/embed/${liveVideoId}?autoplay=0`}
                  title={liveCh.name}
                  loading="lazy"
                  allow="autoplay; encrypted-media; picture-in-picture"
                  allowFullScreen
                  className="absolute inset-0 h-full w-full"
                  referrerPolicy="strict-origin-when-cross-origin"
                />
              ) : liveVideoId === null ? (
                <div className="flex h-full w-full flex-col items-center justify-center gap-1 bg-black px-3 text-center">
                  <span className="text-[11px] font-bold text-muted-foreground">{t("live_offline")}</span>
                  <a href={`https://www.youtube.com/channel/${liveCh.channelId}/live`} target="_blank" rel="noopener noreferrer" className="text-[11px] font-bold text-primary hover:underline">{t("live_openOnYouTube")}</a>
                </div>
              ) : (
                <button
                  type="button"
                  onClick={() => { void api.resolveLiveStream(liveCh.channelId).then((r) => setLiveVideoId(r.video_id)).catch(() => setLiveVideoId(null)); }}
                  className="flex h-full w-full flex-col items-center justify-center gap-1.5 bg-gradient-to-b from-primary/10 via-black to-black px-3 text-center"
                  aria-label={liveCh.name}
                >
                  <span className="flex h-11 w-11 items-center justify-center rounded-full border border-primary/50 bg-primary/15 text-primary shadow-[0_0_18px_hsl(var(--primary)/0.35)]">
                    <Play className="h-5 w-5" />
                  </span>
                  <span className="text-sm font-black" dir="auto">{liveCh.name}</span>
                  <span className="font-mono text-[9px] font-bold tracking-[0.3em] text-muted-foreground">
                    {lang === "ar" ? "اضغط لتشغيل البث المباشر" : "CLICK TO PLAY LIVE"}
                  </span>
                </button>
              )}
              <span className="pointer-events-none absolute end-2 top-2 inline-flex items-center gap-1 bg-black/70 px-1.5 py-0.5 font-mono text-[8px] font-bold tracking-[0.25em] text-red-300" dir="ltr">
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                LIVE
              </span>
            </div>
            <div className="mt-2 flex shrink-0 items-center gap-2 border-t border-border/60 pt-2">
              <span className="shrink-0 bg-destructive px-1.5 py-0.5 font-mono text-[8px] font-bold tracking-[0.2em] text-white">BREAKING</span>
              <span className="min-w-0 flex-1 truncate text-[11px] font-bold" dir="auto">
                {flashNews[0] ? articleTitle(flashNews[0], lang) : liveCh.name}
              </span>
              <a
                href={`https://www.youtube.com/channel/${liveCh.channelId}/live`}
                target="_blank"
                rel="noopener noreferrer"
                className="shrink-0 font-mono text-[9px] font-bold tracking-[0.18em] text-primary hover:underline"
              >
                {lang === "ar" ? "المصدر على يوتيوب" : "SOURCE ON YOUTUBE"}
              </a>
            </div>
          </div>
        </HudPanel>

        <HudPanel
          title={t("dash_webcams")}
          kicker="LIVE WEBCAMS"
          icon={Video}
          href="/cameras"
          className={cn(
            openPanel === "cams"
              ? "xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-[420px] xl:max-h-[calc(100dvh-282px)] xl:w-[720px] xl:shadow-[0_0_50px_rgba(0,0,0,0.65)]"
              : "xl:hidden",
          )}
        >
          <div className="flex shrink-0 items-center gap-1.5 px-3 pb-2 pt-2.5">
            <span className="bg-destructive px-2 py-0.5 font-mono text-[9px] font-bold tracking-[0.2em] text-white" dir="ltr">ALL</span>
            <span className="font-mono text-[9px] tracking-[0.18em] text-muted-foreground" dir="ltr">{cameras.length} CAMERAS · HK TD</span>
          </div>
          {camLoading ? (
            <div className="p-4"><LoadingState rows={2} /></div>
          ) : cameras.length === 0 ? (
            <div className="p-4"><EmptyState message={t("noResults")} /></div>
          ) : (
            <div className="grid min-h-0 flex-1 grid-cols-3 gap-px overflow-hidden bg-border/60">
              {cameras.map((c) => (
                <button key={c.id} type="button" onClick={() => setViewingCam(c)} className="group relative block min-h-[104px] w-full bg-black text-start" title={t("cam_watchLive")}>
                  <AuthedImg cameraId={c.id} alt={c.name} refreshMs={30000} className="absolute inset-0 h-full w-full object-cover opacity-90 transition-opacity group-hover:opacity-100" />
                  <span className="absolute start-1.5 top-1.5 inline-flex items-center gap-1 bg-black/70 px-1 py-px font-mono text-[7px] font-bold tracking-[0.18em] text-red-300" dir="ltr">
                    <span className="h-1 w-1 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                    LIVE
                  </span>
                  <span className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/85 to-transparent px-1.5 pb-1 pt-4 text-[9px] font-bold text-white" dir="auto">
                    <span className="line-clamp-1">{c.location_name || c.name}</span>
                  </span>
                </button>
              ))}
            </div>
          )}
        </HudPanel>

        <CameraViewer camera={viewingCam} onClose={() => setViewingCam(null)} />
        <GlobePointPopup point={pickedPoint} onClose={() => setPickedPoint(null)} onWatchCamera={(c) => setViewingCam(c)} />

        <HudPanel
          title={t("dash_indicators")}
          kicker="AI INSIGHTS"
          icon={Activity}
          href="/system-health"
          className={cn(
            openPanel === "insights"
              ? "xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-auto xl:max-h-[calc(100dvh-282px)] xl:w-[390px] xl:shadow-[0_0_50px_rgba(0,0,0,0.65)]"
              : "xl:hidden",
          )}
        >
          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-3.5">
            {flashNews[0] && (
              <div className="border border-primary/25 bg-primary/5 p-3">
                <p className="flex items-center justify-between font-mono text-[9px] font-bold tracking-[0.25em] text-primary">
                  <span>{lang === "ar" ? "موجز العالم" : "WORLD BRIEF"}</span>
                  <span className="inline-flex items-center gap-1 bg-destructive/15 px-1.5 py-px text-red-300">
                    <span className="h-1 w-1 animate-pulse rounded-full bg-red-500" aria-hidden="true" />
                    LIVE
                  </span>
                </p>
                <Link href={`/news/${flashNews[0].id}`} className="mt-1.5 block">
                  <p className="line-clamp-2 text-[13px] font-black leading-snug hover:text-primary" dir="auto">
                    {articleTitle(flashNews[0], lang)}
                  </p>
                  <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground" dir="auto">
                    {(lang === "ar" && flashNews[0].summary_ar) || flashNews[0].summary || ""}
                  </p>
                </Link>
              </div>
            )}
            <div>
              <p className="mb-2 font-mono text-[9px] font-bold tracking-[0.25em] text-muted-foreground">
                {lang === "ar" ? "الوضع الاستراتيجي" : "STRATEGIC POSTURE"}
              </p>
              <div className="space-y-2">
                {stats.by_country.slice(0, 4).map((c) => (
                  <div key={c.code} className="flex items-center gap-2 text-[11px]">
                    <span className="w-28 shrink-0 truncate text-muted-foreground" dir="auto">
                      {lang === "ar" && c.name_ar ? c.name_ar : c.name_en}
                    </span>
                    <span className="h-1.5 flex-1 overflow-hidden rounded-[2px] bg-accent/70" role="progressbar" aria-valuenow={Math.round((c.count / countryMax) * 100)} aria-valuemin={0} aria-valuemax={100}>
                      <span className="block h-full rounded-[2px] bg-gradient-to-l from-primary to-primary/50" style={{ width: `${Math.max(4, Math.round((c.count / countryMax) * 100))}%` }} />
                    </span>
                    <span className="num w-10 shrink-0 text-end font-mono">{formatNumber(c.count, lang)}</span>
                    {c.code === "YE" && (
                      <span className="shrink-0 bg-amber-500 px-1.5 py-px font-mono text-[8px] font-bold tracking-[0.15em] text-black" dir="ltr">THEATER 01</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-border/50 pt-2.5 font-mono text-[10px] text-muted-foreground">
              <span>{t("dash_total")}: <span className="num font-bold text-foreground">{formatNumber(stats.total_articles, lang)}</span></span>
              <span>{t("dash_breaking")}: <span className="num font-bold text-destructive">{formatNumber(stats.breaking_articles, lang)}</span></span>
              <span>{t("dash_activeSources")}: <span className="num font-bold text-foreground">{activeCount}/{stats.total_sources}</span></span>
            </div>
          </div>
        </HudPanel>
      </div>
    </div>
  );
}
