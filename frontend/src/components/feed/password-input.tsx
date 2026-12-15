"use client";

import { useState } from "react";
import { Eye, EyeOff } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";

export function PasswordField({
  label,
  value,
  onChange,
  autoComplete,
  required = true,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  autoComplete?: string;
  required?: boolean;
}) {
  const { t } = useI18n();
  const [show, setShow] = useState(false);
  return (
    <div className="space-y-1">
      <span className="text-xs font-medium text-muted-foreground">{label}</span>
      <div className="relative">
        <input
          className={cn(inputCls, "pe-10")}
          type={show ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required={required}
          autoComplete={autoComplete}
          dir="ltr"
        />
        <Button
          type="button"
          size="sm"
          variant="ghost"
          className="absolute end-1 top-1/2 -translate-y-1/2 h-7 px-1.5"
          onClick={() => setShow((s) => !s)}
          title={show ? t("auth_hidePw") : t("auth_showPw")}
          aria-label={show ? t("auth_hidePw") : t("auth_showPw")}
        >
          {show ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
        </Button>
      </div>
    </div>
  );
}

export const authInputCls = inputCls;
export const authLabelCls = "text-xs font-medium text-muted-foreground";
