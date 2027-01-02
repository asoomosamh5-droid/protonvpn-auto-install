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
  MessagesSquare,
  Minimize,
  Newspaper,
  Radio,
  Send,
  ShieldAlert,
  Sparkles,
  Video,
  X,
} from "lucide-react";

import { ApiError, api, type CameraItem, type EventBrief, type NewsArticle } from "@/lib/api";  // Batch 83: ApiError for precise chat errors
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

type PanelKind = "news" | "cameras" | "events" | "alerts" | "chat" | null;  // Batch 82: +chat
type ChatMsg = { role: "user" | "assistant"; content: string; cites?: { kind?: string; title?: string; url?: string | null }[] };  // Batch 82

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
    <section className="hud-panel hud-side-panel absolute top-[68px] bottom-[84px] left-[84px] z-40 flex w-[412px] max-w-[calc(100%-100px)] flex-col" aria-label={title}>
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
  // Batch 82: platform AI assistant chat (button under the ticker)
  const [chatMsgs, setChatMsgs] = useState<ChatMsg[]>([]);
  const [chatInput, setChatInput] = useState("");
  const [chatSending, setChatSending] = useState(false);
  const [chatRetry, setChatRetry] = useState(false);  // Batch 87: auto-retry in progress
  const chatScrollRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const sc = chatScrollRef.current?.closest(".hud-scroll");
    if (sc) sc.scrollTop = sc.scrollHeight;
  }, [chatMsgs, panel, chatSending]);
  const sendChat = async (raw?: string) => {
    const q = (raw ?? chatInput).trim();
    if (!q || chatSending) return;
    setChatInput("");
    const history = chatMsgs.slice(-16).map((m) => ({ role: m.role, content: m.content.slice(0, 1000) }));
    setChatMsgs((ms) => [...ms, { role: "user", content: q }]);
    setChatSending(true);
    try {
      // Batch 87: ride out backend wakes/restarts properly. The old flow
      // retried once after 1.8s — far shorter than a cold wake (30-90s) —
      // so a sleeping/restarting backend always ended in «تعذّر الاتصال».
      // Now: up to 4 attempts (network/timeout/502/503/504 only) with
      // 1.5s/4s/9s waits and a visible retrying note. Auth (401/403) and
      // rate-limit (429) still surface immediately and precisely.
      let r: Awaited<ReturnType<typeof api.aiChat>> | null = null;  // Batch 87
      const _delays = [1500, 4000, 9000];
      for (let _attempt = 0; _attempt < 4; _attempt++) {
        try {
          r = await api.aiChat(q, history);
          break;
        } catch (e1) {
          const _st = e1 instanceof ApiError ? e1.status : -1;
          const _transient = !(e1 instanceof ApiError) || [0, 408, 502, 503, 504].includes(_st);
          if (!_transient || _attempt === 3) throw e1;
          setChatRetry(true);
          await new Promise((res) => setTimeout(res, _delays[_attempt]));
        }
      }
      setChatRetry(false);
      const result = r as Awaited<ReturnType<typeof api.aiChat>>;
      const answer = result.answer || "لم أجد إجابة موثقة من قاعدة بيانات المنصة لهذا السؤال — جرّب صياغة أخرى، أو اسأل عن أخبار اليمن أو حالة المنصة أو شرح أي صفحة.";
      setChatMsgs((ms) => [...ms, { role: "assistant", content: answer, cites: (result.citations ?? []) as ChatMsg["cites"] }]);
    } catch (e) {
      setChatRetry(false);
      setChatInput(q);  // Batch 87: keep the question in the box for one-tap resend
      const _network = !(e instanceof ApiError) || e.status === 0;
      const detail = _network
        ? "تعذّر الوصول إلى مساعد المنصة الآن — الخادم قد يكون في وضع الاستيقاظ أو إعادة التشغيل. سؤالك حُفظ في خانة الإدخال؛ أعد الإرسال بعد ثوانٍ."
        : e instanceof ApiError
          ? (e.status === 403
              ? "صلاحية الذكاء الاصطناعي (ai:use) غير مفعّلة لهذا الحساب. الحل: من «إدارة المستخدمين» امنح حسابك دور «محلل» أو «محرر» أو «أدمن» ثم أعد المحاولة."
              : e.status === 401
                ? "انتهت الجلسة — سجّل الدخول مجدداً ثم اسأل."
                : e.status === 429
                  ? `تجاوزتَ حدّ الطلبات مؤقتاً — انتظر ${e.retryAfter ?? 60} ثانية ثم أعد الإرسال.`  // Batch 86
                : `خطأ من الخادم (${e.status}): ${e.message || "غير معروف"}`)
          : "تعذّر الاتصال بمساعد المنصة الآن — تحقق من الاتصال ثم حاول مجدداً.";
      setChatMsgs((ms) => [...ms, { role: "assistant", content: detail }]);
    } finally {
      setChatSending(false);
      setChatRetry(false);
    }
  };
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
      if (e.key === "5") setPanel((p) => (p === "chat" ? null : "chat"));  // Batch 82: AI assistant panel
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
            <Link href="/news" className="hud-chip">الأخبار</Link>  {/* Batch 82 */}
            <Link href="/cameras" className="hud-chip">الكاميرات</Link>
            <Link href="/news?tab=yemen" className="hud-chip">اليمن</Link>  {/* Batch 82 */}
          </span>
        </div>
      </div>

      {/* الرصيف الجانبي */}
      <div className="absolute top-1/2 left-4 z-30 flex -translate-y-1/2 flex-col gap-2"  >
        {dockBtn("news", "الأخبار", <Newspaper />, stats?.latest_24h ?? null)}  {/* Batch 82: dock label renamed */}
        {dockBtn("cameras", "الكاميرات", <Video />, camCountQ.data?.meta.total ?? null)}
        {dockBtn("events", "الأحداث", <CalendarDays />, null)}
        {dockBtn("alerts", "عاجل", <ShieldAlert />, stats?.breaking_articles ?? null)}
        {dockBtn("chat", "مساعد ذكي", <MessagesSquare />, null)}  {/* Batch 82 */}
      </div>

      {/* لوحات البيانات الحية */}
      {panel === "news" ? (
        <PanelShell
          title="الأخبار الاستخباراتية المباشرة"
          icon={<Newspaper />}
          onClose={() => setPanel(null)}
          foot={<Link href="/news">فتح الأخبار الكاملة ←</Link>}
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
              <div className="hud-state">أحدث الأحداث العاجلة من الأخبار</div>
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

      {panel === "chat" ? (
        <PanelShell
          title="مساعد عبّاد الذكي"
          icon={<MessagesSquare />}
          onClose={() => setPanel(null)}
          foot={(
            <form
              className="hud-chat-form"
              onSubmit={(e) => { e.preventDefault(); void sendChat(); }}
            >
              <input
                className="hud-chat-input"
                dir="auto"
                value={chatInput}
                onChange={(e) => setChatInput(e.target.value)}
                placeholder="اسأل عن أي شيء في المنصة… (أخبار اليمن، المصادر، حالة النظام…)"
                aria-label="سؤال لمساعد المنصة"
              />
              <button type="submit" className="hud-chat-send" disabled={chatSending || !chatInput.trim()}>
                <Send /> <span>إرسال</span>
              </button>
            </form>
          )}
        >
          <div className="hud-chat-body" ref={chatScrollRef}>
            {chatMsgs.length === 0 ? (
              <div className="hud-chat-msg hud-chat-msg-assistant">
                {"مرحباً بك في مركز قيادة عبّاد إنتل. أنا مساعد المنصة — أعرف كل أقسامها وأجيب من بياناتها الحية: الأخبار والمصادر والأحداث والكاميرات وحالة النظام. اسألني أي شيء، أو جرّب:"}
                <div className="hud-chat-chips">
                  {["ما آخر أخبار اليمن؟", "كم مصدر أخبار لدى المنصة؟", "ما حالة المنصة؟", "كيف أضيف مصدر JSON؟", "أعلى الأخبار تهديداً اليوم"].map((s) => (
                    <button key={s} type="button" className="hud-chat-chip" onClick={() => void sendChat(s)}>{s}</button>
                  ))}
                </div>
              </div>
            ) : (
              chatMsgs.map((m, i) => (
                <div key={i} className={`hud-chat-msg hud-chat-msg-${m.role}`} dir="auto">
                  <div>{m.content}</div>
                  {m.cites && m.cites.length > 0 ? (
                    <div className="hud-chat-cites">
                      {m.cites.slice(0, 5).map((c, j) => (
                        c.url ? (
                          <a key={j} className="hud-chat-cite" href={c.url} target="_blank" rel="noreferrer">◆ {c.title || c.url}</a>
                        ) : (
                          <span key={j} className="hud-chat-cite">◆ {c.title || ""}</span>
                        )
                      ))}
                    </div>
                  ) : null}
                </div>
              ))
            )}
            {chatSending ? <div className="hud-state">{chatRetry ? "الاتصال بالخادم متعثر — إعادة محاولة تلقائية…" : "المساعد يفكّر ويتحقق من قاعدة البيانات…"}</div> : null}  {/* Batch 87 */}
          </div>
        </PanelShell>
      ) : null}

      {/* شريط العناوين المباشر السفلي */}
      <div className="hud-bottom-stack">  {/* Batch 82: ticker + AI chat button */}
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

      <button
        type="button"
        className="hud-ai-chat-btn"
        onClick={() => toggle("chat")}
        aria-pressed={panel === "chat"}
        title="مساعد عبّاد الذكي — اسأل عن أي شيء في المنصة"
      >
        <MessagesSquare /> <span>مساعد عبّاد الذكي — اسألني عن أي شيء في المنصة</span> <Sparkles />
      </button>
      </div>

      <CameraViewer camera={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}
