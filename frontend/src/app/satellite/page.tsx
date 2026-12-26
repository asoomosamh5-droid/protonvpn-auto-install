"use client";

import { Satellite } from "lucide-react";

import { LoadingState } from "@/components/feed/states";
import { PageHeader } from "@/components/ui/page-header";
import { Card } from "@/components/ui/card";
import { api, type SatelliteSceneItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useEffect, useState } from "react";

export default function SatellitePage() {
  const { t } = useI18n();
  const [scenes, setScenes] = useState<SatelliteSceneItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.searchSatellites({})
      .then(({ items }) => setScenes(items))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState rows={5} />;
  if (error) return (
    <div className="page-shell">
      <PageHeader icon={Satellite} title={t("nav_satellite")} subtitle={t("tagline")} />
      <p className="surface-card border-destructive/50 p-4 text-sm text-destructive" role="alert">{error}</p>
    </div>
  );

  return (
    <div className="page-shell">
      <PageHeader icon={Satellite} title={t("nav_satellite")} subtitle={t("tagline")} />
      <Card className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-start">
            <thead className="bg-primary/5 text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="p-3">ID</th>
                <th className="p-3">{t("sat_provider")}</th>
                <th className="p-3">{t("sat_satellite")}</th>
                <th className="p-3">{t("sat_productType")}</th>
                <th className="p-3">{t("sat_cloudCover")}</th>
                <th className="p-3">{t("sat_acquisitionType")}</th>
              </tr>
            </thead>
            <tbody>
              {scenes.map((s) => (
                <tr key={s.id} className="border-b transition-colors last:border-b-0 hover:bg-accent/40">
                  <td className="p-3">{s.id}</td>
                  <td className="p-3">{s.provider_id ?? "-"}</td>
                  <td className="p-3">{s.satellite_name ?? "-"}</td>
                  <td className="p-3">{s.product_type ?? "-"}</td>
                  <td className="p-3 text-sm text-muted-foreground">{s.cloud_cover_percentage ?? "-"}</td>
                  <td className="p-3">{s.acquisition_type ?? "-"}</td>
                </tr>
              ))}
              {scenes.length === 0 && (
                <tr>
                  <td colSpan={6} className="p-8 text-center text-muted-foreground">{t("empty")}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
