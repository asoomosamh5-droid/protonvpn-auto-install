"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Bell, CheckCheck, Eye, Mail, Settings2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { LoginGate } from "@/components/feed/login-gate";
import { ApiError, api, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";
import { formatDate } from "@/lib/format";

export function NotificationsCenter() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [authed, setAuthed] = useState(() => typeof window !== "undefined" && getToken() !== null);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [prefsOpen, setPrefsOpen] = useState(false);

  const list = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["notifications", unreadOnly],
    queryFn: ({ pageParam = 1 }) => api.getNotifications({ page: pageParam, size: 20, unread_only: unreadOnly || undefined }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    enabled: authed,
    retry: false,
  });
  const notifItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<number, NonNullable<typeof list.data>["pages"][number]["items"][number]>();
    for (const p of list.data?.pages ?? []) for (const it of p.items) if (!seen.has(it.id)) seen.set(it.id, it);
    return [...seen.values()];
  }, [list.data]);
  const unread = useQuery({
    queryKey: ["notif-unread"],
    queryFn: api.getUnreadCount,
    enabled: authed,
    retry: false,
  });
  const prefs = useQuery({
    queryKey: ["notif-prefs"],
    queryFn: api.getNotificationPrefs,
    enabled: authed && prefsOpen,
    retry: false,
  });

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ["notifications"] });
    queryClient.invalidateQueries({ queryKey: ["notif-unread"] });
  };
  const readMut = useMutation({ mutationFn: api.readNotification, onSuccess: invalidate });
  const readAllMut = useMutation({ mutationFn: api.readAllNotifications, onSuccess: invalidate });
  const archiveMut = useMutation({ mutationFn: api.archiveNotification, onSuccess: invalidate });

  const [prefForm, setPrefForm] = useState({ in_app_enabled: true, browser_enabled: false });
  const [prefErr, setPrefErr] = useState("");
  const savePrefs = useMutation({
    mutationFn: () => api.updateNotificationPrefs({ ...prefForm, email_enabled: false }),
    onSuccess: () => { queryClient.invalidateQueries({ queryKey: ["notif-prefs"] }); setPrefsOpen(false); },
    onError: (e) => setPrefErr(e instanceof ApiError ? e.message : String(e)),
  });
  const openPrefs = () => {
    setPrefsOpen((v) => !v);
    const p = prefs.data as Record<string, unknown> | undefined;
    if (p) setPrefForm({
      in_app_enabled: Boolean(p.in_app_enabled ?? true),
      browser_enabled: Boolean(p.browser_enabled ?? false),
    });
  };

  if (!authed) {
    return (
      <div className="space-y-5">
        <h1 className="text-2xl font-bold">{t("notif_title")}</h1>
        <LoginGate onAuthed={() => setAuthed(true)} />
      </div>
    );
  }

  const emailStatus = (prefs.data as Record<string, unknown> | undefined)?.email_status;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-bold flex items-center gap-2"><Bell className="h-6 w-6" />{t("notif_title")}</h1>
        {(unread.data?.unread ?? 0) > 0 && <Badge className="bg-destructive text-destructive-foreground">{unread.data!.unread} {t("notif_unread")}</Badge>}
        <span className="ms-auto flex flex-wrap gap-1">
          <Button size="sm" variant={unreadOnly ? "default" : "outline"} onClick={() => { setUnreadOnly((v) => !v); }}>{t("notif_unread")}</Button>
          <Button size="sm" variant="outline" disabled={readAllMut.isPending || (unread.data?.unread ?? 0) === 0} onClick={() => readAllMut.mutate()}><CheckCheck className="me-1 h-4 w-4" />{t("notif_readAll")}</Button>
          <Button size="sm" variant="outline" onClick={openPrefs}><Settings2 className="me-1 h-4 w-4" />{t("notif_prefs")}</Button>
        </span>
      </div>

      {prefsOpen && (
        <Card className="p-4 space-y-3">
          <h2 className="font-semibold">{t("notif_prefs")}</h2>
          {prefs.isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p> : (
            <>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={prefForm.in_app_enabled} onChange={(e) => setPrefForm((f) => ({ ...f, in_app_enabled: e.target.checked }))} />
                {t("notif_inApp")}
              </label>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={prefForm.browser_enabled} onChange={(e) => setPrefForm((f) => ({ ...f, browser_enabled: e.target.checked }))} />
                {t("notif_browser")}
              </label>
              <p className="flex items-center gap-2 text-sm text-muted-foreground">
                <Mail className="h-4 w-4" />
                {t("notif_email")}: <Badge variant="outline" dir="ltr">{String(emailStatus ?? "not_configured")}</Badge>
                <span>{t("notif_emailOff")}</span>
              </p>
              {prefErr && <p className="text-sm text-destructive">{prefErr}</p>}
              <div className="flex gap-2">
                <Button size="sm" disabled={savePrefs.isPending} onClick={() => savePrefs.mutate()}>{t("save")}</Button>
                <Button size="sm" variant="outline" onClick={() => setPrefsOpen(false)}>{t("cancel")}</Button>
              </div>
            </>
          )}
        </Card>
      )}

      {list.isLoading ? <LoadingState rows={4} /> : list.isError ? <ErrorState onRetry={() => list.refetch()} /> : notifItems.length === 0 ? (
        <EmptyState message={t("notif_empty")} />
      ) : (
        <>
          <div className="space-y-2">
            {notifItems.map((n) => (
              <Card key={n.id} className={`p-3.5 ${n.is_read ? "opacity-75" : "border-primary/40"}`}>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="outline" dir="ltr">{n.type}</Badge>
                  <span className="font-medium" dir="auto">{n.title}</span>
                  {!n.is_read && <Badge>{t("notif_unread")}</Badge>}
                  <span className="ms-auto text-xs text-muted-foreground">{formatDate(n.created_at, lang)}</span>
                </div>
                <p className="text-sm mt-1" dir="auto">{n.message}</p>
                {n.read_at && <p className="text-xs text-muted-foreground mt-1">{n.read_at ? formatDate(n.read_at, lang) : ""}</p>}
                <div className="flex gap-1 mt-2">
                  {!n.is_read && (
                    <Button size="sm" variant="ghost" disabled={readMut.isPending} onClick={() => readMut.mutate(n.id)}><Eye className="me-1 h-4 w-4" />{t("notif_unread")}</Button>
                  )}
                  <Button size="sm" variant="ghost" disabled={archiveMut.isPending} onClick={() => archiveMut.mutate(n.id)}><Archive className="me-1 h-4 w-4" />{t("notif_archive")}</Button>
                </div>
              </Card>
            ))}
          </div>
          <InfiniteSentinel hasNext={!!list.hasNextPage} loading={list.isFetchingNextPage} shown={notifItems.length} total={list.data?.pages[0]?.total ?? 0} onLoadMore={() => void list.fetchNextPage()} />
        </>
      )}
    </div>
  );
}
