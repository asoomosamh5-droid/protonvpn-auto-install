"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { LogIn } from "lucide-react";  // Batch 77: emblem replaces Radio icon

import { PasswordField, authInputCls, authLabelCls } from "@/components/feed/password-input";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ApiError, api, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

function safeNext(raw: string | null): string {
  if (raw && raw.startsWith("/") && !raw.startsWith("//") && raw !== "/login") return raw;
  return "/dashboard";
}

function LoginForm() {
  const { t } = useI18n();
  const router = useRouter();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    // Already-authenticated visitors (e.g. bounced back here by the shell
    // guard right after login) must still honor ?next= instead of being
    // forced to /dashboard.
    if (getToken()) router.replace(safeNext(searchParams.get("next")));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router]);

  const loginMut = useMutation({
    mutationFn: () => api.login(loginId.trim(), password, remember),
    onSuccess: (tokens) => {
      queryClient.invalidateQueries();
      if (tokens.must_change_password) router.replace("/change-password");
      else router.replace(safeNext(searchParams.get("next")));
    },
    onError: (e) => setError(e instanceof ApiError ? e.message : String(e)),
  });

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-md border-primary/25 p-6 space-y-4 shadow-2xl shadow-black/50">
        <div className="text-center space-y-2">
          <div className="flex justify-center">
            <img src="/logo.png" alt="عبّاد إنتل — ABBAD INTEL" className="h-24 w-24 object-contain drop-shadow-[0_0_18px_rgba(45,212,191,0.35)]" />  {/* Batch 77: platform emblem */}
          </div>
          <h1 className="text-2xl font-black tracking-tight" dir="rtl">عبّاد إنتل</h1>
          <p className="font-mono text-[11px] font-bold tracking-[0.35em] text-teal-300/90" dir="ltr">ABBAD INTEL</p>
          <p className="text-sm text-muted-foreground">{t("tagline")}</p>
          <p className="text-sm font-medium text-primary">{t("auth_loginTitle")}</p>
        </div>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            setError("");
            loginMut.mutate();
          }}
        >
          <div className="space-y-1">
            <label className={authLabelCls} htmlFor="login-id">{t("auth_loginId")}</label>
            <input
              id="login-id"
              className={authInputCls}
              value={loginId}
              onChange={(e) => setLoginId(e.target.value)}
              required
              autoComplete="username"
              dir="ltr"
            />
          </div>
          <PasswordField
            label={t("auth_password")}
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
          />
          <div className="flex items-center justify-between">
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={remember}
                onChange={(e) => setRemember(e.target.checked)}
                className="h-4 w-4 accent-primary"
              />
              {t("auth_remember")}
            </label>
            <Link href="/forgot" className="text-sm text-primary hover:underline">
              {t("auth_forgotPw")}
            </Link>
          </div>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <Button type="submit" className="w-full" disabled={loginMut.isPending}>
            <LogIn className="me-1 h-4 w-4" />
            {t("auth_loginTitle")}
          </Button>
        </form>
        <p className="text-center text-sm text-muted-foreground">
          {t("auth_noAccount")}{" "}
          <Link href="/register" className="text-primary hover:underline">
            {t("auth_createAccount")}
          </Link>
        </p>
        <p className="text-center text-xs text-muted-foreground">{t("auth_pendingHint")}</p>
      </Card>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={null}>
      <LoginForm />
    </Suspense>
  );
}
