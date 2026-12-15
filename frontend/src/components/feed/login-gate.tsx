"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LogIn } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";

export function LoginGate({ onAuthed }: { onAuthed: () => void }) {
  const { t } = useI18n();
  const queryClient = useQueryClient();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const loginMut = useMutation({
    mutationFn: () => api.login(email, password),
    onSuccess: () => { queryClient.invalidateQueries(); onAuthed(); },
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });
  return (
    <Card className="p-5 space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Badge variant="outline">{t("src_loginTitle")}</Badge>
        <p className="text-sm text-muted-foreground">{t("src_loginHint")}</p>
      </div>
      <form className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] items-end" onSubmit={(e) => { e.preventDefault(); loginMut.mutate(); }}>
        <label className="space-y-1"><span className={labelCls}>{t("src_email")}</span>
          <input className={inputCls} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required dir="ltr" /></label>
        <label className="space-y-1"><span className={labelCls}>{t("src_password")}</span>
          <input className={inputCls} type="password" value={password} onChange={(e) => setPassword(e.target.value)} required dir="ltr" /></label>
        <Button type="submit" disabled={loginMut.isPending}><LogIn className="me-1 h-4 w-4" />{t("src_login")}</Button>
      </form>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </Card>
  );
}
