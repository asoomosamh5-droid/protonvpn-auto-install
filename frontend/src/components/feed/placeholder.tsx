"use client";

import { Construction } from "lucide-react";

import { Card } from "@/components/ui/card";
import { useI18n, type DictKey } from "@/lib/i18n";

export function PlaceholderPage({ titleKey }: { titleKey: DictKey }) {
  const { t } = useI18n();
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t(titleKey)}</h1>
      <Card className="mx-auto max-w-lg p-10 text-center space-y-3">
        <Construction className="mx-auto h-10 w-10 text-muted-foreground" />
        <p className="font-semibold">{t("soon_title")}</p>
        <p className="text-sm text-muted-foreground">{t("soon_body")}</p>
      </Card>
    </div>
  );
}
