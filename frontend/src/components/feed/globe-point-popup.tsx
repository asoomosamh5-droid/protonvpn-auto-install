"use client";

import { useEffect } from "react";
import {
  Activity, Anchor, CloudSun, ExternalLink, Leaf, MapPin, MessageSquare,
  Navigation, Newspaper, Plane, Satellite, Sparkles, SunMoon, Video,
  Waves, X, Zap,
} from "lucide-react";

import type { CameraItem, MapPoint } from "@/lib/api";

/* Batch 56: click-any-point inspector for the globe. Camera picks
 * are routed by the dashboard straight into the live CameraViewer;
 * every other kind renders here as a compact OSINT card anchored
 * above the ticker (OSIRIS-style detail window). */

type IconType = typeof Video;

const KIND_META: Record<string, { label: string; icon: IconType; tint: string }> = {
  camera: { label: "كاميرا مباشرة", icon: Video, tint: "text-emerald-300" },
  news: { label: "خبر", icon: Newspaper, tint: "text-sky-300" },
  event: { label: "حدث", icon: Zap, tint: "text-amber-300" },
  social_post: { label: "منشور اجتماعي", icon: MessageSquare, tint: "text-violet-300" },
  earthquake: { label: "زلزال", icon: Activity, tint: "text-orange-300" },
  flight: { label: "طيران مباشر", icon: Plane, tint: "text-yellow-200" },
  satellite: { label: "قمر صناعي", icon: Satellite, tint: "text-slate-200" },
  weather: { label: "طقس المدينة", icon: CloudSun, tint: "text-cyan-200" },
  port: { label: "ميناء", icon: Anchor, tint: "text-cyan-300" },
  chokepoint: { label: "ممر استراتيجي", icon: Navigation, tint: "text-rose-300" },
  wave: { label: "حالة البحر", icon: Waves, tint: "text-indigo-300" },
  aurora: { label: "شفق قطبي", icon: Sparkles, tint: "text-lime-300" },
  terminator: { label: "نهار / ليل", icon: SunMoon, tint: "text-slate-300" },
  aqi: { label: "جودة الهواء", icon: Leaf, tint: "text-green-300" },
};

function num(p: MapPoint, key: string): number | undefined {
  const v = (p as unknown as Record<string, unknown>)[key];
  return typeof v === "number" && Number.isFinite(v) ? v : undefined;
}

function infoRows(p: MapPoint): [string, string][] {
  const rows: [string, string][] = [];
  const mag = num(p, "_mag");
  if (mag != null) rows.push(["القدر", `M ${mag.toFixed(1)}`]);
  if (p.kind === "flight") {
    const alt = num(p, "_alt");
    if (alt != null) rows.push(["الارتفاع", `${Math.round(alt).toLocaleString()} قدم`]);
    if ((p as { _mil?: unknown })._mil === true) rows.push(["التصنيف", "طائرة عسكرية"]);
  }
  if (p.kind === "weather") {
    const t = num(p, "_temp");
    if (t != null) rows.push(["الحرارة", `${t.toFixed(1)}°C`]);
    const pr = num(p, "_precip");
    rows.push(["الأمطار", pr != null && pr > 0 ? `${pr.toFixed(1)} مم` : "لا أمطار"]);
    const w = num(p, "_wind");
    if (w != null) rows.push(["الرياح", `${Math.round(w)} كم/س`]);
  }
  if (p.kind === "aqi") {
    const a = num(p, "_aqi");
    if (a != null) {
      const cat =
        a <= 50 ? "جيد" : a <= 100 ? "معتدل" : a <= 150 ? "غير صحي للفئات الحساسة"
        : a <= 200 ? "غير صحي" : a <= 300 ? "غير صحي جدًا" : "خطر";
      rows.push(["مؤشر AQI", `${Math.round(a)} — ${cat}`]);
    }
  }
  if (p.kind === "wave") {
    const h = num(p, "_h");
    if (h != null) rows.push(["ارتفاع الأمواج", `${h.toFixed(1)} م`]);
  }
  if (p.kind === "aurora") {
    const k = num(p, "_kp");
    if (k != null) rows.push(["النشاط المغناطيسي Kp", k.toFixed(1)]);
  }
  if (p.kind === "terminator") rows.push(["الحد الفاصل", "بين النهار والليل الآن"]);
  const place = p.place_name || p.city;
  if (place && place !== p.title) rows.push(["المكان", String(place)]);
  rows.push(["الإحداثيات", `${p.latitude.toFixed(2)}°, ${p.longitude.toFixed(2)}°`]);
  if (p.time) {
    const d = new Date(p.time);
    if (Number.isFinite(d.getTime())) rows.push(["الوقت", d.toLocaleString("ar")]);
  }
  const src = p.source_name || p.coordinate_source;
  if (src) rows.push(["المصدر", String(src)]);
  return rows;
}

