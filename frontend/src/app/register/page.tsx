"use client";

// Batch 85: two-step registration when SMTP verification is enabled —
// real email → 6-digit emailed code → account created PENDING admin
// approval. When mail is not configured, the legacy single-step flow
// (admin approval only) is used unchanged.

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQuery } from "@tanstack/react-query";
import { KeyRound, UserPlus } from "lucide-react";  // Batch 77 + 85

import { PasswordField, authInputCls, authLabelCls } from "@/components/feed/password-input";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ApiError, api } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function RegisterPage() {
  const { t } = useI18n();
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [code, setCode] = useState("");
  const [stage, setStage] = useState<"form" | "code">("form");
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const policyQ = useQuery({
    queryKey: ["auth-policy"],
    queryFn: api.authPolicy,
    retry: false,
    staleTime: 60_000,
  });
  const verificationRequired = policyQ.data?.verification_required === true;

  const showErr = (e: unknown) => setError(e instanceof ApiError ? e.message : String(e));

  const mut = useMutation({
    mutationFn: () =>
      api.register({
        email: email.trim(),
        username: username.trim() || null,
        full_name: fullName.trim() || null,
        password,
      }),
    onSuccess: () => setDone(true),
    onError: showErr,
  });

  const codeMut = useMutation({
    mutationFn: () => api.requestRegisterCode(email.trim()),
    onSuccess: () => {
      setError("");
      setStage("code");
    },
    onError: showErr,
  });

  const verifyMut = useMutation({
    mutationFn: () =>
      api.registerVerify({
        email: email.trim(),
        code: code.trim(),
        username: username.trim() || null,
        full_name: fullName.trim() || null,
        password,
      }),
    onSuccess: () => setDone(true),
    onError: showErr,
  });

  const busy = mut.isPending || codeMut.isPending || verifyMut.isPending;

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-md p-6 space-y-4">
        <div className="text-center space-y-1">
          <div className="flex flex-col items-center justify-center gap-1.5">
            <img src="/logo.png" alt="عبّاد إنتل — ABBAD INTEL" className="h-16 w-16 object-contain drop-shadow-[0_0_14px_rgba(45,212,191,0.35)]" />
            <h1 className="text-xl font-black tracking-tight" dir="rtl">عبّاد إنتل</h1>
            <p className="font-mono text-[9px] font-bold tracking-[0.35em] text-teal-300/90" dir="ltr">ABBAD INTEL</p>
          </div>
          <p className="text-sm text-muted-foreground">{t("auth_registerTitle")}</p>
        </div>

        {done ? (
          <div className="space-y-3 text-center">
            <KeyRound className="mx-auto h-10 w-10 text-emerald-500" />
            <p className="text-sm">{t("auth_registeredPending")}</p>
            <Link href="/login" className="block">
              <Button variant="outline" className="w-full">{t("auth_backLogin")}</Button>
            </Link>
          </div>
        ) : stage === "code" ? (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              setError("");
              verifyMut.mutate();
            }}
          >
            <p className="text-sm text-muted-foreground">{t("auth_codeHint")}</p>
            <p className="text-sm font-semibold" dir="ltr">{email.trim()}</p>
            <div className="space-y-1">
              <label className={authLabelCls} htmlFor="reg-code">{t("auth_codeLabel")}</label>
              <input
                id="reg-code"
                className={`${authInputCls} text-center text-lg font-mono tracking-[0.4em]`}
                value={code}
                onChange={(e) => setCode(e.target.value.replace(/[^\d]/g, "").slice(0, 6))}
                required
                inputMode="numeric"
                autoComplete="one-time-code"
                dir="ltr"
              />
            </div>
            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy || code.length < 4}>
              <KeyRound className="me-1 h-4 w-4" />
              {t("auth_codeVerify")}
            </Button>
            <div className="flex items-center justify-between text-sm">
              <button
                type="button"
                className="text-primary hover:underline disabled:opacity-50"
                disabled={codeMut.isPending}
                onClick={() => { setError(""); codeMut.mutate(); }}
              >
                {t("auth_codeResend")}
              </button>
              <button
                type="button"
                className="text-muted-foreground hover:underline"
                onClick={() => { setStage("form"); setError(""); }}
              >
                {t("auth_backToForm")}
              </button>
            </div>
          </form>
        ) : (
          <form
            className="space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              setError("");
              if (password !== confirm) {
                setError(t("auth_mismatch"));
                return;
              }
              if (verificationRequired) codeMut.mutate();
              else mut.mutate();
            }}
          >
            <div className="space-y-1">
              <label className={authLabelCls} htmlFor="reg-email">{t("src_email")}</label>
              <input id="reg-email" type="email" className={authInputCls} value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" dir="ltr" />
            </div>
            <div className="space-y-1">
              <label className={authLabelCls} htmlFor="reg-username">{t("auth_usernameOpt")}</label>
              <input id="reg-username" className={authInputCls} value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" dir="ltr" />
            </div>
            <div className="space-y-1">
              <label className={authLabelCls} htmlFor="reg-name">{t("auth_fullName")}</label>
              <input id="reg-name" className={authInputCls} value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="name" dir="auto" />
            </div>
            <PasswordField label={t("auth_password")} value={password} onChange={setPassword} autoComplete="new-password" />
            <PasswordField label={t("auth_confirmPw")} value={confirm} onChange={setConfirm} autoComplete="new-password" />
            <p className="text-xs text-muted-foreground">{t("auth_pwPolicy")}</p>
            {error && <p className="text-sm text-destructive">{error}</p>}
            <Button type="submit" className="w-full" disabled={busy || policyQ.isPending}>
              <UserPlus className="me-1 h-4 w-4" />
              {verificationRequired ? t("auth_codeTitle") : t("auth_register")}
            </Button>
          </form>
        )}

        <p className="text-center text-sm text-muted-foreground">
          {t("auth_haveAccount")}{" "}
          <Link href="/login" className="text-primary hover:underline">{t("auth_loginTitle")}</Link>
        </p>
      </Card>
    </div>
  );
}
