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
  LogOut,
  Map as MapIcon,
  MapPin,
  Moon,
  Network,
  Newspaper,
  PanelLeft,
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
  Zap,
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

type NavItem = { href: string; key: DictKey; icon: typeof LayoutDashboard };
const NAV_GROUPS: { key: DictKey; items: NavItem[] }[] = [
  {
    key: "nav_g_command_center",
    items: [
      { href: "/dashboard", key: "nav_dashboard_map", icon: LayoutDashboard },
      { href: "/map", key: "nav_map", icon: MapIcon },
      { href: "/news", key: "nav_news", icon: Newspaper },
      { href: "/news?bookmarks=1", key: "nav_bookmarks", icon: Bookmark },
      { href: "/breaking", key: "nav_breaking", icon: Zap },
      { href: "/search", key: "nav_search", icon: Search },
    ],
  },
  {
    key: "nav_g_monitoring",
    items: [
      { href: "/yemen", key: "nav_yemen", icon: MapPin },
      { href: "/middle-east", key: "nav_middleEast", icon: Globe2 },
      { href: "/world", key: "nav_world", icon: Globe },
      { href: "/cameras", key: "nav_cameras", icon: Video },
      { href: "/social", key: "nav_social", icon: Share2 },
      { href: "/media", key: "nav_media", icon: Images },
      { href: "/satellite", key: "nav_satellite", icon: Satellite },
      { href: "/live", key: "nav_live_tv", icon: Tv },
    ],
  },
  {
    key: "nav_g_analysis",
    items: [
      { href: "/ai", key: "nav_ai", icon: BrainCircuit },
      { href: "/threats", key: "nav_threats", icon: ShieldAlert },
      { href: "/alerts", key: "nav_alerts", icon: BellRing },
      { href: "/notifications", key: "nav_notifications", icon: Bell },
      { href: "/reports", key: "nav_reports", icon: FileText },
      { href: "/correlations", key: "nav_correlations", icon: Workflow },
      { href: "/entities", key: "nav_entities", icon: Network },
      { href: "/timeline", key: "nav_timeline", icon: History },
    ],
  },
  {
    key: "nav_g_sources",
    items: [
      { href: "/sources", key: "nav_sources", icon: Database },
      { href: "/json-sources", key: "nav_json_sources", icon: FileJson },
    ],
  },
  {
    key: "nav_g_system",
    items: [
      { href: "/system-health", key: "nav_health", icon: Activity },
      { href: "/admin/users", key: "nav_users", icon: Users },
      { href: "/admin/audit", key: "nav_audit", icon: ClipboardList },
      { href: "/settings", key: "nav_settings", icon: Settings },
    ],
  },
];
const NAV: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);
/* Mobile bottom bar: the five primary surfaces, always one tap away. */
const MOBILE_PRIMARY: NavItem[] = ["/dashboard", "/news", "/map", "/social", "/cameras"]
  .map((href) => NAV.find((n) => n.href === href))
  .filter((n): n is NavItem => Boolean(n));

const BARE_PREFIXES = ["/login", "/register", "/forgot", "/change-password"];
const STORAGE_COLLAPSED = "abbad-sidebar-collapsed";

function TopbarClock() {
  const { lang } = useI18n();
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  const locale = lang === "ar" ? "ar" : "en";
  const time = new Intl.DateTimeFormat(locale, { hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }).format(now);
  const date = new Intl.DateTimeFormat(locale, { weekday: "short", day: "numeric", month: "short" }).format(now);
  const tz = (() => { try { return Intl.DateTimeFormat("en", { timeZoneName: "short" }).formatToParts(now).find((p) => p.type === "timeZoneName")?.value ?? ""; } catch { return ""; } })();
  return (
    <div className="hidden xl:block text-end leading-tight" dir="ltr">
      <p className="font-mono text-sm font-semibold tabular-nums text-primary">{time} <span className="text-[10px] text-muted-foreground">{tz}</span></p>
      <p className="text-[11px] leading-none text-muted-foreground">{date}</p>
    </div>
  );
}

