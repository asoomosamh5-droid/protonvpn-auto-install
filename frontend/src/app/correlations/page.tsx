"use client";

import { LoadingState } from "@/components/feed/states";
import { Card } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { api, type EventCorrelationItem } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { useEffect, useState } from "react";

export default function CorrelationsPage() {
  const { t } = useI18n();
  const [eventId, setEventId] = useState<number | null>(null);
  const [correlations, setCorrelations] = useState<EventCorrelationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCorrelations = () => {
    if (eventId === null) return;
    api.listEventCorrelations(eventId)
      .then(({ items }) => setCorrelations(items))
      .catch((e: Error) => setError(e.message));
  };

  useEffect(() => {
    if (eventId !== null) loadCorrelations();
    setLoading(false);
  }, [eventId]);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold tracking-tight">{t("nav_correlations")}</h1>

      <Card className="space-y-3 p-4">
        <div className="flex gap-3">
          <label className="flex flex-col">{t("eventId")}</label>
            <input
              type="number"
              value={eventId ?? ""}
              onChange={(e) => {
                const id = parseInt(e.target.value) || null;
                setEventId(id);
                if (id !== null) loadCorrelations();
              }}
              className="border rounded p-2 w-48"
            />
          <Button variant="secondary" onClick={() => setEventId(null)}>
            {t("clear")}
          </Button>
        </div>

        {eventId !== null && (
          <div>
            <p className="text-sm text-muted-foreground">
              Event ID: {eventId}
            </p>
            {correlations.length > 0 ? (
              <table className="mt-3 w-full text-left">
                <thead className="bg-muted">
                  <tr>
                    <th className="p-3">ID</th>
                    <th className="p-3">{t("newsArticleId")}</th>
                    <th className="p-3">{t("relation")}</th>
                    <th className="p-3">{t("confidence")}</th>
                    <th className="p-3">{t("reviewStatus")}</th>
                    <th className="p-3">{t("reason")}</th>
                  </tr>
                </thead>
                <tbody>
                  {correlations.map((c) => (
                    <tr key={c.id} className="border-b">
                      <td className="p-3">{c.id}</td>
                      <td className="p-3">{c.news_article_id}</td>
                      <td className="p-3">{c.relation}</td>
                      <td className="p-3">{c.confidence ?? "-"}</td>
                      <td className="p-3">
                        <span
                          className={
                            c.review_status === "confirmed"
                              ? "bg-green-100 text-green-800"
                            : c.review_status === "rejected"
                              ? "bg-red-100 text-red-800"
                            : "bg-slate-100 text-slate-800"
                          }>
                          {c.review_status}
                        </span>
                      </td>
                      <td className="p-3 text-sm text-muted-foreground">{c.reason ?? "-"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <p className="text-sm text-muted-foreground">{t("empty")}</p>
            )}
          </div>
        )}
      </Card>
    </div>
  );
}
