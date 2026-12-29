import { redirect } from "next/navigation";

// Batch 59: the standalone tactical-map page is removed. The single live
// map now exists only inside the unified ops-center dashboard. Any old
// link/bookmark to /map lands on the dashboard instead of an empty page.
export default function MapPage() {
  redirect("/dashboard");
}
