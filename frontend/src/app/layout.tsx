"use client";

/* Frontend - NEWSINTEL PRO with military-tactical theme */
import "../theme/tactical.css";
import { useState } from "react";

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  // تعريف الروابط هنا لتجنب خطأ التعريف
  const navLinks = ["لوحة التحكم", "الأخبار"];

  return (
    <html lang="ar" dir="rtl">
      <body className="tactical-layout">
        <nav className="tactical-nav">
          <ul>
            <li>
              <a href="/dashboard" className="nav-link">
                {navLinks[0]}
              </a>
            </li>
            <li>
              <a href="/news" className="nav-link">
                {navLinks[1]}
              </a>
            </li>
          </ul>
        </nav>
        <main>{children}</main>
      </body>
    </html>
  );
}