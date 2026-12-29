"use client";

import Link from "next/link";
import React from "react";

import "../theme/tactical.css"; // Batch 58: unified HUD theme (src/theme)

// Batch 58: HUD wrapper for the standalone pages (alerts/events/news/social).
// Slim command header + footer; page content keeps its own panels.
export default function TacticalLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="tactical-layout">
      <header className="tactical-header">
        <div className="tactical-logo">ABBAD INTEL</div>
        <nav className="tactical-nav" aria-label="التنقل الرئيسي">
          <Link href="/dashboard">مركز العمليات</Link>
          <Link href="/news">الموجز</Link>
          <Link href="/events">الأحداث</Link>
          <Link href="/cameras">الكاميرات</Link>
          <Link href="/yemen">اليمن</Link>
        </nav>
      </header>
      <main className="tactical-main">{children}</main>
      <footer className="tactical-footer">ABBAD INTEL — منصة الرصد الاستخباراتي</footer>
    </div>
  );
}

export { TacticalLayout }; // Batch 57: named export for pages
