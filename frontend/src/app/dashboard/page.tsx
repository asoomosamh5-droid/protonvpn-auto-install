"use client";
import dynamic from "next/dynamic";
import { TacticalLayout } from "../../components/tactical-layout";

// خريطة حية تفاعلية
const IntelMap = dynamic(() => import("@/components/feed/intel-map").then(m => m.IntelMap), {
  ssr: false,
});

export default function DashboardPage() {
  return (
    <TacticalLayout>
      <div className="tac-command-center">
        {/* الخريطة كخلفية حية */}
        <div className="tac-map-fullscreen">
          <IntelMap />
        </div>
        
        {/* لوحات البيانات الحية فوق الخريطة */}
        <aside className="tac-sidebar-overlay">
          <div className="tac-panel">
            <h2 className="tac-panel-title">مركز العمليات المباشر</h2>
            <div className="tac-data-stream">بيانات حية محدثة...</div>
          </div>
          <div className="tac-panel">
            <h2 className="tac-panel-title">تنبيهات حرجة</h2>
            <div className="tac-alerts">لا توجد اختراقات حالياً</div>
          </div>
        </aside>
      </div>
    </TacticalLayout>
  );
}
