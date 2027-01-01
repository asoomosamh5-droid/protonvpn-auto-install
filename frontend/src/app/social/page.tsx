import { redirect } from "next/navigation";

// Batch 83: social monitoring merged into the /news hub ("الأخبار")
// as the «مراقبة التواصل الاجتماعي» tab. Old links keep working.
export default function Page() {
  redirect("/news?tab=social");
}
