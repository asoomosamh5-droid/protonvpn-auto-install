"use client";

import { useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, Copy, KeyRound, Trash2, Users } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, ErrorState, LoadingState } from "@/components/feed/states";
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { ApiError, api, type AdminUserItem } from "@/lib/api";
import { formatDate } from "@/lib/format";
import { useI18n, type DictKey } from "@/lib/i18n";
import { cn } from "@/lib/utils";

const inputCls =
  "h-9 rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const PAGE_SIZE = 20;
const ROLES = ["VIEWER", "ANALYST", "EDITOR", "ADMIN"];
const STATUS_KEYS: Record<string, DictKey> = {
  pending: "status_pending",
  active: "status_active",
  rejected: "status_rejected",
  suspended: "status_suspended",
};
const STATUS_CLS: Record<string, string> = {
  active: "border-emerald-500 text-emerald-400",
  pending: "border-amber-500 text-amber-400",
  rejected: "border-destructive text-destructive",
  suspended: "border-orange-500 text-orange-400",
};

export default function AdminUsersPage() {
  const { t, lang } = useI18n();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  const [issuedToken, setIssuedToken] = useState<{ user: string; token: string } | null>(null);
  const [copied, setCopied] = useState(false);

  const me = useQuery({ queryKey: ["me"], queryFn: api.me });
  const isAdmin = (me.data?.roles ?? []).includes("ADMIN") || me.data?.is_superuser === true;

  const users = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["admin-users", { q, status }],
    queryFn: ({ pageParam = 1 }) => api.listUsers({ q: q.trim() || undefined, account_status: status || undefined, page: pageParam, size: PAGE_SIZE }),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    enabled: isAdmin,
  });
  const userItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<number, NonNullable<typeof users.data>["pages"][number]["items"][number]>();
    for (const p of users.data?.pages ?? []) for (const it of p.items) if (!seen.has(it.id)) seen.set(it.id, it);
    return [...seen.values()];
  }, [users.data]);

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["admin-users"] });
  const onErr = (e: unknown) => setError(e instanceof ApiError ? e.message : String(e));

  const updateMut = useMutation({
    mutationFn: ({ id, input }: { id: number; input: { account_status?: string; roles?: string[] } }) =>
      api.updateUser(id, input),
    onSuccess: () => { setError(""); invalidate(); },
    onError: onErr,
  });
  const deleteMut = useMutation({
    mutationFn: (id: number) => api.deleteUser(id),
    onSuccess: () => { setError(""); invalidate(); },
    onError: onErr,
  });
  const tokenMut = useMutation({
    mutationFn: (u: AdminUserItem) => api.issueResetToken(u.id),
    onSuccess: (res, u) => {
      setError("");
      setIssuedToken({ user: u.username || u.email, token: res.token });
      setCopied(false);
    },
    onError: onErr,
  });

  const act = (u: AdminUserItem, account_status: string) =>
    updateMut.mutate({ id: u.id, input: { account_status } });

  if (me.isPending) return <LoadingState />;
  if (!isAdmin) {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold tracking-tight">{t("users_title")}</h1>
        <Card className="p-6 text-center text-muted-foreground">{t("users_adminOnly")}</Card>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
        <Users className="h-6 w-6 text-primary" />
        {t("users_title")}
      </h1>

      {error && <p className="text-sm text-destructive">{error}</p>}

      {issuedToken && (
        <Card className="p-4 space-y-2 border-amber-500/50">
          <p className="text-sm font-medium">{t("users_tokenIssued")} <span dir="ltr">{issuedToken.user}</span></p>
          <div className="flex items-center gap-2">
            <code className="flex-1 break-all rounded bg-muted px-2 py-1 text-xs" dir="ltr">{issuedToken.token}</code>
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(issuedToken.token);
                  setCopied(true);
                } catch { /* clipboard unavailable */ }
              }}
            >
              {copied ? <Check className="h-4 w-4 text-emerald-400" /> : <Copy className="h-4 w-4" />}
            </Button>
          </div>
          <Button size="sm" variant="ghost" onClick={() => setIssuedToken(null)}>{t("src_cancel")}</Button>
        </Card>
      )}

      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-[2fr_1fr_auto] items-end">
          <input
            className={cn(inputCls, "w-full")}
            value={q}
            onChange={(e) => { setQ(e.target.value); }}
            placeholder={t("users_search")}
            aria-label={t("users_search")}
          />
          <select className={inputCls} value={status} onChange={(e) => { setStatus(e.target.value); }} aria-label={t("users_status")}>
            <option value="">{t("users_status")}: {t("all")}</option>
            {Object.entries(STATUS_KEYS).map(([v, k]) => (
              <option key={v} value={v}>{t(k)}</option>
            ))}
          </select>
          <Button variant="outline" onClick={() => { setQ(""); setStatus(""); }}>{t("clearAll")}</Button>
        </div>
      </Card>

      {users.isPending ? (
        <LoadingState />
      ) : users.isError ? (
        <ErrorState onRetry={() => void users.refetch()} />
      ) : userItems.length === 0 ? (
        <EmptyState message={t("noResults")} />
      ) : (
        <>
          <div className="space-y-3">
            {userItems.map((u) => {
              const primaryRole = u.roles[0] || "VIEWER";
              const busy = updateMut.isPending || deleteMut.isPending || tokenMut.isPending;
              return (
                <Card key={u.id} className="p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="min-w-0 space-y-1">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-semibold" dir="ltr">{u.username || u.email}</span>
                        {u.full_name && <span className="text-sm text-muted-foreground" dir="auto">{u.full_name}</span>}
                        {STATUS_KEYS[u.account_status] && (
                          <Badge variant="outline" className={STATUS_CLS[u.account_status]}>{t(STATUS_KEYS[u.account_status])}</Badge>
                        )}
                        {u.must_change_password && <Badge variant="outline" className="border-amber-500 text-amber-400">{t("auth_changeTitle")}</Badge>}
                        {u.is_superuser && <Badge variant="secondary">SUPERUSER</Badge>}
                      </div>
                      <p className="text-xs text-muted-foreground" dir="ltr">{u.email}</p>
                      <p className="text-xs text-muted-foreground">
                        {t("users_roles")}: {u.roles.join(", ") || "—"} · {formatDate(u.created_at, lang)}
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {u.account_status === "pending" && (
                        <>
                          <Button size="sm" disabled={busy} onClick={() => act(u, "active")}>{t("users_approve")}</Button>
                          <Button size="sm" variant="outline" disabled={busy} onClick={() => act(u, "rejected")}>{t("users_reject")}</Button>
                        </>
                      )}
                      {u.account_status === "active" && (
                        <Button size="sm" variant="outline" disabled={busy} onClick={() => act(u, "suspended")}>{t("users_suspend")}</Button>
                      )}
                      {(u.account_status === "suspended" || u.account_status === "rejected") && (
                        <Button size="sm" disabled={busy} onClick={() => act(u, "active")}>{t("users_reactivate")}</Button>
                      )}
                      <select
                        className={cn(inputCls, "h-8 w-auto")}
                        value={primaryRole}
                        disabled={busy}
                        aria-label={t("users_roles")}
                        onChange={(e) => updateMut.mutate({ id: u.id, input: { roles: [e.target.value] } })}
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>{r}</option>
                        ))}
                      </select>
                      <Button size="sm" variant="outline" disabled={busy} onClick={() => tokenMut.mutate(u)} title={t("users_resetToken")}>
                        <KeyRound className="h-4 w-4" />
                      </Button>
                      <Button
                        size="sm"
                        variant="destructive"
                        disabled={busy}
                        onClick={() => {
                          if (window.confirm(`${t("users_delete")}: ${u.username || u.email}?`)) deleteMut.mutate(u.id);
                        }}
                        title={t("users_delete")}
                      >
                        <Trash2 className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                </Card>
              );
            })}
          </div>
          <InfiniteSentinel hasNext={!!users.hasNextPage} loading={users.isFetchingNextPage} shown={userItems.length} total={users.data?.pages[0]?.total ?? 0} onLoadMore={() => void users.fetchNextPage()} />
        </>
      )}
    </div>
  );
}
