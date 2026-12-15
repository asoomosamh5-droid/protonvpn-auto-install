export function bbToCenter(bb: any): { lat: number; lng: number } | null {
  let w: number | null = null, s: number | null = null, e: number | null = null, n: number | null = null;
  if (bb && typeof bb.west === "number" && typeof bb.south === "number" && typeof bb.east === "number" && typeof bb.north === "number") {
    w = bb.west; s = bb.south; e = bb.east; n = bb.north;
  } else if (Array.isArray(bb) && bb.length === 4 && bb.every((v: any) => typeof v === "number")) {
    [w, s, e, n] = bb;
  } else return null;
  if (w === null || s === null || e === null || n === null) return null;
  return { lat: (s + n) / 2, lng: (w + e) / 2 };
}

export function bbToPolygon(bb: any): number[][] | null {
  let w: number | null = null, s: number | null = null, e: number | null = null, n: number | null = null;
  if (bb && typeof bb.west === "number" && typeof bb.south === "number" && typeof bb.east === "number" && typeof bb.north === "number") {
    w = bb.west; s = bb.south; e = bb.east; n = bb.north;
  } else if (Array.isArray(bb) && bb.length === 4 && bb.every((v: any) => typeof v === "number")) {
    [w, s, e, n] = bb;
  } else return null;
  if (w === null || s === null || e === null || n === null) return null;
  if (w < -180 || e > 180 || w >= e || s < -90 || n > 90 || s >= n) return null;
  return [[w, s], [e, s], [e, n], [w, n], [w, s]];
}

export function acqColor(type: string | null): string {
  switch (type) {
    case "live": return "#ef4444";
    case "near_real_time": return "#38bdf8";
    case "recent": return "#22c55e";
    case "archive": return "#64748b";
    case "metadata_only": return "#94a3b8";
    default: return "#64748b";
  }
}
