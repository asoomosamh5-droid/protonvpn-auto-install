"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import {
  Activity,
  Bell,
  BellRing,
  Bookmark,
  BrainCircuit,
  CalendarDays,
  ClipboardList,
  Crosshair,
  Database,
  FileJson,
  FileText,
  Globe,
  Globe2,
  History,
  Images,
  LayoutDashboard,
  LayoutGrid,
  LogOut,
  MapPin,
  Moon,
  Network,
  Newspaper,
  Radio,
  Satellite,
  Search,
  Settings,
  Share2,
  ShieldAlert,
  Sun,
  Tv,
  Users,
  Video,
  Workflow,
  X,
} from "lucide-react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { motion } from "framer-motion";

import { BreakingTicker } from "@/components/feed/breaking-ticker";
import { Button } from "@/components/ui/button";
import { ApiError, SESSION_EXPIRED_EVENT, api, clearTokens, getToken } from "@/lib/api";
import { useI18n, type DictKey } from "@/lib/i18n";
import { useLiveFeed } from "@/lib/use-live";
import { cn } from "@/lib/utils";

/**
 * Batch 12 radical shell: a slim icon rail with FEW primary tabs
 * (Yemen first), everything else behind one "More" drawer, and a
 * quiet topbar. All Batch 8/9 behaviors are preserved: auth guard,
 * Ctrl/Cmd+K search, live badge, health dot, clock, theme/language,
 * unread badge, breaking ticker, mobile bottom bar.
 */
type NavItem = { href: string; key: DictKey; icon: typeof LayoutDashboard };

const PRIMARY: NavItem[] = [
  { href: "/yemen", key: "nav_yemen", icon: MapPin },
  { href: "/dashboard", key: "nav_dashboard_map", icon: LayoutDashboard },
  { href: "/news", key: "nav_news", icon: Newspaper },
  // Batch 33: /breaking removed from the sidebar — breaking lives
  // in the top ticker strip and as a feed filter (breakingOnly).
  { href: "/live", key: "nav_live_tv", icon: Tv },
  // Batch 59: /map tab removed — the live map exists only in the ops dashboard.
  { href: "/cameras", key: "nav_cameras", icon: Video },
  { href: "/search", key: "nav_search", icon: Search },
];

const MORE_GROUPS: { key: DictKey; items: NavItem[] }[] = [
  {
    key: "nav_more_regions",
    items: [
      { href: "/middle-east", key: "nav_middleEast", icon: Globe2 },
      { href: "/world", key: "nav_world", icon: Globe },
      { href: "/social", key: "nav_social", icon: Share2 },
      { href: "/media", key: "nav_media", icon: Images },
      { href: "/satellite", key: "nav_satellite", icon: Satellite },
      { href: "/events", key: "nav_events", icon: CalendarDays },
      { href: "/timeline", key: "nav_timeline", icon: History },
    ],
  },
  {
    key: "nav_more_analysis",
    items: [
      { href: "/ai", key: "nav_ai", icon: BrainCircuit },
      { href: "/threats", key: "nav_threats", icon: ShieldAlert },
      { href: "/entities", key: "nav_entities", icon: Network },
      { href: "/correlations", key: "nav_correlations", icon: Workflow },
      { href: "/reports", key: "nav_reports", icon: FileText },
      { href: "/alerts", key: "nav_alerts", icon: BellRing },
      { href: "/notifications", key: "nav_notifications", icon: Bell },
      { href: "/news?bookmarks=1", key: "nav_bookmarks", icon: Bookmark },
    ],
  },
  {
    key: "nav_more_system",
    items: [
      { href: "/sources", key: "nav_sources", icon: Database },
      { href: "/json-sources", key: "nav_json_sources", icon: FileJson },
      { href: "/system-health", key: "nav_health", icon: Activity },
      { href: "/admin/users", key: "nav_users", icon: Users },
      { href: "/admin/audit", key: "nav_audit", icon: ClipboardList },
      { href: "/settings", key: "nav_settings", icon: Settings },
    ],
  },
];

const NAV: NavItem[] = [...PRIMARY, ...MORE_GROUPS.flatMap((g) => g.items)];

