"use client";

import { TacticalLayout } from "@/components/tactical-layout";

export default function DashboardPage() {
  return (
    <TacticalLayout>
      <div className="min-h-screen">
        <h1 className="tac-heading-2 text-2xl mb-4">لوحة التحكم الاستخباراتية</h1>
        <p className="tac-caption mb-8">
          النظام مركزي الآن - جميع البيانات داخل الخريطة التفاعلية
        </p>
        <div className="tac-panel tac-panel-height-64">
          <div className="tac-panel-header">
            <h2 className="tac-panel-title">حالة النظام</h2>
          </div>
          <div className="tac-panel-body">
            <div className="flex items-center gap-3">
              <span className="tac-status-dot tac-status-dot-ok" />
              <span className="tac-caption">القاعدة جاهزة</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="tac-status-dot tac-status-dot-ok" /></span>
              <span className="tac-caption">الذاكرة المؤقتة</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="tac-status-dot tac-status-dot-ok" /></span>
              <span className="tac-caption">شبكة الويب</span>
            </div>
          </div>
        </div>
        <div className="tac-panel tac-panel-height-96">
          <div className="tac-panel-header">
            <h2 className="tac-panel-title">آخر الأخبار</h2>
          </div>
          <div className="tac-panel-body">
            <div className="space-y-2">
              <div className="tac-panel tac-panel-hover cursor-pointer p-3 rounded border-t-2" style={{ borderColor: "#ff6b6b" }}>
                <span className="tac-badge tac-badge-critical">حرج</span>
                <span className="truncate w-48 line-clamp-1" dir="auto">
                  حادث على الحدود - مشاركة فورية
                </span>
              </div>
              <div className="tac-panel tac-panel-hover cursor-pointer p-3 rounded border-t-2" style={{ borderColor: "#ffa366" }}>
                <span className="tac-badge tac-badge-high">مرتفع</span>
                <span className="truncate w-48 line-clamp-1" dir="auto">
                  مناورة عسكرية Joint Drill
                </span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </TacticalLayout>
  );
}