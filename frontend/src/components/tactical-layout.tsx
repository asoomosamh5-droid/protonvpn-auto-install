/* Military Tactical Layout - NEWSINTEL PRO
   Design: Single unified interface with integrated map and control panel
   Philosophy: All intelligence data within one interactive map interface
*/

"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";

// Dynamic imports for heavy components
const IntelMap = dynamic(
  () => import("@/components/feed/intel-map").then((m) => m.IntelMap),
  { ssr: false, loading: () => <div className="h-[80vh] flex items-center justify-center p-8">LOADING MAP...</div> }
);

const { useTheme } = window.theme || {};

export function TacticalControlPanel() {
  const { resolvedTheme } = useTheme();
  const [view, setView] = useState<"map" | "list">("map");
  const [basemap, setBasemapState] = useState<"dark" | "light">("dark");
  const [selected, setSelected] = useState<MapMarker | null>(null);
  const [points, setPoints] = useState<MapPoint[]>([]);

  // Sample military tactical data points
  const militaryData: MapPoint[] = [
    {
      id: 1,
      kind: "news",
      title: "CRITICAL: Border Security Incident",
      time: new Date(),
      latitude: 31.1466,
      longitude: 30.0431,
      precision: "CITY",
      threat_level: "CRITICAL",
      threat_score: 9.5,
      is_breaking: true,
      source_name: "Al Jazeera",
      verification_status: "verified",
      approx: false,
    },
    {
      id: 2,
      kind: "event",
      title: "MILITARY EXERCISE: Joint Drill",
      time: new Date(Date.now() - 2 * 60 * 60 * 1000),
      latitude: 33.6844,
      longitude: 35.5233,
      precision: "REGION",
      threat_level: "HIGH",
      threat_score: 7.2,
      verification_status: "confirmed",
    },
    {
      id: 3,
      kind: "social_post",
      title: "#ImportantUpdate from sources",
      time: new Date(),
      latitude: 32.0853,
      longitude: 34.7818,
      precision: "APPROX",
      threat_level: "LOW",
      threat_score: 2.1,
      verification_status: "unverified",
    },
  ];

  // Merge with live data from useEffect
  useEffect(() => {
    setPoints(militaryData);
  }, []);

  // Build popup content
  const buildPopup = (point: MapPoint) => {
    const threatColors: Record<string, string> = {
      CRITICAL: "#ff6b6b",
      HIGH: "#ffa366",
      MEDIUM: "#ffd93d",
      LOW: "#6ecbaf",
    };

    const wrap = document.createElement("div");
    wrap.className = "tac-popup p-4 max-w-sm";
    wrap.innerHTML = `
      <div className="flex items-start gap-3">
        <span className="tac-status-dot tac-status-dot-${point.threat_level.toLowerCase()}" />
        <div className="flex-1">
          <h4 className="tac-heading-2 truncate" dir="auto">{point.title}</h4>
          <p className="tac-caption mt-1">
            {point.threat_level} · {point.threat_score?.toFixed(1)} · {point.source_name || "Unknown"}
          </p>
        </div>
      </div>
    `;
    return wrap;
  };

  return (
    <div className="tac-font tac-text tac-min-h-screen">
      {/* Toolbar */}
      <header className="tac-toolbar">
        <div className="tac-toolbar-left">
          <h1 className="tac-heading-2">NEWSINTEL PRO TACTICAL</h1>
          <p className="tac-caption">Military Intelligence Control Panel</p>
        </div>
        <div className="tac-toolbar-right">
          <button className="tac-btn tac-btn-primary">
            LIVE UPDATES
          </button>
          <button className="tac-btn tac-btn-action">FILTERS</button>
        </div>
      </header>

      {/* Main Map Container */}
      <main className="tac-map-container">
        {/* Map */}
        <IntelMap
          compact
          overlayClassName="tac-map-overlay"
          onPointClick={(point) => {
            setSelected(point);
            // Would open detailed view
          }}
        />

        {/* Control Panel Overlay */}
        <div className="tac-control-panel">
          <div className="tac-control-panel-inner">
            {/* Left Panel - News Feed */}
            <section className="tac-panel tac-panel-width-fixed flex-1">
              <div className="tac-panel-header">
                <h2 className="tac-panel-title"> LIVE NEWS </h2>
              </div>
              <div className="tac-panel-body">
                <div className="space-y-2 max-h-64 overflow-y-auto">
                  {points.map((point) => (
                    <div
                      key={point.id}
                      className="tac-panel tac-panel-hover cursor-pointer p-2 rounded border-t-2"
                      style={{
                        borderColor: point.threat_level === "CRITICAL" 
                          ? "#ff6b6b" 
                          : point.threat_level === "HIGH" 
                          ? "#ffa366" 
                          : "transparent",
                      }}
                      onClick={() => {
                        setSelected(point);
                        setView("list");
                      }}
                    >
                      <div className="flex items-center gap-2">
                        <span className={`tac-badge tac-badge-${point.threat_level.toLowerCase()}`}>
                          {point.threat_level}
                        </span>
                        <span className="truncate w-32 line-clamp-1" dir="auto">
                          {point.title}
                        </span>
                      </div>
                      <p className="tac-caption text-xs mt-1">
                        {point.source_name} · {point.time ? point.time.toLocaleTimeString() : "Just now"}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Right Panel - System Status */}
            <section className="tac-panel tac-panel-width-fixed flex-1">
              <div className="tac-panel-header">
                <h2 className="tac-panel-title"> STATUS </h2>
              </div>
              <div className="tac-panel-body">
                <div className="space-y-1 text-sm">
                  <div className="flex justify-between">
                    <span>Database</span>
                    <span className="tac-status-dot tac-status-dot-ok" />
                  </div>
                  <div className="flex justify-between">
                    <span>Redis</span>
                    <span className="tac-status-dot tac-status-dot-ok" /></div>
                  <div className="flex justify-between">
                    <span>WebSocket</span>
                    <span className="tac-status-dot tac-status-dot-ok" /></div>
                </div>
              </div>
            </section>
          </div>
        </div>
      </main>

      {/* Selected Point Details (Bottom) */}
      {selected && (
        <div className="tac-panel tac-panel-full-width tac-panel-bottom">
          <div className="tac-panel-header pb-2 border-b">
            <h2 className="tac-panel-title truncate" dir="auto">
              {selected.title}
            </h2>
          </div>
          <div className="tac-panel-body p-4">
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div>
                <p className="tac-caption">Threat Level</p>
                <p className="tac-heading-2" style={{ color: threatColors[selected.threat_level] || "#fff" }}>
                  {selected.threat_level}
                </p>
              </div>
              <div>
                <p className="tac-caption">Coordinates</p>
                <p className="font-mono break-all">{selected.latitude.toFixed(4)}, {selected.longitude.toFixed(4)}</p>
              </div>
            </div>
            <div className="mt-4 pt-4 border-t">
              <p className="tac-caption">Details</p>
              <p className="whitespace-pre-wrap">{selected.summary || "No summary available"}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

/* -- Map Popup Styling -- */
.tac-popup {
  background: var(--tac-card);
  border: 1px solid var(--tac-border);
  border-radius: 6px;
  padding: 1rem;
  backdrop-filter: blur(10px);
  min-width: 200px;
}

/* -- Responsive -- */
@media (max-width: 1024px) {
  .tac-control-panel {
    flex-direction: column;
  }
  
  .tac-panel-width-fixed {
    width: 100% !important;
  }
}

@media (max-width: 640px) {
  .tac-toolbar {
    padding: 0.5rem;
  }
  
  .tac-heading-2 {
    font-size: 1.1rem;
  }
  
  .tac-panel-body {
    padding: 0.5rem;
  }
}