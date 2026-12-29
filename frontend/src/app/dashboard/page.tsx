"use client";
import dynamic from "next/dynamic";
import { TacticalLayout } from "../../components/tactical-layout";

const IntelMap = dynamic(() => import("../../components/feed/intel-map").then(m => m.IntelMap), {
  ssr: false,
  loading: () => <div className="flex h-screen items-center justify-center text-amber-500 font-mono text-xl animate-pulse">جاري تهيئة مركز العمليات...</div>
});

export default function DashboardPage() {
  return (
    <TacticalLayout>
      <div className="tac-global-container">
        {/* الخريطة التفاعلية الحية */}
        <div className="tac-map-view">
          <IntelMap />
        </div>
        
        {/* لوحة تحكم ذكية تظهر البيانات عند الحاجة */}
        <div className="tac-ops-panel">
          <div className="tac-panel-header">قناة البيانات المباشرة</div>
          <div className="tac-live-data">
            {/* هنا ستظهر البيانات الحية التفاعلية */}
            <div className="tac-data-node">نظام التتبع: نشط</div>
            <div className="tac-data-node">التهديدات: جارٍ المسح</div>
          </div>
        </div>
      </div>
    </TacticalLayout>
  );
}
