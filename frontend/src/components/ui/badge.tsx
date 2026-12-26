"use client";
import { forwardRef, type HTMLAttributes } from "react";
import { cn } from "@/lib/utils";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  variant?: "default" | "secondary" | "destructive" | "accent" | "outline";
}

export const Badge = forwardRef<HTMLSpanElement, BadgeProps>(
  ({ className, variant = "secondary", ...props }, ref) => (
    <span
      ref={ref}
      className={cn(
        "inline-flex items-center rounded-[2px] border px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset",
        variant === "secondary"
          ? "bg-muted text-muted-foreground"
          : variant === "default"
            ? "bg-background text-foreground"
            : variant === "destructive"
              ? "bg-destructive text-destructive-foreground"
              : variant === "accent"
                ? "bg-accent text-accent-foreground"
                : variant === "outline"
                  ? "border text-foreground bg-transparent"
                  : "",
        className
      )}
      {...props}
    />
  )
);
Badge.displayName = "Badge";

export const BadgeContent = ({
  className,
  children,
  variant = "secondary",
  ...props
}: BadgeProps) => (
  <Badge variant={variant} className={className} {...props}>
    {children}
  </Badge>
);

BadgeContent.displayName = "BadgeContent";
