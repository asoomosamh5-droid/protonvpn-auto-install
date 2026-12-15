"use client";

import { LoadingState } from "@/components/feed/states";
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
  if (error) return <p className="text-destructive">{error}</p>;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_satellite")}</h1>
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-muted">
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
                <tr key={s.id} className="border-b">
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