export function GlobePointPopup({
  point,
  onClose,
  onWatchCamera,
}: {
  point: MapPoint | null;
  onClose: () => void;
  onWatchCamera?: (camera: CameraItem) => void;
}) {
  useEffect(() => {
    if (!point) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [point, onClose]);

  if (!point) return null;
  const meta = KIND_META[point.kind] ?? { label: "نقطة", icon: MapPin, tint: "text-slate-200" };
  const Icon = meta.icon;
  const threat = String((point as { threat_level?: unknown }).threat_level ?? "").toUpperCase();
  const threatCls =
    threat === "CRITICAL" ? "bg-red-500/20 text-red-300"
    : threat === "HIGH" ? "bg-orange-500/20 text-orange-300"
    : threat === "MEDIUM" ? "bg-yellow-500/20 text-yellow-300"
    : threat === "LOW" ? "bg-lime-500/20 text-lime-300" : "";
  const summary = point.ai_summary || point.description || null;
  const cam = (point as { _camera?: CameraItem })._camera;
  const rows = infoRows(point);

  return (
    <div className="pointer-events-none fixed inset-x-0 bottom-14 z-50 flex justify-center px-3">
      <div className="pointer-events-auto w-full max-w-md rounded-xl border border-white/15 bg-black/85 p-4 text-white shadow-2xl backdrop-blur">
        <div className="flex items-center gap-2">
          <span className={`inline-flex items-center gap-1.5 text-xs font-bold ${meta.tint}`}>
            <Icon className="h-4 w-4" />
            {meta.label}
          </span>
          {threatCls && (
            <span className={`rounded px-1.5 py-0.5 text-[10px] font-bold ${threatCls}`}>{threat}</span>
          )}
          {Boolean(point.is_breaking) && (
            <span className="rounded bg-red-500/25 px-1.5 py-0.5 text-[10px] font-bold text-red-200">عاجل</span>
          )}
          <button
            type="button"
            onClick={onClose}
            className="ms-auto rounded p-1 text-white/60 hover:bg-white/10 hover:text-white"
            aria-label="إغلاق"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <h3 className="mt-2 text-base font-bold leading-snug">{point.title || meta.label}</h3>

        {summary && (
          <p className="mt-2 line-clamp-4 text-sm leading-relaxed text-white/80">{summary}</p>
        )}

        <div className="mt-3">
          {rows.map(([label, value]) => (
            <div key={label} className="flex items-center justify-between border-t border-white/10 py-1 text-xs">
              <span className="text-white/55">{label}</span>
              <span className="font-semibold text-white/90">{value}</span>
            </div>
          ))}
        </div>

        {(cam || point.url) && (
          <div className="mt-3 flex gap-2">
            {cam && onWatchCamera && (
              <button
                type="button"
                onClick={() => onWatchCamera(cam)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/90 px-3 py-1.5 text-xs font-bold text-black hover:bg-emerald-400"
              >
                <Video className="h-3.5 w-3.5" />
                مشاهدة البث المباشر
              </button>
            )}
            {point.url && (
              <a
                href={point.url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500/90 px-3 py-1.5 text-xs font-bold text-black hover:bg-sky-400"
              >
                <ExternalLink className="h-3.5 w-3.5" />
                فتح المصدر
              </a>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
