"use client";

import { useEffect, useState } from "react";
import { usePathname, useRouter } from "next/navigation";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error;
  reset: () => void;
}) {
  const [msg, setMsg] = useState("");
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    setMsg(error?.message ?? "حدث خطأ غير متوقع في الواجهة.");
  }, [error]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background text-foreground">
      <div className="text-center space-y-4 p-6 rounded-lg border border-destructive/20 bg-destructive/5">
        <h2 className="text-xl font-bold text-destructive">حدث خطأ في الصفحة</h2>
        <p className="text-sm text-muted-foreground" dir="auto">{msg}</p>
        <div className="flex flex-col sm:flex-row gap-2 justify-center">
          <button
            onClick={() => {
              setMsg("");
              reset();
            }}
            className="px-4 py-2 rounded border bg-primary text-primary-foreground hover:bg-primary/90 text-sm"
          >
            إعادة المحاولة
          </button>
          <button
            onClick={() => router.push("/news")}
            className="px-4 py-2 rounded border text-sm hover:bg-accent"
          >
            العودة إلى الأخبار
          </button>
        </div>
      </div>
    </div>
  );
}