/* Mobile bottom bar: Yemen first, then the daily surfaces + More. */
const MOBILE_PRIMARY: NavItem[] = ["/yemen", "/news", "/live"]
  .map((href) => NAV.find((n) => n.href === href))
  .filter((n): n is NavItem => Boolean(n));

const BARE_PREFIXES = ["/login", "/register", "/forgot", "/change-password"];

function TopbarClock() {
  const { lang } = useI18n();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const locale = lang === "ar" ? "ar" : "en";
  const time = new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false, timeZone: "UTC" }).format(now);
  const date = new Intl.DateTimeFormat(locale, { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" }).format(now);
  return (
    <div className="hidden text-end leading-tight xl:block" dir="ltr">
      <p className="font-mono text-sm font-semibold tabular-nums text-primary">{time}Z <span className="text-[9px] font-bold tracking-[0.25em] text-muted-foreground">ZULU</span></p>
      <p className="text-[11px] leading-none text-muted-foreground">{date}</p>
    </div>
  );
}

function SystemHealthDot() {
  const health = useQuery({ queryKey: ["top-health"], queryFn: api.getHealth, refetchInterval: 30000 });  // Batch 78: global smart retry rides out cold starts
  const ok = health.data?.status === "ok" || health.data?.status === "healthy";
  // Batch 78: FAULT only after 3+ consecutive failures — one failed poll
  // while the free backend wakes must not scream FAULT (CHECK/amber instead).
  const fault = health.isError && health.failureCount >= 3;
  const level = fault ? "FAULT" : ok && !health.isError ? "READY" : "CHECK";
  const cls = fault
    ? "border-red-600/40 bg-red-600/10 text-red-700 dark:border-red-400/50 dark:bg-red-400/10 dark:text-red-300"
    : ok
      ? "border-emerald-600/40 bg-emerald-600/10 text-emerald-700 dark:border-emerald-400/50 dark:bg-emerald-400/10 dark:text-emerald-300"
      : "border-amber-600/40 bg-amber-600/10 text-amber-700 dark:border-amber-400/50 dark:bg-amber-400/10 dark:text-amber-300";
  return (
    <Link href="/system-health" title={health.data?.status ?? ""} className={cn("inline-flex items-center gap-1.5 border px-2 py-1 font-mono text-[9px] font-bold tracking-[0.25em]", cls)}>
      <span className={cn("h-1.5 w-1.5 rounded-full", fault ? "bg-red-500" : ok && !health.isError ? "bg-emerald-400 shadow-[0_0_8px_hsl(150,62%,48%/0.8)]" : "bg-amber-400 animate-pulse")} />  {/* Batch 78 */}
      <span className="hidden sm:inline" dir="ltr">{level}</span>
    </Link>
  );
}

function GlobalSearch() {
  const { t } = useI18n();
  const router = useRouter();
  const [value, setValue] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);

  // Ctrl/Cmd+K focuses the global search from anywhere (Batch 8).
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <form
      className="relative hidden w-56 transition-all duration-200 focus-within:w-80 md:block lg:w-80"
      onSubmit={(e) => { e.preventDefault(); const q = value.trim(); if (q) router.push(`/news?q=${encodeURIComponent(q)}`); }}
      role="search"
    >
      <Search className="absolute start-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground pointer-events-none" />
      <input
        ref={inputRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={t("top_search")}
        className="h-10 w-full rounded-[3px] border border-input bg-background/60 ps-9 pe-14 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        aria-label={t("top_search")}
      />
      <kbd className="pointer-events-none absolute end-2.5 top-1/2 hidden -translate-y-1/2 rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[9px] font-semibold text-muted-foreground lg:inline-block" dir="ltr">
        {t("ui_searchShortcut")}
      </kbd>
    </form>
  );
}

function LiveBadge() {
  const { t } = useI18n();
  const status = useLiveFeed();
  const label = status === "live" ? t("live") : status === "connecting" ? t("connecting") : t("disconnected");
  return (
    <span className="inline-flex items-center gap-1.5 text-xs" title={label}>
      <span
        className={cn(
          "h-2 w-2 rounded-full shrink-0",
          status === "live" && "bg-emerald-400 shadow-[0_0_8px_hsl(150,62%,48%/0.6)]",
          status === "connecting" && "bg-amber-400 animate-pulse",
          status === "disconnected" && "bg-destructive",
        )}
      />
      <span className="hidden sm:inline font-mono text-[10px] text-muted-foreground">{label}</span>
    </span>
  );
}

