"use client";

// Batch 58: unified operations center — ONE live map IS the control panel.
// Full-screen IntelMap with floating HUD panels (brief / cameras / events /
// breaking alerts) fed by real API data, top command bar with live stats +
// clock, side dock, and a bottom headline ticker. Replaces the 31-line stub
// left by the previous redesign attempt (fake placeholder text, no data).

import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";  // Batch 59: useRef for fullscreen
import dynamic from "next/dynamic";
import Link from "next/link";
import { keepPreviousData, useQuery } from "@tanstack/react-query";  // Batch 70: keepPreviousData
import {
  Activity,
  CalendarDays,
  Crosshair,
  Maximize,
  Minimize,
  Newspaper,
  Radio,
  ShieldAlert,
  Video,
  X,
} from "lucide-react";

import { api, type CameraItem, type EventBrief, type NewsArticle } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate, formatNumber, timeAgo } from "@/lib/format";
import { isShownArabic, scheduleAutoTranslate } from "@/lib/news-ar";  // Batch 60
import { CameraViewer } from "@/components/feed/camera-viewer";
import { CamThumb } from "@/components/feed/cam-thumb";  // Batch 62

const IntelMap = dynamic(
  () => import("@/components/feed/intel-map").then((m) => m.IntelMap),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-full items-center justify-center font-mono text-xl text-cyan-300 animate-pulse">
        جاري تهيئة مركز العمليات...
      </div>
    ),
  },
);

type PanelKind = "news" | "cameras" | "events" | "alerts" | null;

function useClock(): string {
  const [now, setNow] = useState("");
  useEffect(() => {
    const tick = () =>
      setNow(
        new Date().toLocaleTimeString("ar-EG", {
          hour: "2-digit",
          minute: "2-digit",
          second: "2-digit",
          hour12: false,
        }),
      );
    tick();
    const id = setInterval(tick, 1000);
    return () => clearInterval(id);
  }, []);
  return now;
}

function threatColor(a: NewsArticle): string {
  const s = a.threat_score;
  if (s == null) return "#64748b";
  if (s >= 75) return "#f87171";
  if (s >= 50) return "#f59e0b";
  if (s >= 25) return "#22d3ee";
  return "#34d399";
}

function PanelShell({
  title,
  icon,
  onClose,
  foot,
  children,
}: {
  title: string;
  icon: ReactNode;
  onClose: () => void;
  foot?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="hud-panel hud-side-panel absolute top-[68px] bottom-[46px] left-[84px] z-40 flex w-[412px] max-w-[calc(100%-100px)] flex-col" aria-label={title}>
      <div className="hud-panel-head">
        {icon}
        <span>{title}</span>
        <button type="button" className="hud-panel-close" onClick={onClose} aria-label="إغلاق اللوحة">
          <X />
        </button>
      </div>
      <div className="hud-scroll min-h-0 flex-1">{children}</div>
      {foot ? <div className="hud-panel-foot">{foot}</div> : null}
    </section>
  );
}

function StateText({ text }: { text: string }) {
  return <div className="hud-state">{text}</div>;
}

