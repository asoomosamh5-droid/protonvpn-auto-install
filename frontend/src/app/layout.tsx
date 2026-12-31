import "./globals.css";
import "../theme/tactical.css";  // Batch 58: unified tactical HUD theme
import type { ReactNode } from "react";
import localFont from "next/font/local";

import { AppShell } from "@/components/layout/app-shell";
import { Providers } from "@/components/providers";

/* Self-hosted fonts (Part 29): Docker build hosts cannot reach Google
   Fonts (ETIMEDOUT), so Cairo/Inter woff2 files are vendored under
   src/fonts. Same CSS variables as the previous next/font/google setup. */
const cairo = localFont({
  src: [
    { path: "../fonts/cairo-400-arabic.woff2", weight: "400", style: "normal" },
    { path: "../fonts/cairo-400-latin.woff2", weight: "400", style: "normal" },
    { path: "../fonts/cairo-500-arabic.woff2", weight: "500", style: "normal" },
    { path: "../fonts/cairo-500-latin.woff2", weight: "500", style: "normal" },
    { path: "../fonts/cairo-600-arabic.woff2", weight: "600", style: "normal" },
    { path: "../fonts/cairo-600-latin.woff2", weight: "600", style: "normal" },
    { path: "../fonts/cairo-700-arabic.woff2", weight: "700", style: "normal" },
    { path: "../fonts/cairo-700-latin.woff2", weight: "700", style: "normal" },
    { path: "../fonts/cairo-800-arabic.woff2", weight: "800", style: "normal" },
    { path: "../fonts/cairo-800-latin.woff2", weight: "800", style: "normal" },
  ],
  variable: "--font-cairo",
  display: "swap",
  fallback: ["Segoe UI", "Tahoma", "system-ui", "sans-serif"],
});

const inter = localFont({
  src: [
    { path: "../fonts/inter-400-latin.woff2", weight: "400", style: "normal" },
    { path: "../fonts/inter-500-latin.woff2", weight: "500", style: "normal" },
    { path: "../fonts/inter-600-latin.woff2", weight: "600", style: "normal" },
    { path: "../fonts/inter-700-latin.woff2", weight: "700", style: "normal" },
  ],
  variable: "--font-inter",
  display: "swap",
  fallback: ["system-ui", "sans-serif"],
});

export const metadata = {
  title: "عبّاد إنتل | ABBAD Intel",
  description: "منصة الرصد الاستخباراتي — ABBAD Intel",
  icons: {
    icon: [{ url: "/logo.png", type: "image/png", sizes: "512x512" }, { url: "/favicon.ico", sizes: "any" }],  // Batch 75: user-selected emblem
    apple: "/logo-180.png",
  },  // Batch 74: platform emblem
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="ar" dir="rtl" suppressHydrationWarning className={`h-full ${cairo.variable} ${inter.variable}`}>
      <body className="tactical-layout h-full bg-background text-foreground antialiased font-sans">
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
