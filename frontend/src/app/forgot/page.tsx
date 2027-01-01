"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { KeyRound, MailQuestion } from "lucide-react";  // Batch 77

import { PasswordField, authInputCls, authLabelCls } from "@/components/feed/password-input";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function ForgotPage() {
  const { t } = useI18n();
  const [loginId, setLoginId] = useState("");
  const [requested, setRequested] = useState(false);
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [error, setError] = useState("");
  const [resetDone, setResetDone] = useState(false);

  const requestMut = useMutation({
    mutationFn: () => api.requestPasswordReset(loginId.trim()),
    onSuccess: () => setRequested(true),
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });
  const confirmMut = useMutation({
    mutationFn: () => api.confirmPasswordReset(token.trim(), newPassword),
    onSuccess: () => setResetDone(true),
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <div className="w-full max-w-md space-y-4">
        <div className="text-center">
          <div className="flex flex-col items-center justify-center gap-1.5">
            <img src="/logo.png" alt="عبّاد إنتل — ABBAD INTEL" className="h-16 w-16 object-contain drop-shadow-[0_0_14px_rgba(45,212,191,0.35)]" />
            <h1 className="text-xl font-black tracking-tight" dir="rtl">عبّاد إنتل</h1>
            <p className="font-mono text-[9px] font-bold tracking-[0.35em] text-teal-300/90" dir="ltr">ABBAD INTEL</p>
          </div>
        </div>

        <Card className="p-6 space-y-4">
          <h2 className="font-semibold text-center">{t("auth_forgotTitle")}</h2>
          <p className="text-sm text-muted-foreground">{t("auth_forgotHint")}</p>
          {requested ? (
            <p className="text-sm text-emerald-500">{t("auth_resetSent")}</p>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(e) => { e.preventDefault(); setError(""); requestMut.mutate(); }}
            >
              <div className="space-y-1">
                <label className={authLabelCls} htmlFor="fp-login">{t("auth_loginId")}</label>
                <input id="fp-login" className={authInputCls} value={loginId} onChange={(e) => setLoginId(e.target.value)} required autoComplete="username" dir="ltr" />
              </div>
              <Button type="submit" className="w-full" disabled={requestMut.isPending}>
                <MailQuestion className="me-1 h-4 w-4" />
                {t("auth_requestReset")}
              </Button>
            </form>
          )}
        </Card>

        <Card className="p-6 space-y-4">
          <h2 className="font-semibold text-center">{t("auth_changeTitle")}</h2>
          {resetDone ? (
            <p className="text-sm text-emerald-500 text-center">{t("auth_pwChanged")}</p>
          ) : (
            <form
              className="space-y-3"
              onSubmit={(e) => { e.preventDefault(); setError(""); confirmMut.mutate(); }}
            >
              <div className="space-y-1">
                <label className={authLabelCls} htmlFor="fp-token">{t("users_resetToken")}</label>
                <input id="fp-token" className={authInputCls} value={token} onChange={(e) => setToken(e.target.value)} required dir="ltr" />
              </div>
              <PasswordField label={t("auth_newPw")} value={newPassword} onChange={setNewPassword} autoComplete="new-password" />
              <Button type="submit" variant="outline" className="w-full" disabled={confirmMut.isPending}>
                <KeyRound className="me-1 h-4 w-4" />
                {t("auth_changePw")}
              </Button>
            </form>
          )}
          {error && <p className="text-sm text-destructive">{error}</p>}
        </Card>

        <p className="text-center text-sm">
          <Link href="/login" className="text-primary hover:underline">{t("auth_backLogin")}</Link>
        </p>
      </div>
    </div>
  );
}
