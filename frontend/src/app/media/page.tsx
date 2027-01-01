import { redirect } from "next/navigation";

// Batch 84: media center merged into the /news hub ("الأخبار")
// as the «المركز الإعلامي» tab. Old links keep working.
export default function Page() {
  redirect("/news?tab=media");
}
