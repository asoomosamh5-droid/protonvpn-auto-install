"use client";
import "../theme/tactical.css";
import React, { useState } from "react";

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ar" dir="rtl">
      <body className="tactical-layout">
        <main>{children}</main>
      </body>
    </html>
  );
}
