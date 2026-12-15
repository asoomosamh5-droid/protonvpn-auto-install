"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { KeyRound, Radio } from "lucide-react";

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
          <div className="flex items-center justify-center gap-2">
            <Radio className="h-6 w-6 text-primary" />
            <h1 className="text-xl font-bold">{t("appName")}</h1>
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
