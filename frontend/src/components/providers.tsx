"use client";

import { useEffect, useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ThemeProvider } from "next-themes";

import { LanguageProvider } from "@/lib/i18n";
import { ApiError, isTransientApiError } from "@/lib/api";  // Batch 78

export function Providers({ children }: { children: ReactNode }) {
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 30_000,
            refetchOnWindowFocus: false,
            refetchOnReconnect: true,
            // Batch 78: ride out free-tier cold starts/restarts with backoff
            // instead of dying after 1 retry; never retry hard 4xx.
            retry: (failureCount: number, error: unknown) => {
              if (error instanceof ApiError && error.status >= 400 && error.status < 500 && ![408, 425, 429].includes(error.status)) return false;
              if (isTransientApiError(error)) return failureCount < 3;
              return failureCount < 2;
            },
            retryDelay: (attemptIndex: number) => Math.min(2000 * 2 ** attemptIndex, 12000),
          },
        },
      }),
  );

  useEffect(() => {
    const onError = (event: ErrorEvent | string) => {
      const message = typeof event === "string" ? event : event?.message ?? "خطأ غير معروف";
      // eslint-disable-next-line no-console
      console.error("Uncaught error:", message);
    };
    const onUnhandledRejection = (event: PromiseRejectionEvent) => {
      // eslint-disable-next-line no-console
      console.error("Unhandled rejection:", event.reason);
    };
    window.addEventListener("error", onError as EventListener);
    window.addEventListener("unhandledrejection", onUnhandledRejection as EventListener);
    return () => {
      window.removeEventListener("error", onError as EventListener);
      window.removeEventListener("unhandledrejection", onUnhandledRejection as EventListener);
    };
  }, []);

  return (
    <QueryClientProvider client={queryClient}>
      <ThemeProvider attribute="class" defaultTheme="dark" enableSystem={false} storageKey="abbad-theme">
        <LanguageProvider>{children}</LanguageProvider>
      </ThemeProvider>
    </QueryClientProvider>
  );
}
