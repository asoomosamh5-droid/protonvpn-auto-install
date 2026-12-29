"use client";

import React from "react";
import "./tactical.css"; // Import the CSS file for styling

// Pure tactical layout component - no inline CSS
export default function TacticalLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <div className="tactical-layout">
      {/* Layout structure with CSS classes from tactical.css */}
      <header className="tactical-header">
        <div className="tactical-logo">NEWSINTEL</div>
      </header>
      <main className="tactical-main">{children}</main>
      <footer className="tactical-footer">
        <div className="tactical-version">v1.0.0</div>
      </footer>
    </div>
  );
}