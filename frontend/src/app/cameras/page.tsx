"use client";

import { LoadingState } from "@/components/feed/states";
import { Card } from "@/components/ui/card";
import { api, type CameraListResponse } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useEffect, useState } from "react";

export default function CamerasPage() {
  const { t } = useI18n();
  const [cameras, setCameras] = useState<CameraListResponse["items"]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.getCameras({ enabled_only: true })
      .then(({ items }) => setCameras(items))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState rows={5} />;
  if (error) return <p className="text-destructive">{error}</p>;

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_cameras")}</h1>
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left">
            <thead className="bg-muted">
              <tr>
                <th className="p-3">ID</th>
                <th className="p-3">{t("name")}</th>
                <th className="p-3">{t("status")}</th>
                <th className="p-3">{t("type")}</th>
                <th className="p-3">{t("country")}</th>
              </tr>
            </thead>
            <tbody>
              {cameras.map((c) => (
                <tr key={c.id} className="border-b">
                  <td className="p-3">{c.id}</td>
                  <td className="p-3">{c.name}</td>
                  <td className="p-3">{c.is_enabled ? t("src_stateActive") : t("src_stateDisabled")}</td>
                  <td className="p-3">{c.camera_type}</td>
                  <td className="p-3">{c.country_code ?? t("unknown")}</td>
                </tr>
              ))}
              {cameras.length === 0 && (
                <tr>
                  <td colSpan={5} className="p-8 text-center text-muted-foreground">{t("empty")}</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