export default function DashboardPage() {
  const { lang } = useI18n();
  const [panel, setPanel] = useState<PanelKind>(null);
  const [viewing, setViewing] = useState<CameraItem | null>(null);
  const opsRef = useRef<HTMLDivElement>(null);  // Batch 59: fullscreen target
  const [isFs, setIsFs] = useState(false);
  const clock = useClock();

  const statsQ = useQuery({
    queryKey: ["ops-stats"],
    queryFn: () => api.getStats(),
    refetchInterval: 120_000,
  });
  const tickerQ = useQuery({
    queryKey: ["ops-ticker"],
    queryFn: () => api.getNews({ page: 1, size: 120, sort: "date_desc" }),  // Batch 69: wider pool so Arabic-titled items fill the strip
    retry: 2, placeholderData: keepPreviousData, refetchInterval: 180_000,
  });
  const camCountQ = useQuery({
    queryKey: ["ops-cam-count"],
    queryFn: () => api.getCameras({ enabled_only: true, page: 1, size: 1 }),
    staleTime: 60_000, refetchInterval: 120_000,
  });
  const newsQ = useQuery({
    queryKey: ["ops-news"],
    queryFn: () => api.getNews({ page: 1, size: 120, sort: "date_desc" }),  // Batch 69: wider pool for Arabic-first brief panel
    enabled: panel === "news", retry: 2, placeholderData: keepPreviousData, refetchInterval: 60_000,
  });
  const alertsQ = useQuery({
    queryKey: ["ops-alerts"],
    queryFn: () => api.getNews({ page: 1, size: 80, is_breaking: true, sort: "date_desc" }),  // Batch 69: wider breaking pool for Arabic filter
    enabled: panel === "alerts", retry: 2, placeholderData: keepPreviousData, refetchInterval: 60_000,
  });
  const camQ = useQuery({
    queryKey: ["ops-cameras"],
    queryFn: () => api.getCameras({ enabled_only: true, page: 1, size: 12 }),
    enabled: panel === "cameras",
  });
  const evQ = useQuery({
    queryKey: ["ops-events"],
    queryFn: () => api.getEvents({ page: 1, size: 20, sort: "date_desc" }),  // Batch 62
    enabled: panel === "events", retry: 2, placeholderData: keepPreviousData, refetchInterval: 60_000,
  });
  // Batch 64: events table is often empty — fall back to latest breaking news.
  const evFallbackQ = useQuery({
    queryKey: ["ops-events-fallback"],
    queryFn: () => api.getNews({ page: 1, size: 40, is_breaking: true, sort: "date_desc" }),  // Batch 69: wider events-fallback pool
    enabled: panel === "events" && !(evQ.data?.items.length), retry: 2, placeholderData: keepPreviousData, refetchInterval: 60_000,
  });

  useEffect(() => {
    const onFs = () => setIsFs(!!document.fullscreenElement);
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);
  const toggleFs = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await opsRef.current?.requestFullscreen();
    } catch { /* fullscreen unsupported/blocked — ignore */ }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement | null)?.tagName === "INPUT") return;
      if (e.key === "Escape") setPanel(null);
      // Batch 59: number keys 1-4 toggle dock panels
      if (e.key === "1") setPanel((p) => (p === "news" ? null : "news"));
      if (e.key === "2") setPanel((p) => (p === "cameras" ? null : "cameras"));
      if (e.key === "3") setPanel((p) => (p === "events" ? null : "events"));
      if (e.key === "4") setPanel((p) => (p === "alerts" ? null : "alerts"));
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const tickerTitles = useMemo(() => {  // Batch 64: Arabic-first ticker, never blank while data exists
    const items = tickerQ.data?.items ?? [];
    const ar = items.filter((a) => isShownArabic(a));
    const ordered = ar.length >= 3 ? ar : [...ar, ...items.filter((a) => !isShownArabic(a))];  // Batch 69: Arabic-first regardless of i18n toggle
    return ordered.map((a) => a.title_ar || a.title);
  }, [tickerQ.data, lang]);
  // Batch 60: auto-translate untranslated items (shown once stored).
  useEffect(() => { if (tickerQ.data && scheduleAutoTranslate(tickerQ.data.items, 12) > 0) { const id = setTimeout(() => void tickerQ.refetch(), 9000); return () => clearTimeout(id); } }, [tickerQ.data]);
  useEffect(() => { if (newsQ.data && scheduleAutoTranslate(newsQ.data.items, 12) > 0) { const id = setTimeout(() => void newsQ.refetch(), 9000); return () => clearTimeout(id); } }, [newsQ.data]);
  useEffect(() => { if (alertsQ.data && scheduleAutoTranslate(alertsQ.data.items, 12) > 0) { const id = setTimeout(() => void alertsQ.refetch(), 9000); return () => clearTimeout(id); } }, [alertsQ.data]);  // Batch 61

  const stats = statsQ.data;
  const toggle = (kind: Exclude<PanelKind, null>) =>
    setPanel((p) => (p === kind ? null : kind));

  const dockBtn = (
    kind: Exclude<PanelKind, null>,
    label: string,
    icon: ReactNode,
    badge: number | null,
  ) => (
    <button
      type="button"
      onClick={() => toggle(kind)}
      className={`hud-dock-btn${panel === kind ? " hud-dock-btn-active" : ""}`}
      aria-pressed={panel === kind}
      title={label}
    >
      {badge != null && badge > 0 ? (
        <span className="hud-badge">{formatNumber(badge, lang)}</span>
      ) : null}
      {icon}
      <span>{label}</span>
    </button>
  );

  const newsRows = (items: NewsArticle[] | undefined, loading: boolean, empty: string) => {
    const allNews = items ?? [];  // Batch 64: Arabic first, never blank when data exists
    const arOnly = allNews.filter((a) => isShownArabic(a));
    const visible = arOnly.length >= 3 ? arOnly : [...arOnly, ...allNews.filter((a) => !isShownArabic(a))];  // Batch 69: Arabic-only once >=3 translated items
    if (loading) return <StateText text="جارٍ جلب البيانات المباشرة..." />;
    if (!visible?.length) return <StateText text={empty} />;
    return visible.map((a) => (
      <Link key={a.id} href={`/news/${a.id}`} className="hud-list-item">
        <span className="hud-threat" style={{ background: threatColor(a), color: threatColor(a) }} />
        <span className="min-w-0 flex-1">
          <span className="hud-list-title line-clamp-2" dir="auto">
            {a.title_ar || a.title}
          </span>
          <span className="hud-meta block">
            {a.is_breaking ? <span className="font-bold text-red-300">عاجل · </span> : null}
            {a.source?.name ?? "—"} · {a.country?.name_ar || a.country?.name_en || "—"} ·{" "}
            {a.published_at ? timeAgo(a.published_at, lang) : "—"}
          </span>
        </span>
      </Link>
    ));
  };

  return (
    <div className="hud-ops" ref={opsRef}>
      {/* الخريطة الحية — هي لوحة التحكم */}
      <div className="absolute inset-0 z-0">
        <IntelMap compact overlayClassName="hud-map-overlay" />
      </div>
      <div className="hud-scan" aria-hidden="true" />
      <div className="hud-frame" aria-hidden="true">
        <span className="hud-corner hud-corner-tl" />
        <span className="hud-corner hud-corner-tr" />
        <span className="hud-corner hud-corner-bl" />
        <span className="hud-corner hud-corner-br" />
      </div>

      {/* شريط القيادة العلوي */}
      <div className="hud-topbar">
        <div className="hud-brand">
          <span className="hud-logo">
            <Crosshair />
          </span>
          <span>
            <span className="hud-brand-title block" dir="ltr">
              ABBAD INTEL
            </span>
            <span className="hud-brand-sub block">مركز العمليات الموحد</span>
          </span>
        </div>

        <div className="hidden items-center gap-2 lg:flex">
          <span className="hud-chip">
            <span className="hud-live-dot" /> مباشر
          </span>
          {stats ? (
            <>
              <span className="hud-chip">
                <Activity /> {formatNumber(stats.latest_24h, lang)} خبر / 24 ساعة
              </span>
              <span className="hud-chip hud-chip-alert">
                <ShieldAlert /> {formatNumber(stats.breaking_articles, lang)} عاجل
              </span>
              <span className="hud-chip">
                <Radio /> {formatNumber(stats.active_sources, lang)}/
                {formatNumber(stats.total_sources, lang)} مصدر نشط
              </span>
            </>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          <button type="button" className="hud-chip" onClick={toggleFs} title="ملء الشاشة">
            {isFs ? <Minimize /> : <Maximize />}
            <span className="hidden xl:inline">{isFs ? "خروج" : "ملء الشاشة"}</span>
          </button>
          <span className="hud-chip hud-clock" dir="ltr">
            {clock}
          </span>
          <span className="hidden items-center gap-2 md:inline-flex">
            <Link href="/news" className="hud-chip">الموجز</Link>
            <Link href="/cameras" className="hud-chip">الكاميرات</Link>
            <Link href="/yemen" className="hud-chip">اليمن</Link>
          </span>
        </div>
      </div>

      {/* الرصيف الجانبي */}
      <div className="absolute top-1/2 left-4 z-30 flex -translate-y-1/2 flex-col gap-2"  >
        {dockBtn("news", "الموجز", <Newspaper />, stats?.latest_24h ?? null)}
        {dockBtn("cameras", "الكاميرات", <Video />, camCountQ.data?.meta.total ?? null)}
        {dockBtn("events", "الأحداث", <CalendarDays />, null)}
        {dockBtn("alerts", "عاجل", <ShieldAlert />, stats?.breaking_articles ?? null)}
      </div>

      {/* لوحات البيانات الحية */}
      {panel === "news" ? (
        <PanelShell
          title="الموجز الاستخباري المباشر"
          icon={<Newspaper />}
          onClose={() => setPanel(null)}
          foot={<Link href="/news">فتح الموجز الكامل ←</Link>}
        >
          {newsRows(newsQ.data?.items?.length ? newsQ.data.items : tickerQ.data?.items, newsQ.isLoading && !tickerQ.data, "لا توجد أخبار حالياً.")}
        </PanelShell>
      ) : null}

      {panel === "alerts" ? (
        <PanelShell
          title="تنبيهات عاجلة"
          icon={<ShieldAlert />}
          onClose={() => setPanel(null)}
          foot={<Link href="/alerts">فتح كل التنبيهات ←</Link>}
        >
          {newsRows(alertsQ.data?.items, alertsQ.isLoading, "لا توجد تنبيهات عاجلة الآن.")}
        </PanelShell>
      ) : null}

      {panel === "cameras" ? (
        <PanelShell
          title="الكاميرات المباشرة"
          icon={<Video />}
          onClose={() => setPanel(null)}
          foot={<Link href="/cameras">فتح كل الكاميرات ←</Link>}
        >
          {camQ.isLoading ? (
            <StateText text="جارٍ جلب الكاميرات..." />
          ) : !camQ.data?.items.length ? (
            <StateText text="لا توجد كاميرات مفعّلة حالياً." />
          ) : (
            <div className="grid grid-cols-2 gap-2 p-2.5">
              {camQ.data.items.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => setViewing(c)}
                  className="group text-start"
                  title={c.name}
                >
                  <span className="hud-cam-thumb block">
                    <span className="hud-cam-thumb-fallback">
                      <Video />
                    </span>
                    <CamThumb cameraId={c.id} streamUrl={c.stream_url} alt={c.name} className="absolute inset-0 z-[1]" />
                    {c.stream_url ? (
                      <span className="hud-live-tag">
                        <span className="hud-live-dot" style={{ width: 6, height: 6 }} /> LIVE
                      </span>
                    ) : null}
                  </span>
                  <span className="mt-1 block line-clamp-2 text-[0.8rem] font-bold leading-snug text-cyan-50 group-hover:text-cyan-300" dir="auto">
                    {c.name}
                  </span>
                  <span className="hud-meta block">
                    {c.location_name || c.country_code || "—"}
                  </span>
                </button>
              ))}
            </div>
          )}
        </PanelShell>
      ) : null}

      {panel === "events" ? (
        <PanelShell
          title="أحدث الأحداث"
          icon={<CalendarDays />}
          onClose={() => setPanel(null)}
          foot={<Link href="/events">فتح كل الأحداث ←</Link>}
        >
          {evQ.isLoading ? (
            <StateText text="جارٍ جلب الأحداث..." />
          ) : !evQ.data?.items.length ? (
            <>
              <div className="hud-state">أحدث الأحداث العاجلة من الموجز</div>
              {newsRows(evFallbackQ.data?.items, evFallbackQ.isLoading, "لا توجد أحداث حالياً.")}
            </>
          ) : (
            evQ.data.items.map((ev: EventBrief) => (
              <Link key={ev.id} href="/events" className="hud-list-item">
                <span className="min-w-0 flex-1">
                  <span className="hud-list-title line-clamp-2" dir="auto">
                    {ev.title}
                  </span>
                  <span className="hud-meta block">
                    {formatDate(ev.start_at, lang)} · {formatNumber(ev.article_count, lang)} خبر ·{" "}
                    {ev.is_confirmed ? (
                      <span className="font-bold text-emerald-300">مؤكد</span>
                    ) : (
                      <span className="text-amber-300">قيد التحقق</span>
                    )}
                  </span>
                </span>
              </Link>
            ))
          )}
        </PanelShell>
      ) : null}

      {/* شريط العناوين المباشر السفلي */}
      <div className="hud-ticker">
        <span className="hud-ticker-label">
          <span className="hud-live-dot" /> بث مباشر
        </span>
        <div className="hud-ticker-viewport" dir="ltr">
          <div className="hud-ticker-track">
            {(tickerTitles.length ? [...tickerTitles, ...tickerTitles] : ["في انتظار البيانات المباشرة..."]).map(
              (s, i) => (
                <span key={i} dir="auto">
                  {s}
                  <span className="hud-ticker-sep">◆</span>
                </span>
              ),
            )}
          </div>
        </div>
      </div>

      <CameraViewer camera={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