function LanguageSwitch({ compact = false }: { compact?: boolean }) {
  const { lang, setLang, t } = useI18n();
  return (
    <div className="flex items-center gap-1" role="group" aria-label={t("language")}>
      {!compact && <Globe2 className="h-4 w-4 text-muted-foreground" />}
      <Button size="sm" variant={lang === "ar" ? "default" : "ghost"} onClick={() => setLang("ar")}>
        {t("arabic")}
      </Button>
      <Button size="sm" variant={lang === "en" ? "default" : "ghost"} onClick={() => setLang("en")}>
        English
      </Button>
    </div>
  );
}

function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { resolvedTheme, setTheme } = useTheme();
  const { t } = useI18n();
  const [ready, setReady] = useState(false);
  useEffect(() => setReady(true), []);
  const isDark = resolvedTheme !== "light";
  const label = isDark ? t("theme_light") : t("theme_dark");
  return (
    <Button
      size="sm"
      variant="ghost"
      onClick={() => setTheme(isDark ? "light" : "dark")}
      title={label}
      aria-label={label}
      className="h-9 gap-1.5"
    >
      {!ready ? <Moon className="h-4 w-4" /> : isDark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
      {!compact && <span className="hidden lg:inline font-mono text-[10px]">{isDark ? t("theme_light") : t("theme_dark")}</span>}
    </Button>
  );
}

/** Batch 81: branded loading splash (emblem + wordmark) shown on every
 *  full-page load/refresh, modeled after intelligence-platform boot screens. */
