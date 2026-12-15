"use client";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { useI18n } from "@/lib/i18n";
import { useLiveFeed } from "@/lib/use-live";
import { cn } from "@/lib/utils";

export default function SettingsPage() {
  const { t, lang, setLang } = useI18n();
  const live = useLiveFeed();

  return (
    <div className="space-y-4 max-w-2xl">
      <h1 className="text-2xl font-bold tracking-tight">{t("settings_title")}</h1>

      <Card className="p-4 space-y-3">
        <h2 className="font-semibold">{t("settings_lang")}</h2>
        <div className="flex gap-2">
          <Button variant={lang === "ar" ? "default" : "outline"} onClick={() => setLang("ar")}>
            {t("arabic")}
          </Button>
          <Button variant={lang === "en" ? "default" : "outline"} onClick={() => setLang("en")}>
            English
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">{t("settings_note")}</p>
      </Card>

      <Card className="p-4 space-y-2 text-sm">
        <div className="flex justify-between gap-3">
          <span className="text-muted-foreground">{t("settings_api")}</span>
          <code dir="ltr" className="text-xs">/api/v1 (Next.js rewrite → backend :8000)</code>
        </div>
        <div className="flex justify-between gap-3">
          <span className="text-muted-foreground">{t("settings_ws")}</span>
          <span className="inline-flex items-center gap-1.5">
            <span className={cn("h-2 w-2 rounded-full", live === "live" ? "bg-emerald-400" : live === "connecting" ? "bg-amber-400" : "bg-destructive")} />
            {live === "live" ? t("live") : live === "connecting" ? t("connecting") : t("disconnected")}
          </span>
        </div>
      </Card>
    </div>
  );
}