function SystemHealthDot() {
  const health = useQuery({ queryKey: ["top-health"], queryFn: api.getHealth, refetchInterval: 30000, retry: false });
  const ok = health.data?.status === "ok" || health.data?.status === "healthy";
  return (
    <Link href="/system-health" className="inline-flex items-center gap-1.5 text-xs" title={health.data?.status ?? ""}>
      <span className={cn("h-2 w-2 rounded-full shrink-0", health.isError ? "bg-destructive" : ok ? "bg-success" : "bg-warning animate-pulse")} />
      <span className="hidden lg:inline font-mono text-[10px] text-muted-foreground">{health.isError ? "ERR" : (health.data?.status ?? "…")}</span>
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
      className="relative hidden w-56 transition-all duration-200 focus-within:w-80 md:block lg:w-72"
      onSubmit={(e) => { e.preventDefault(); const q = value.trim(); if (q) router.push(`/news?q=${encodeURIComponent(q)}`); }}
      role="search"
    >
      <Search className="absolute start-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground pointer-events-none" />
      <input
        ref={inputRef}
        value={value}
        onChange={(e) => setValue(e.target.value)}
        placeholder={t("top_search")}
        className="h-9 w-full rounded-full border border-input bg-background/60 ps-9 pe-14 text-sm placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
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

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname() || "/";
  const router = useRouter();
  const queryClient = useQueryClient();
  const { t, lang } = useI18n();
  const [mounted, setMounted] = useState(false);
  const [authed, setAuthed] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [searchStr, setSearchStr] = useState("");

  const bare = BARE_PREFIXES.some((p) => pathname === p || pathname.startsWith(p + "/"));

  useEffect(() => {
    setSearchStr(window.location.search);
  }, [pathname]);

  useEffect(() => {
    setMounted(true);
    try {
      setCollapsed(window.localStorage.getItem(STORAGE_COLLAPSED) === "1");
    } catch { /* keep default */ }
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

  const toggleCollapsed = () => {
    setCollapsed((v) => {
      const next = !v;
      try { window.localStorage.setItem(STORAGE_COLLAPSED, next ? "1" : "0"); } catch { /* noop */ }
      return next;
    });
  };

  const handleLogout = async () => {
    await api.logout();
    queryClient.clear();
    setAuthed(false);
    router.replace("/login");
  };

  if (bare) return <>{children}</>;

  if (!mounted || !authed) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-background">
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

  const renderItem = (href: string, key: DictKey, Icon: typeof LayoutDashboard, vertical: boolean, num?: number) => (
    <Link
      key={href + key}
      href={href}
      onClick={() => setSearchStr(new URL(href, window.location.origin).search)}
      title={collapsed && vertical ? t(key) : undefined}
      aria-current={isActive(href) ? "page" : undefined}
      className={cn(
        "group relative flex items-center gap-2.5 rounded-xl px-3 py-2 text-sm whitespace-nowrap transition-colors duration-200",
        isActive(href)
          ? "bg-gradient-to-r from-primary/20 via-primary/10 to-transparent text-primary font-semibold shadow-[inset_0_0_0_1px_hsl(var(--primary)/0.35)]"
          : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
      )}
    >
      {isActive(href) && (
        <motion.span
          initial={{ scaleY: 0 }}
          animate={{ scaleY: 1 }}
          transition={{ duration: 0.25, ease: "easeOut" }}
          className="absolute inset-y-1 start-0 w-[3px] origin-center bg-primary rounded-r-sm shadow-[0_0_10px_hsl(var(--primary)/0.8)]"
          aria-hidden="true"
        />
      )}
      {num !== undefined && !(collapsed && vertical) && (
        <span className="font-mono text-[9px] tabular-nums text-primary/60" dir="ltr">{String(num).padStart(2, "0")}</span>
      )}
      <span className={cn(
        "flex h-7 w-7 shrink-0 items-center justify-center rounded-xl transition-colors",
        isActive(href) ? "bg-primary text-primary-foreground shadow-lg shadow-primary/35" : "bg-accent/50 group-hover:bg-accent/80 group-hover:text-foreground",
      )}>
        <Icon className="h-4 w-4" />
      </span>
      {!(collapsed && vertical) && <span className="truncate font-medium">{t(key)}</span>}
      {href === "/notifications" && (unread.data?.unread ?? 0) > 0 && (
        <span className="ms-auto inline rounded-full bg-destructive px-1.5 py-0.5 text-[10px] font-bold text-destructive-foreground shadow-md">
          {unread.data!.unread}
        </span>
      )}
    </Link>
  );

  const navList = (vertical: boolean) => {
    if (!vertical) {
      return (
        <nav className="flex gap-1 flex-row overflow-x-auto scrollbar-hide pb-1" aria-label={t("appName")}>
          {NAV.map(({ href, key, icon }) => renderItem(href, key, icon, false))}
        </nav>
      );
    }
    return (
      <nav className="flex flex-col gap-1.5" aria-label={t("appName")}>
        {NAV_GROUPS.map((group) => (
          <div key={group.key}>
            {!collapsed && (
              <p className="hud-label flex items-center gap-2 px-2.5 pb-1 pt-1">
                <span className="text-primary">///</span>
                <span>{t(group.key)}</span>
                <span className="h-px flex-1 bg-border/60" aria-hidden="true" />
              </p>
            )}
            <div className="flex flex-col gap-0.5 px-1">
              {group.items.map((item) => renderItem(item.href, item.key, item.icon, true, NAV.findIndex((n) => n.href === item.href && n.key === item.key) + 1))}
            </div>
          </div>
        ))}
      </nav>
    );
  };

  const userLabel = me.data?.username || me.data?.email || "";
  const pageTitle = (() => {
    if (pathname === "/news" && isBookmarksView) return t("nav_bookmarks");
    const match = NAV.filter((n) => n.href !== "/news?bookmarks=1").sort((a, b) => b.href.length - a.href.length)
      .find((n) => { const base = n.href.split("?")[0]; return base === "/dashboard" ? (pathname === "/dashboard" || pathname === "/") : pathname === base || pathname.startsWith(base + "/"); });
    return match ? t(match.key) : t("appName");
  })();
  const activeGroup = NAV_GROUPS.find((g) => g.items.some((i) => isActive(i.href)));

  return (
    <div className="flex min-h-screen">
      {/* Sidebar (desktop) */}
      <aside
        className={cn(
          "hidden md:flex shrink-0 flex-col border-e border-primary/20 bg-gradient-to-b from-primary/5 via-[hsl(var(--card)/0.7)] to-[hsl(var(--card)/0.5)] backdrop-blur-xl sticky top-0 h-screen transition-all duration-300 shadow-[inset_-1px_0_0_0_hsl(var(--primary)/0.1)]",
          collapsed ? "w-[4.5rem]" : "w-60",
        )}
      >
        <div className="px-3 py-3 border-b border-primary/15 flex items-start justify-between gap-2">
          {!collapsed && (
            <div className="min-w-0">
              <div className="flex items-center gap-2">
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/50 shadow-lg shadow-primary/25 ring-1 ring-primary/60">
                  <Crosshair className="h-4 w-4 text-primary-foreground" />
                </span>
                <span className="min-w-0">
                  <span className="block font-bold tracking-tight text-foreground truncate">{t("appName")}</span>
                  <span className="block text-[10px] leading-snug text-muted-foreground">{t("tagline")}</span>
                  <span className="hud-label mt-1 block text-primary/80" dir="ltr">OSINT // COMMAND</span>
                </span>
              </div>
            </div>
          )}
          <Button size="sm" variant="ghost" onClick={toggleCollapsed} title={t("collapseSidebar")} aria-label={t("collapseSidebar")} className="rounded-lg">
            <PanelLeft className="h-4 w-4" />
          </Button>
        </div>
        <div className="flex-1 overflow-y-auto p-2.5">{navList(true)}</div>
        <div className="p-2.5 border-t border-primary/15 space-y-2">
          {!collapsed && (
            <div className="rounded-xl border border-border/60 bg-accent/30 px-2.5 py-2">
              <p className="text-[10px] font-bold text-primary">{t("ui_free_tier")}</p>
              <p className="mt-0.5 text-[10px] leading-relaxed text-muted-foreground">{t("ui_free_tier_note")}</p>
            </div>
          )}
          {!collapsed && userLabel && (
            <div className="flex items-center gap-2 rounded-xl border border-border/60 bg-accent/30 px-2.5 py-2" title={userLabel}>
              <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-primary text-xs font-bold uppercase ring-1 ring-primary/30">{userLabel.slice(0, 1)}</span>
              <span className="min-w-0">
                <span className="block text-[9px] leading-none text-muted-foreground">{t("src_loggedInAs")}</span>
                <span className="block truncate text-xs font-medium text-foreground" dir="ltr">{userLabel}</span>
              </span>
            </div>
          )}
          <div className="flex items-center gap-1 flex-wrap">
            <LiveBadge />
            <ThemeToggle compact={collapsed} />
            {!collapsed && <LanguageSwitch compact />}
            <Button size="sm" variant="ghost" onClick={() => void handleLogout()} title={t("auth_logout")} className="rounded-lg">
              <LogOut className="h-3.5 w-3.5" />
              {!collapsed && <span className="ms-1 font-mono text-[10px]">{t("auth_logout")}</span>}
            </Button>
          </div>
        </div>
      </aside>

      {/* Main column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-40 border-b border-primary/20 bg-background/80 backdrop-blur-md">
          <div className="border-b border-primary/25 bg-primary/8 px-4 py-1.5 text-center">
            <span className="hud-label text-primary/80 font-bold">
              {lang === "ar" ? "غير مصنّف — استخبارات مفتوحة المصدر" : "UNCLASSIFIED — OPEN SOURCE INTELLIGENCE"}
            </span>
          </div>
          <div className="flex items-center justify-between gap-3 px-4 py-2.5">
            <div className="flex items-center gap-2 md:hidden">
              <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-primary to-primary/40">
                <Radio className="h-4 w-4 text-primary-foreground" />
              </span>
              <span className="font-bold tracking-tight">{t("appName")}</span>
            </div>
            <div className="hidden md:flex min-w-0 flex-col justify-center">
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
              <SystemHealthDot />
              <LiveBadge />
              <ThemeToggle />
              <TopbarClock />
              <Link href="/notifications" className="relative inline-flex items-center justify-center h-9 w-9 rounded-xl hover:bg-accent transition-colors" title={t("nav_notifications")} aria-label={t("nav_notifications")}>
                <Bell className="h-4 w-4" />
                {(unread.data?.unread ?? 0) > 0 && (
                  <span className="absolute -top-1 -end-1 rounded-full bg-destructive px-1.5 py-[1px] text-[9px] font-bold leading-none text-destructive-foreground shadow-md">
                    {unread.data!.unread}
                  </span>
                )}
              </Link>
              {userLabel && (
                <span className="hidden sm:flex items-center gap-2" title={userLabel}>
                  <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/15 text-primary text-xs font-bold uppercase ring-1 ring-primary/30">{userLabel.slice(0, 1)}</span>
                  <span className="hidden lg:inline max-w-28 truncate text-xs font-medium text-foreground" dir="ltr">{userLabel}</span>
                </span>
              )}
              <div className="md:hidden">
                <LanguageSwitch />
              </div>
              <Button size="sm" variant="ghost" onClick={() => void handleLogout()} title={t("auth_logout")} aria-label={t("auth_logout")} className="rounded-lg">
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
        {/* Mobile primary navigation (Batch 8) */}
        <nav
          className="fixed inset-x-0 bottom-0 z-50 border-t border-primary/25 bg-background/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-md md:hidden"
          aria-label={t("appName")}
        >
          <div className="grid grid-cols-5">
            {MOBILE_PRIMARY.map(({ href, key, icon: Icon }) => {
              const active = isActive(href);
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "relative flex flex-col items-center gap-0.5 px-1 py-2 text-[10px] font-medium transition-colors",
                    active ? "text-primary" : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {active && <span className="absolute inset-x-6 top-0 h-0.5 rounded-full bg-primary" aria-hidden="true" />}
                  <Icon className="h-5 w-5" />
                  <span className="max-w-full truncate">{t(key)}</span>
                </Link>
              );
            })}
          </div>
        </nav>
        {pathname !== "/dashboard" && (
          <footer className="border-t border-primary/10 px-4 py-3 text-center text-xs text-muted-foreground">
            {t("appName")} — {t("tagline")}
          </footer>
        )}
      </div>
    </div>
  );
}
