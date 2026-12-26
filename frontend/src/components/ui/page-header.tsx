import type { LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

/**
 * Batch 12 (restyled; Batch 8 adopted it everywhere): one bold page
 * header for every section — gradient icon chip, accent bar, large
 * title, muted subtitle and optional actions. Titles stay localized
 * by callers via the i18n dictionary.
 */
export function PageHeader({
  title,
  subtitle,
  icon: Icon,
  actions,
  tone = "default",
  className,
}: {
  title: string;
  subtitle?: string;
  icon?: LucideIcon;
  actions?: ReactNode;
  tone?: "default" | "destructive";
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-start justify-between gap-3", className)}>
      <div className="flex min-w-0 items-start gap-3.5">
        {Icon && (
          <span
            className={cn(
              "mt-1 flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl shadow-lg",
              tone === "destructive"
                ? "bg-gradient-to-br from-destructive to-destructive/60 text-white shadow-destructive/30"
                : "bg-gradient-to-br from-primary to-primary/60 text-primary-foreground shadow-primary/30 ring-1 ring-primary/50",
            )}
          >
            <Icon className="h-6 w-6" />
          </span>
        )}
        <div className="min-w-0">
          <span
            aria-hidden="true"
            className={cn(
              "mb-1.5 block h-1 w-12 rounded-full",
              tone === "destructive"
                ? "bg-gradient-to-l from-destructive to-transparent"
                : "bg-gradient-to-l from-primary to-transparent",
            )}
          />
          <h1
            className={cn(
              "text-balance text-3xl font-black tracking-tight",
              tone === "destructive" && "text-destructive",
            )}
          >
            {title}
          </h1>
          {subtitle && (
            <p className="mt-1.5 max-w-3xl text-sm leading-relaxed text-muted-foreground md:text-[15px]">
              {subtitle}
            </p>
          )}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
