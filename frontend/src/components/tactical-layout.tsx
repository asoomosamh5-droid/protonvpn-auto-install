"use client";

import { useEffect, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { Activity, MapPin, Newspaper, Tv, Video, Zap, ArrowLeft } from "lucide-react";

const IntelMap = dynamic(
  () => import("@/components/feed/intel-map").then((m) => m.IntelMap),
  { ssr: false, loading: () => <div className="h-[80vh] flex items-center justify-center p-8">جاري تحميل الخريطة...</div> }
);

interface MapPoint {
  id: number;
  kind: string;
  title: string;
  time?: Date;
  latitude: number;
  longitude: number;
  precision?: string;
  threat_level: string;
  threat_score?: number;
  is_breaking?: boolean;
  source_name?: string;
  verification_status?: string;
  approx?: boolean;
  summary?: string;
}

export function TacticalLayout({ children }: { children?: ReactNode }) {
  const [selected, setSelected] = useState<MapPoint | null>(null);
  const [points, setPoints] = useState<MapPoint[]>([]);

  const militaryData: MapPoint[] = [
    {
      id: 1,
      kind: "news",
      title: "تنبيه حرج: رصد تحركات على الحدود",
      time: new Date(),
      latitude: 15.3694,
      longitude: 44.1910,
      precision: "CITY",
      threat_level: "CRITICAL",
      threat_score: 9.5,
      is_breaking: true,
      source_name: "رصد عسكري",
      verification_status: "verified",
      approx: false,
    },
    {
      id: 2,
      kind: "event",
      title: "تمرين عسكري مشترك",
      time: new Date(Date.now() - 2 * 60 * 60 * 1000),
      latitude: 12.7972,
      longitude: 45.0315,
      precision: "REGION",
      threat_level: "HIGH",
      threat_score: 7.2,
      verification_status: "confirmed",
    },
  ];

  useEffect(() => {
    setPoints(militaryData);
  }, []);

  return (
    <div className="tac-container min-h-screen flex flex-col">
      {/* شريط الأدوات العسكري */}
      <header className="tac-toolbar">
        <div className="tac-toolbar-left flex items-center gap-3">
          <span className="h-3 w-3 animate-ping rounded-full bg-red-500" />
          <h1 className="tac-heading-2 text-lg font-black tracking-wider">عبّاد إنتل — TACTICAL OPS</h1>
          <span className="tac-badge tac-badge-critical">حالة تأهب</span>
        </div>
        <div className="tac-toolbar-right flex items-center gap-2">
          <Link href="/dashboard" className="tac-btn tac-btn-action">لوحة التحكم</Link>
          <Link href="/map" className="tac-btn tac-btn-primary">الخريطة الحية</Link>
          <Link href="/news" className="tac-btn tac-btn-action">الأخبار</Link>
          <Link href="/events" className="tac-btn tac-btn-action">الأحداث</Link>
          <Link href="/social" className="tac-btn tac-btn-action">التواصل</Link>
          <Link href="/alerts" className="tac-btn tac-btn-action">التنبيهات</Link>
        </div>
      </header>

      {/* المحتوى الرئيسي */}
      <main className="flex-1 flex flex-col relative">
        {children}
      </main>
    </div>
  );
}
