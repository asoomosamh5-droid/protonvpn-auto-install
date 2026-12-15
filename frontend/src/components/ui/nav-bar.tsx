"use client";
import Link from "next/link";
import { cn } from "@/lib/utils";
import { Badge } from "./badge";
import { useI18n } from "@/lib/i18n";

/** Legacy top bar (unused by AppShell); kept rebranded for any embed use. */
export function NavBar() {
  const { t } = useI18n();
  return (
    <nav className={cn(
      "sticky top-0 z-50 w-full border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/60",
      "dark:border-muted"
    )}>
      <div className="flex h-14 items-center justify-between px-4 mx-auto max-w-7xl">
        <div className="flex items-center gap-4">
          <Link href="/" className="text-xl font-bold tracking-tight text-primary">{t("appName")}</Link>
          <Badge variant="secondary" className="text-xs">v1.0</Badge>
        </div>
        <div className="flex items-center gap-3 text-sm text-muted-foreground">
          <span>{t("tagline")}</span>
        </div>
      </div>
    </nav>
  );
}
