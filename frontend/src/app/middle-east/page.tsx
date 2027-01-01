import { redirect } from "next/navigation";

// Batch 82: Middle East merged into the /news hub ("الأخبار") as a tab.
// Old links/bookmarks keep working via this redirect.
export default function Page() {
  redirect("/news?tab=middle-east");
}
