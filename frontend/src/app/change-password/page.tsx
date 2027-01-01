"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { KeyRound } from "lucide-react";  // Batch 77

import { PasswordField } from "@/components/feed/password-input";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ApiError, api, getToken } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function ChangePasswordPage() {
  const { t } = useI18n();
  const router = useRouter();
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!getToken()) router.replace("/login?next=%2Fchange-password");
  }, [router]);

  const mut = useMutation({
    mutationFn: () => api.changePassword(current, next),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["me"] });
      router.replace("/dashboard");
    },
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
          <p className="text-sm text-muted-foreground">{t("auth_changeTitle")}</p>
        </div>
        <form
          className="space-y-3"
          onSubmit={(e) => {
            e.preventDefault();
            setError("");
            if (next !== confirm) {
              setError(t("auth_mismatch"));
              return;
            }
            mut.mutate();
          }}
        >
          <PasswordField label={t("auth_currentPw")} value={current} onChange={setCurrent} autoComplete="current-password" />
          <PasswordField label={t("auth_newPw")} value={next} onChange={setNext} autoComplete="new-password" />
          <PasswordField label={t("auth_confirmPw")} value={confirm} onChange={setConfirm} autoComplete="new-password" />
          <p className="text-xs text-muted-foreground">{t("auth_pwPolicy")}</p>
          {error && <p className="text-sm text-destructive">{error}</p>}
          <Button type="submit" className="w-full" disabled={mut.isPending}>
            <KeyRound className="me-1 h-4 w-4" />
            {t("auth_changePw")}
          </Button>
        </form>
      </Card>
    </div>
  );
}
