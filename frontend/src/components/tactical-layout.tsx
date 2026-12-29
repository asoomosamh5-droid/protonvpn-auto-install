"use client";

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
        <span className="hud-brand-sub">الخريطة الحية في مركز العمليات</span>
      </header>
      <main className="tactical-main">{children}</main>
      <footer className="tactical-footer">ABBAD INTEL — منصة الرصد الاستخباراتي</footer>
    </div>
  );
}

export { TacticalLayout }; // Batch 57: named export for pages
