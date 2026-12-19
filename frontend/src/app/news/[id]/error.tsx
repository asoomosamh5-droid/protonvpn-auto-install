"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

export default function ErrorBoundary({
  error,
  reset,
}: {
  error: Error;
  reset: () => void;
}) {
  const [msg, setMsg] = useState("");
  const router = useRouter();

  useEffect(() => {
    setMsg(error?.message ?? "حدث خطأ أثناء تحميل تفاصيل الخبر.");
  }, [error]);

  return (
    <div className="flex min-h-screen items-center justify-center bg-background text-foreground">
      <div className="text-center space-y-4 p-6 rounded-lg border border-destructive/20 bg-destructive/5">
        <h2 className="text-xl font-bold text-destructive">حدث خطأ في صفحة الخبر</h2>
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
          <Link
            href="/news"
            className="px-4 py-2 rounded border text-sm hover:bg-accent"
          >
            العودة إلى الأخبار
          </Link>
        </div>
      </div>
    </div>
  );
}
