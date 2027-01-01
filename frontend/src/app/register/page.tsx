"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation } from "@tanstack/react-query";
import { CheckCircle2, UserPlus } from "lucide-react";  // Batch 77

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
  const [error, setError] = useState("");
  const [done, setDone] = useState(false);

  const mut = useMutation({
    mutationFn: () =>
      api.register({
        email: email.trim(),
        username: username.trim() || null,
        full_name: fullName.trim() || null,
        password,
      }),
    onSuccess: () => setDone(true),
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });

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
            <CheckCircle2 className="mx-auto h-10 w-10 text-emerald-500" />
            <p className="text-sm">{t("auth_registeredPending")}</p>
            <Link href="/login" className="block">
              <Button variant="outline" className="w-full">{t("auth_backLogin")}</Button>
            </Link>
          </div>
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
              mut.mutate();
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
            <Button type="submit" className="w-full" disabled={mut.isPending}>
              <UserPlus className="me-1 h-4 w-4" />
              {t("auth_register")}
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