function BootSplash() {
  const { lang } = useI18n();
  const [phase, setPhase] = useState<"show" | "fade" | "gone">("show");
  useEffect(() => {
    const t1 = window.setTimeout(() => setPhase("fade"), 1150);
    const t2 = window.setTimeout(() => setPhase("gone"), 1650);
    return () => { window.clearTimeout(t1); window.clearTimeout(t2); };
  }, []);
  if (phase === "gone") return null;
  return (
    <div
      className={cn("fixed inset-0 z-[100] flex flex-col items-center justify-center gap-5 bg-[#04070d] transition-opacity duration-500", phase === "fade" && "pointer-events-none opacity-0")}
      style={{ backgroundImage: "radial-gradient(ellipse 60% 50% at 50% 38%, rgba(45,212,191,0.12), transparent 70%), radial-gradient(ellipse 45% 35% at 72% 78%, rgba(250,204,21,0.06), transparent 70%)" }}
      role="status"
      aria-label={lang === "ar" ? "جارٍ تحميل المنصة" : "Loading platform"}
    >
      <div className="relative flex items-center justify-center">
        <div className="absolute h-44 w-44 animate-[spin_14s_linear_infinite] rounded-full border border-teal-300/15" />
        <div className="absolute h-36 w-36 animate-[spin_9s_linear_infinite_reverse] rounded-full border border-dashed border-teal-300/20" />
        <img src="/logo.png" alt="عبّاد إنتل — ABBAD INTEL" className="h-28 w-28 object-contain drop-shadow-[0_0_22px_rgba(45,212,191,0.4)]" />
      </div>
      <div className="space-y-1.5 text-center">
        <p className="text-4xl font-black tracking-tight text-foreground">عبّاد إنتل</p>
        <p className="font-mono text-[11px] font-bold tracking-[0.55em] text-teal-300" dir="ltr">ABBAD INTEL</p>
        <p className="text-[10px] font-semibold tracking-[0.3em] text-muted-foreground">{lang === "ar" ? "منصة الرصد الاستخباراتي" : "GLOBAL INTELLIGENCE PLATFORM"}</p>
      </div>
      <div className="h-[3px] w-60 overflow-hidden rounded-full bg-white/10">
        <div className="abbad-splash-bar h-full rounded-full bg-gradient-to-r from-teal-300 via-cyan-300 to-amber-300" />
      </div>
      <p className="animate-pulse font-mono text-[10px] tracking-[0.35em] text-muted-foreground">{lang === "ar" ? "جارٍ معايرة المستشعرات…" : "CALIBRATING SENSORS…"}</p>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, lang } = useI18n();
  const [mounted, setMounted] = useState(false);
  const [authed, setAuthed] = useState(false);
  const [searchStr, setSearchStr] = useState("");
  const [drawerOpen, setDrawerOpen] = useState(false);

  const bare = BARE_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + "/"));

  useEffect(() => {
    setSearchStr(window.location.search);
    setDrawerOpen(false);
  }, [pathname]);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    setAuthed(getToken() !== null);
  }, [pathname]);

  useEffect(() => {
    const onExpired = () => {
      setAuthed(false);
      queryClient.clear();
      if (!bare) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
    };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    return () => window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
  }, [pathname, bare]);

  useEffect(() => {
    if (!mounted || bare) return;
    if (!authed && !getToken()) router.replace(`/login?next=${encodeURIComponent(pathname)}`);
  }, [mounted, authed, bare, pathname, router]);

  const me = useQuery({
    queryKey: ["me"],
    queryFn: api.me,
    enabled: mounted && authed,
    retry: false,
    staleTime: 60000,
  });

  useEffect(() => {
    if (me.isError && !bare) {
      const status = me.error instanceof ApiError ? me.error.status : 0;
      if (status === 401 || status === 403) {
        clearTokens();
        setAuthed(false);
        queryClient.clear();
        router.replace("/login");
      }
    }
  }, [me.isError]);

  useEffect(() => {
    if (me.data?.must_change_password && pathname !== "/change-password") {
      router.replace("/change-password");
    }
  }, [me.data, pathname, router]);

  const unread = useQuery({
    queryKey: ["notif-unread"],
    queryFn: api.getUnreadCount,
    enabled: mounted && authed && !bare,
    refetchInterval: 30000,
    retry: false,
  });

  useEffect(() => {
    if (!drawerOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setDrawerOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [drawerOpen]);

  const handleLogout = async () => {
    await api.logout();
    queryClient.clear();
    setAuthed(false);
    router.replace("/login");
  };

  if (bare) return (<><BootSplash />{children}</>);  // Batch 81: splash on auth pages too

  if (!mounted || !authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
        <BootSplash />  {/* Batch 81 */}
        <div className="text-center space-y-3">
          <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/60 shadow-lg shadow-primary/30 mb-2">
            <Radio className="h-5 w-5 text-primary-foreground animate-pulse" />
          </div>
          <p className="font-bold tracking-tight">{t("appName")}</p>
          <p className="text-sm text-muted-foreground">{t("loading")}</p>
        </div>
      </div>
    );
  }

  const isBookmarksView = searchStr.includes("bookmarks=1");
  const isActive = (href: string) => {
    if (href === "/news?bookmarks=1") return pathname === "/news" && isBookmarksView;
    if (href === "/news") return pathname === "/news" && !isBookmarksView;
    const base = href.split("?")[0];
    return base === "/dashboard"
      ? pathname === "/dashboard" || pathname === "/"
      : pathname === base || pathname.startsWith(base + "/");
  };

  const userLabel = me.data?.username || me.data?.email || "";
  const unreadCount = unread.data?.unread ?? 0;

  const pageTitle = (() => {
    if (pathname === "/news" && isBookmarksView) return t("nav_bookmarks");
    const match = NAV.filter((n) => n.href !== "/news?bookmarks=1").sort((a, b) => b.href.length - a.href.length)
      .find((n) => { const base = n.href.split("?")[0]; return base === "/dashboard" ? (pathname === "/dashboard" || pathname === "/") : pathname === base || pathname.startsWith(base + "/"); });
    return match ? t(match.key) : t("appName");
  })();
  const activeGroup = MORE_GROUPS.find((g) => g.items.some((i) => isActive(i.href)));

  // Batch 81: one wide menu row (icon chip + label) for the unified sidebar
  const sideItem = ({ href, key, icon: Icon }: NavItem) => {
    const active = isActive(href);
    const yemen = href === "/yemen";
    return (
      <Link
        key={href + key}
        href={href}
        onClick={() => setSearchStr(new URL(href, window.location.origin).search)}
        aria-current={active ? "page" : undefined}
        title={t(key)}
        className={cn(
          "group flex items-center gap-2.5 rounded-[4px] px-2 py-1.5 text-sm transition-all",
          yemen && !active && "font-semibold text-amber-400 hover:bg-amber-500/10",
          active && yemen && "bg-amber-500/15 font-semibold text-amber-300 ring-1 ring-amber-400/60",
          active && !yemen && "bg-primary/15 font-semibold text-primary ring-1 ring-primary/50",
          !active && !yemen && "text-muted-foreground hover:bg-accent/70 hover:text-foreground",
        )}
      >
        <span
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-[3px] transition-all",
            active && yemen
              ? "bg-amber-500 text-black"
              : active
                ? "bg-primary text-primary-foreground"
                : yemen
                  ? "bg-amber-500/15 text-amber-400 ring-1 ring-amber-400/40 group-hover:bg-amber-500/25"
                  : "bg-accent/60 group-hover:bg-accent",
          )}
        >
          <Icon className="h-4 w-4" />
        </span>
        <span className="truncate">{t(key)}</span>
        {href === "/notifications" && unreadCount > 0 && (
          <span className="ms-auto inline rounded-full bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground shadow-md">
            {unreadCount}
          </span>
        )}
      </Link>
    );
  };

  const drawerItem = ({ href, key, icon: Icon }: NavItem) => {
    const active = isActive(href);
    return (
      <Link
        key={href + key}
        href={href}
        onClick={() => {
          setSearchStr(new URL(href, window.location.origin).search);
          setDrawerOpen(false);
        }}
        aria-current={active ? "page" : undefined}
        className={cn(
          "flex items-center gap-2.5 rounded-[3px] px-3 py-2 text-sm transition-colors",
          active
            ? "bg-primary/15 text-primary font-semibold ring-1 ring-primary/40"
            : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
        )}
      >
        <Icon className="h-4 w-4 shrink-0" />
        <span className="truncate font-medium">{t(key)}</span>
        {href === "/notifications" && unreadCount > 0 && (
          <span className="ms-auto inline rounded-full bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground shadow-md">
            {unreadCount}
          </span>
        )}
      </Link>
    );
  };

  return (
    <div className="flex min-h-screen">
      <BootSplash />  {/* Batch 81: branded loading splash on refresh */}
      {/* Batch 81: ONE unified sidebar menu (desktop) — brand head + all surfaces in grouped sections; the old icon rail + "More" drawer button are gone on desktop (mobile keeps its bottom bar + drawer) */}
      <aside className="sticky top-0 hidden h-screen w-64 shrink-0 flex-col border-e border-border/60 bg-card/40 backdrop-blur-xl md:flex">
        <Link href="/dashboard" className="flex items-center gap-3 border-b border-border/40 px-4 py-4" title={t("appName")} aria-label={t("appName")}>
          <img src="/logo.png" alt="عبّاد إنتل — ABBAD INTEL" className="h-11 w-11 shrink-0 object-contain drop-shadow-[0_0_10px_rgba(45,212,191,0.35)]" />
          <span className="min-w-0">
            <span className="block truncate text-[15px] font-black leading-tight text-foreground">عبّاد إنتل</span>
            <span className="block font-mono text-[8.5px] font-bold tracking-[0.32em] text-teal-300/80" dir="ltr">ABBAD INTEL</span>
          </span>
        </Link>
        <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-3" aria-label={t("appName")}>
          <div>
            <p className="px-2 pb-1.5 text-[10px] font-bold tracking-wide text-muted-foreground/60">{t("nav_sec_main")}</p>
            <div className="space-y-0.5">{PRIMARY.map(sideItem)}</div>
          </div>
          {MORE_GROUPS.map((group) => (
            <div key={group.key}>
              <p className="px-2 pb-1.5 text-[10px] font-bold tracking-wide text-muted-foreground/60">{t(group.key)}</p>
              <div className="space-y-0.5">{group.items.map(sideItem)}</div>
            </div>
          ))}
        </nav>
        <div className="flex items-center gap-2 border-t border-border/50 px-3 py-3">
          {userLabel && (
            <Link href="/settings" title={userLabel} aria-label={userLabel} className="flex min-w-0 flex-1 items-center gap-2">
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold uppercase text-primary ring-1 ring-primary/30">{userLabel.slice(0, 1)}</span>
              <span className="min-w-0 truncate text-xs font-medium text-foreground" dir="ltr">{userLabel}</span>
            </Link>
          )}
          <ThemeToggle compact />
          <Button size="sm" variant="ghost" onClick={() => void handleLogout()} title={t("auth_logout")} aria-label={t("auth_logout")} className="h-9 w-9 rounded-xl p-0 text-muted-foreground hover:text-foreground">
            <LogOut className="h-4 w-4" />
          </Button>
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 border-b border-border/60 bg-background/85 backdrop-blur-md">
          <div className="border-b border-cyan-300/15 bg-cyan-300/5 px-4 py-1 text-center">
            <span className="font-mono text-[9px] font-bold tracking-[0.35em] text-cyan-200/70" dir="ltr">
              {lang === "ar" ? "غير مصنّف — استخبارات مفتوحة المصدر" : "UNCLASSIFIED — OPEN SOURCE INTELLIGENCE"}
            </span>
          </div>
          <div className="flex items-center justify-between gap-3 px-4 py-2.5">
            <div className="flex items-center gap-2 md:hidden">
              <Link href="/dashboard" className="flex items-center gap-2" aria-label={t("appName")}>
                <img src="/logo.png" alt={t("appName")} className="h-9 w-9 shrink-0" />
                {/* Batch 74: platform emblem */}
                <span className="font-bold tracking-tight">{t("appName")}</span>
              </Link>
            </div>
            <img src="/logo.png" alt={t("appName")} className="hidden h-10 w-10 shrink-0 md:block" />
            {/* Batch 74: platform emblem */}
            <div className="hidden min-w-0 flex-col justify-center md:flex">
              <span className="truncate text-[10px] leading-tight text-muted-foreground">
                {t("appName")}{activeGroup ? ` / ${t(activeGroup.key)}` : ""}
              </span>
              <h1 className="truncate text-base font-bold leading-tight tracking-tight text-foreground">{pageTitle}</h1>
            </div>
            <GlobalSearch />
            <div className="flex items-center gap-1">
              <Link href="/search" className="inline-flex h-9 w-9 items-center justify-center rounded-xl hover:bg-accent transition-colors md:hidden" title={t("nav_search")} aria-label={t("nav_search")}>
                <Search className="h-4 w-4" />
              </Link>
              <span className="md:hidden"><ThemeToggle compact /></span>
              <SystemHealthDot />
              <LiveBadge />
              <TopbarClock />
              {userLabel && (
                <span className="hidden items-center gap-2 sm:flex" title={userLabel}>
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold uppercase text-primary ring-1 ring-primary/30">{userLabel.slice(0, 1)}</span>
                  <span className="hidden max-w-28 truncate text-xs font-medium text-foreground lg:inline" dir="ltr">{userLabel}</span>
                </span>
              )}
              <div className="md:hidden">
                <LanguageSwitch />
              </div>
              <Button size="sm" variant="ghost" onClick={() => void handleLogout()} title={t("auth_logout")} aria-label={t("auth_logout")} className="rounded-lg md:hidden">
                <LogOut className="h-4 w-4" />
              </Button>
            </div>
          </div>
          <BreakingTicker />
        </header>
        <main className={cn("flex-1 p-4 lg:p-6", (pathname === "/" || pathname === "/dashboard" || pathname === "/map") && "p-0")}>
          <motion.div
            key={pathname}
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            transition={{ duration: 0.22, ease: "easeOut" }}
          >
            {children}
          </motion.div>
        </main>
        <div className="h-16 md:hidden" aria-hidden="true" />
        {/* Mobile bottom bar (Batch 12): Yemen first + More drawer */}
        <nav
          className="fixed inset-x-0 bottom-0 z-50 border-t border-border/60 bg-background/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden"
          aria-label={t("appName")}
        >
          <div className="grid grid-cols-5">
            {MOBILE_PRIMARY.map(({ href, key, icon: Icon }) => {
              const active = isActive(href);
              const yemen = href === "/yemen";
              return (
                <Link
                  key={href}
                  href={href}
                  onClick={() => setSearchStr(new URL(href, window.location.origin).search)}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative flex flex-col items-center gap-0.5 px-1 py-2 text-[10px] font-medium transition-colors",
                    active ? (yemen ? "text-amber-400" : "text-primary") : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {active && <span className={cn("absolute inset-x-6 top-0 h-0.5 rounded-full", yemen ? "bg-amber-400" : "bg-primary")} aria-hidden="true" />}
                  <Icon className="h-5 w-5" />
                  <span className="max-w-full truncate">{t(key)}</span>
                </Link>
              );
            })}
            <button
              type="button"
              onClick={() => setDrawerOpen(true)}
              aria-label={t("nav_more")}
              className="relative flex flex-col items-center gap-0.5 px-1 py-2 text-[10px] font-medium text-muted-foreground transition-colors hover:text-foreground"
            >
              <LayoutGrid className="h-5 w-5" />
              <span className="max-w-full truncate">{t("nav_more")}</span>
            </button>
          </div>
        </nav>
        {pathname !== "/dashboard" && (
          <footer className="border-t border-border/40 px-4 py-3 text-center text-xs text-muted-foreground">
            {t("appName")} — {t("tagline")}
          </footer>
        )}
      </div>

      {/* Batch 12: "More" drawer — all secondary surfaces in 3 groups */}
      {drawerOpen && (
        <div className="fixed inset-0 z-[60]" role="dialog" aria-modal="true" aria-label={t("nav_more")}>
          <button
            type="button"
            aria-label={t("nav_more")}
            className="absolute inset-0 bg-black/60 backdrop-blur-sm"
            onClick={() => setDrawerOpen(false)}
          />
          <aside className="animate-drawer absolute inset-y-0 start-0 flex w-[86vw] max-w-80 flex-col border-e border-border/70 bg-card/95 shadow-2xl backdrop-blur-xl">
            <div className="flex items-center justify-between gap-2 border-b border-border/60 px-4 py-3">
              <div className="flex min-w-0 items-center gap-2">
                <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-[3px] bg-primary text-primary-foreground">
                  <Crosshair className="h-4 w-4" />
                </span>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-bold">{t("appName")}</span>
                  <span className="block text-[10px] text-muted-foreground">{t("nav_more")}</span>
                </span>
              </div>
              <Button size="sm" variant="ghost" onClick={() => setDrawerOpen(false)} aria-label={t("nav_more")} className="h-8 w-8 rounded-lg p-0">
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="flex-1 space-y-4 overflow-y-auto p-3">
              <nav className="flex flex-col gap-0.5" aria-label={t("appName")}>
                {PRIMARY.map(drawerItem)}
              </nav>
              {MORE_GROUPS.map((group) => (
                <div key={group.key}>
                  <p className="hud-label flex items-center gap-2 px-2 pb-1.5">
                    <span className="text-primary">///</span>
                    <span>{t(group.key)}</span>
                    <span className="h-px flex-1 bg-border/60" aria-hidden="true" />
                  </p>
                  <nav className="flex flex-col gap-0.5" aria-label={t(group.key)}>
                    {group.items.map(drawerItem)}
                  </nav>
                </div>
              ))}
            </div>
            <div className="space-y-2 border-t border-border/60 p-3">
              <div className="rounded-xl border border-border/60 bg-accent/30 px-2.5 py-2">
                <p className="text-[10px] font-bold text-primary">{t("ui_free_tier")}</p>
                <p className="mt-0.5 text-[10px] leading-relaxed text-muted-foreground">{t("ui_free_tier_note")}</p>
              </div>
              {userLabel && (
                <div className="flex items-center gap-2 rounded-xl border border-border/60 bg-accent/30 px-2.5 py-2" title={userLabel}>
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-xs font-bold uppercase text-primary ring-1 ring-primary/30">{userLabel.slice(0, 1)}</span>
                  <span className="min-w-0">
                    <span className="block text-[9px] leading-none text-muted-foreground">{t("src_loggedInAs")}</span>
                    <span className="block truncate text-xs font-medium" dir="ltr">{userLabel}</span>
                  </span>
                </div>
              )}
              <div className="flex items-center justify-between gap-1">
                <LanguageSwitch compact />
                <Button size="sm" variant="ghost" onClick={() => void handleLogout()} title={t("auth_logout")} className="rounded-lg">
                  <LogOut className="h-3.5 w-3.5" />
                  <span className="ms-1 font-mono text-[10px]">{t("auth_logout")}</span>
                </Button>
              </div>
            </div>
          </aside>
        </div>
      )}
    </div>
  );
}
