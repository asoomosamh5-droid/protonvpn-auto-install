"use client";

import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { ScrollText } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState, Pagination } from "@/components/feed/states";
import { api } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useI18n } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const PAGE_SIZE = 25;
const COMMON_ACTIONS = [
  "auth.login_success", "auth.login_failed", "auth.register", "auth.logout",
  "auth.password_changed", "auth.password_reset_completed", "user.update",
  "user.delete", "user.password_reset_issued", "source.create", "source.update",
  "source.delete", "news.bookmarked", "news.verification_reviewed",
];

export default function AdminAuditPage() {
  const { t, lang } = useI18n();
  const [action, setAction] = useState("");
  const [page, setPage] = useState(1);

  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const isAdmin = (me.data?.roles ?? []).includes("ADMIN") || me.data?.is_superuser === true;

  const logs = useQuery({
    queryKey: ["audit-logs", { action, page }],
    queryFn: () => api.listAuditLogs({ action: action.trim() || undefined, page, size: PAGE_SIZE }),
    enabled: isAdmin,
  });

  if (me.isPending) return <LoadingState />;
  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold tracking-tight">{t("audit_title")}</h1>
        <Card className="p-6 text-center text-muted-foreground">{t("users_adminOnly")}</Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
        <ScrollText className="h-6 w-6 text-primary" />
        {t("audit_title")}
      </h1>

      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-[1fr_auto] items-end max-w-xl">
          <div className="space-y-1">
            <label className="text-xs font-medium text-muted-foreground" htmlFor="audit-action">{t("audit_action")}</label>
            <input
              id="audit-action"
              className={cn(inputCls, "w-full")}
              value={action}
              onChange={(e) => { setAction(e.target.value); setPage(1); }}
              list="audit-actions"
              dir="ltr"
              placeholder={t("audit_allActions")}
            />
            <datalist id="audit-actions">
              {COMMON_ACTIONS.map((a) => (
                <option key={a} value={a} />
              ))}
            </datalist>
          </div>
          <Button variant="outline" onClick={() => { setAction(""); setPage(1); }}>{t("clearAll")}</Button>
        </div>
      </Card>

      {logs.isPending ? (
        <LoadingState />
      ) : logs.isError ? (
        <ErrorState onRetry={() => void logs.refetch()} />
      ) : logs.data.items.length === 0 ? (
        <EmptyState message={t("noResults")} />
      ) : (
        <>
          <div className="space-y-2">
            {logs.data.items.map((log) => (
              <Card key={log.id} className="p-3">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <Badge variant="secondary" dir="ltr">{log.action}</Badge>
                  <span className="text-muted-foreground">{formatDate(log.created_at, lang)}</span>
                  {log.user_id !== null && <span className="text-xs text-muted-foreground" dir="ltr">user#{log.user_id}</span>}
                  {log.resource_type && (
                    <span className="text-xs text-muted-foreground" dir="ltr">
                      {log.resource_type}#{log.resource_id ?? "—"}
                    </span>
                  )}
                </div>
                {log.details && Object.keys(log.details).length > 0 && (
                  <p className="mt-1 text-xs text-muted-foreground break-words" dir="ltr">
                    {JSON.stringify(log.details).slice(0, 400)}
                  </p>
                )}
              </Card>
            ))}
          </div>
          <Pagination page={logs.data.page} total={logs.data.total} size={PAGE_SIZE} onChange={setPage} />
        </>
      )}
    </div>
  );
}
