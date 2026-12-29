"use client";

import { useEffect, useRef } from "react";
import { useQuery } from "@tanstack/react-query";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import ThreeGlobe from "three-globe";

import { api, type MapPoint } from "@/lib/api";

/**
 * Batch 21 — 3D tactical globe (the analyst-display reference the user
 * selected): dark sphere with atmosphere rim, theater-highlighted
 * country polygons (Yemen amber, Iran red), live points from the same
 * map endpoints as IntelMap, animated great-arc routes between the
 * busiest cities and the Sanaa hub, and city labels.
 *
 * three-globe 2.42.4 is class-based (`new ThreeGlobe()` is an Object3D),
 * so the renderer/scene/camera/controls are managed here directly.
 *
 * Batch 23 root cause (from the user's on-screen diagnostic): Batch
 * 21/22 called globe.gl-style methods that do not exist in
 * three-globe 2.42 — `pointLabel`, `arcStrokeWidth`, `labelDotColor`
 * — hidden by an `any`-typed ref. Every chain below is now the real
 * 2.42 API (verified against the installed .d.ts), the ref is typed
 * so a wrong name fails the build, and `setPointOfView(camera)` is
 * fed every frame as the library documents.
 *
 * Batch 24 (from the user's screenshot): the sphere overflowed the
 * short wide panel (clipped top/bottom, black Lambert points with
 * no lights in the scene, sub-visible labels). Fixes: scene lights
 * (points layer is MeshLambertMaterial), fit-to-panel camera
 * distance computed from the container aspect so sphere+halo sit
 * fully inside, graticules on, larger points/labels, explicit
 * SANAA hub label.
 *
 * Batch 25 (user screenshot): place_name is "Arabic (English)" and
 * the bundled Helvetiker typeface has no Arabic glyphs — labels
 * rendered as ????? boxes. Labels now use the Latin part only
 * (latinLabel), fit margin widened, rounder/bigger points.
 *
 * Batch 26 (user screenshot): the first-fit distance locked in a
 * transient wrong aspect and the globe rendered tiny. fit() now
 * re-applies the fitted distance on every resize UNTIL the user
 * first interacts (OrbitControls "start"), after which zoom is
 * fully theirs. Margin back to 0.90 (Batch 24 proportions).
 *
 * Batch 27 (user screenshot): even correctly fitted, the sphere
 * sat at ~70% of panel height (halo-inclusive fit) and read as
 * "tiny" in the wide panel. The reference globe fills ~90%+ of
 * its panel height. Fit now targets the SPHERE at 84% of the
 * limiting dimension (halo grazes the panel edges, as in the
 * reference), slower auto-rotation, opening view centred on the
 * Gulf theatre (lat 28, lng 42).
 *
 * Batch 28 (user: "map area is very small"): the wide short panel
 * starves the sphere however it is fitted. Dashboard gives the
 * map section more height (slimmer hero + bottom strip) and the
 * sphere now fills 96% of the canvas height (halo clipped at the
 * panel edges, reference-style presence). Rotation slowed to
 * 0.15 so the home theatre remains in frame.
 *
 * Batch 29 (reference re-examined + user "no change"): the
 * reference sphere is LARGER than its panel — clipped top and
 * bottom, side panels floating over it. Deliberate oversize:
 * sphere diameter 135% of canvas height (fit factor 1.35),
 * halo spilling past the panel edges. Immersion over containment.
 *
 * Batch 30: the canvas is now the full dashboard backdrop
 * (dashboard renders the globe layer absolute inset-0 at xl,
 * hero/rails/mosaic floating over it — "doesn't cover the
 * screen" fixed structurally). Label size 2.1 -> 1.5 (the
 * SANAA sprite was gigantic at immersive distance).
 *
 * Batch 32: auto-rotation 0.15 -> 0.08 — at 0.15 the opening Gulf
 * view drifted to empty ocean within minutes (user screenshots);
 * 0.08 keeps the home theatre in frame for a long while.
 *
 * Failure contract: ANY WebGL/library/data-boot failure calls
 * onFallback so the dashboard swaps back to the proven 2D IntelMap.
 * The globe is a progressive enhancement, never a single point of
 * failure. Data is the platform's real geolocated feed (no fixtures):
 * only the arc *routes* are derived geometry between real cities.
 */
export type GlobeRange = "all" | "24h" | "48h" | "72h" | "7d";  // Batch 52: timeline slider steps

const COUNTRIES_URL =
  "https://cdn.jsdelivr.net/gh/johan/world.geo.json@master/countries.geo.json";
const HUB = { lat: 15.35, lng: 44.19, name: "SANAA" };

const THREAT_COLORS: Record<string, string> = {
  CRITICAL: "#ef4444",
  HIGH: "#f97316",
  MEDIUM: "#eab308",
  LOW: "#9aa578",
};

function pointColor(p: MapPoint): string {
  const t = String((p as { threat_level?: string }).threat_level ?? "").toUpperCase();
  if (THREAT_COLORS[t]) return THREAT_COLORS[t];
  if (p.kind === "flight") return (p as { _mil?: unknown })._mil ? "#e879f9" : "#fde68a"; // Batch 54 military tint
  if (p.kind === "weather") {
    // Batch 53 (rain): wet cities turn blue, intensity by mm.
    const rain = Number((p as { _precip?: unknown })._precip ?? 0);
    if (rain > 0) return rain >= 10 ? "#2563eb" : rain >= 2 ? "#3b82f6" : "#60a5fa";
    const t = Number((p as { _temp?: unknown })._temp ?? 20);
    return t >= 30 ? "#ef4444" : t >= 20 ? "#f97316" : t >= 10 ? "#eab308" : t >= 0 ? "#22d3ee" : "#7dd3fc";
  }
  if (p.kind === "aqi") {
    const a = Number((p as { _aqi?: unknown })._aqi ?? 50);
    return a <= 50 ? "#4ade80" : a <= 100 ? "#facc15" : a <= 150 ? "#fb923c" : a <= 200 ? "#f87171" : "#c084fc";
  }
  if (p.kind === "chokepoint") return "#fb7185";
  if (p.kind === "aurora") return "#a3e635";
  if (p.kind === "wave") {
    const h = Number((p as { _h?: unknown })._h ?? 0);
    return h >= 4 ? "#a855f7" : h >= 2.5 ? "#6366f1" : h >= 1 ? "#38bdf8" : "#7dd3fc";
  }
  if (p.kind === "port") return "#67e8f9";
  if (p.kind === "terminator") return "#94a3b8";
  if (p.kind === "satellite") return "#e0f2fe";
  if (p.kind === "earthquake") {
    const m = Number((p as { _mag?: unknown })._mag ?? 4.5);
    return m >= 6 ? "#ef4444" : m >= 5 ? "#f97316" : "#eab308";
  }
  if (p.kind === "event") return "#f59e0b";
  if (p.kind === "camera") return "#10b981";
  if (p.kind === "social_post") return "#a78bfa";
  return "#22d3ee";
}

interface CityAgg {
  lat: number;
  lng: number;
  name: string;
  /** Latin-script label for three-globe's Helvetiker typeface
   * (no Arabic glyphs — Batch 25); "" when the city has none. */
  label: string;
  count: number;
  color: string;
}

/** Extract the Latin-script part of a gazetteer place name like
 * "تل أبيب (Tel Aviv)" -> "Tel Aviv"; "" for pure-Arabic names. */
function latinLabel(raw?: string | null): string {
  if (!raw) return "";
  const runs = raw.match(/[A-Za-z][A-Za-z .'-]*/g) ?? [];
  const best = runs.map((r) => r.trim()).filter(Boolean).sort((x, y) => y.length - x.length)[0];
  return best ?? "";
}

function aggregateCities(points: MapPoint[]): CityAgg[] {
  const byKey = new Map<string, CityAgg & { score: number }>();
  for (const p of points) {
    const key = `${p.latitude.toFixed(1)},${p.longitude.toFixed(1)}`;
    const threat = String((p as { threat_level?: string }).threat_level ?? "").toUpperCase();
    const score = threat === "CRITICAL" ? 4 : threat === "HIGH" ? 3 : threat === "MEDIUM" ? 2 : 1;
    const label = latinLabel(p.place_name) || latinLabel(p.city);
    const cur = byKey.get(key);
    if (cur) {
      cur.count += 1;
      if (!cur.label && label) cur.label = label;
      if (score > cur.score) {
        cur.score = score;
        cur.color = pointColor(p);
      }
    } else {
      byKey.set(key, {
        lat: p.latitude,
        lng: p.longitude,
        name: p.place_name || p.city || "",
        label,
        count: 1,
        color: pointColor(p),
        score,
      });
    }
  }
  return [...byKey.values()]
    .sort((a, b) => b.count - a.count)
    .filter((c) => c.name.trim().length > 0);
}

// three-globe spherical convention (lat/lng -> cartesian, radius units).
function latLngToVec3(lat: number, lng: number, r: number): THREE.Vector3 {
  const phi = ((90 - lat) * Math.PI) / 180;
  const theta = ((lng + 180) * Math.PI) / 180;
  return new THREE.Vector3(
    -r * Math.sin(phi) * Math.cos(theta),
    r * Math.cos(phi),
    r * Math.sin(phi) * Math.sin(theta)
  );
}

// Batch 50: USGS earthquakes + CelesTrak stations propagation (OSIRIS-style layers).
interface SatLib {
  twoline2satrec: (l1: string, l2: string) => unknown;
  propagate: (rec: unknown, date: Date) => { position?: unknown };
  gstime: (date: Date) => unknown;
  eciToGeodetic: (pos: unknown, gmst: unknown) => { latitude: number; longitude: number } | null;
  degreesLat: (rad: number) => number;
  degreesLong: (rad: number) => number;
}

function baseGlobePoint(partial: Partial<MapPoint> & { latitude: number; longitude: number }): MapPoint {
  return {
    id: 0, kind: "", title: "", url: null, time: null,
    precision: "exact", coordinate_source: "", verification_status: "verified", approx: false,
    ...partial,
  };
}

async function fetchEarthquakes(): Promise<MapPoint[]> {
  const res = await fetch("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/2.5_day.geojson");
  if (!res.ok) throw new Error("usgs " + res.status);
  const gj = (await res.json()) as { features?: Array<{ geometry?: { coordinates?: unknown[] } | null; properties?: { mag?: unknown; place?: unknown; url?: unknown; time?: unknown } | null }> };
  const rows = (gj.features ?? []).flatMap((f, i) => {
    const coords = f?.geometry?.coordinates;
    const mag = Number(f?.properties?.mag);
    if (!Array.isArray(coords) || !Number.isFinite(mag)) return [];
    const lat = Number(coords[1]);
    const lng = Number(coords[0]);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return [];
    const t = Number(f?.properties?.time);
    return [baseGlobePoint({
      id: -1000000 - i, kind: "earthquake",
      title: String(f?.properties?.place ?? "Earthquake"),
      place_name: String(f?.properties?.place ?? ""),
      url: typeof f?.properties?.url === "string" ? f.properties.url : null,
      time: Number.isFinite(t) ? new Date(t).toISOString() : null,
      latitude: lat, longitude: lng,
      coordinate_source: "USGS", is_breaking: mag >= 6,
      _mag: mag,
    })];
  });
  rows.sort((a, b) => Number(b._mag ?? 0) - Number(a._mag ?? 0));
  return rows.slice(0, 180);
}

async function fetchSatellites(): Promise<MapPoint[]> {
  const res = await fetch("https://celestrak.org/NORAD/elements/gp.php?GROUP=stations&FORMAT=tle");
  if (!res.ok) throw new Error("celestrak " + res.status);
  const text = await res.text();
  const satLib = (await import("satellite.js")) as unknown as SatLib;
  const lines = text.split("\n").map((x) => x.trim()).filter(Boolean);
  const now = new Date();
  const gmst = satLib.gstime(now);
  const seen = new Set<string>();
  const out: MapPoint[] = [];
  for (let i = 0; i + 2 < lines.length; i += 3) {
    const name = lines[i];
    const l1 = lines[i + 1];
    const l2 = lines[i + 2];
    if (!l1.startsWith("1 ") || !l2.startsWith("2 ")) continue;
    const norad = l1.slice(2, 7).trim();
    if (seen.has(norad)) continue;
    seen.add(norad);
    try {
      const rec = satLib.twoline2satrec(l1, l2);
      const pv = satLib.propagate(rec, now);
      if (!pv?.position || typeof pv.position !== "object") continue;
      const geo = satLib.eciToGeodetic(pv.position, gmst);
      if (!geo) continue;
      const lat = satLib.degreesLat(geo.latitude);
      const lng = satLib.degreesLong(geo.longitude);
      if (!Number.isFinite(lat) || !Number.isFinite(lng)) continue;
      out.push(baseGlobePoint({
        id: -2000000 - out.length, kind: "satellite",
        title: name, place_name: name,
        time: now.toISOString(),
        latitude: lat, longitude: lng,
        coordinate_source: "CelesTrak",
      }));
    } catch {
      continue;
    }
    if (out.length >= 120) break;
  }
  return out;
}

// Batch 52: day/night terminator — 72 points on the great circle
// perpendicular to the subsolar direction (recomputed per render).
function auroraRingPoints(kp: number): MapPoint[] {
  // Batch 55: auroral oval latitude shrinks toward the equator as Kp rises.
  const band = Math.max(50, Math.min(72, 67 - kp * 1.8));
  const out: MapPoint[] = [];
  let n = 0;
  for (const sign of [1, -1]) {
    for (let i = 0; i < 48; i++) {
      out.push(baseGlobePoint({
        id: -9000000 - n, kind: "aurora", title: "Auroral oval",
        place_name: "", time: new Date().toISOString(),
        latitude: sign * band, longitude: -180 + i * 7.5,
        coordinate_source: "NOAA SWPC Kp", _kp: kp,
      }));
      n++;
    }
  }
  return out;
}

function sunTerminatorPoints(now: Date): MapPoint[] {
  const start = Date.UTC(now.getUTCFullYear(), 0, 0);
  const doy = Math.floor((now.getTime() - start) / 864e5);
  const declRad = -23.44 * Math.cos((((doy + 10) / 365.25) * 2 * Math.PI)) * (Math.PI / 180);
  const utcHours = now.getUTCHours() + now.getUTCMinutes() / 60;
  let subLng = 180 - 15 * utcHours;
  while (subLng > 180) subLng -= 360;
  while (subLng < -180) subLng += 360;
  const subLngRad = (subLng * Math.PI) / 180;
  const sx = Math.cos(declRad) * Math.cos(subLngRad);
  const sy = Math.cos(declRad) * Math.sin(subLngRad);
  const sz = Math.sin(declRad);
  let ux = -sy, uy = sx, uz = 0;
  const ul = Math.hypot(ux, uy);
  if (ul < 1e-6) { ux = 1; uy = 0; uz = 0; } else { ux /= ul; uy /= ul; }
  const vx = sy * uz - sz * uy;
  const vy = sz * ux - sx * uz;
  const vz = sx * uy - sy * ux;
  const out: MapPoint[] = [];
  for (let i = 0; i < 72; i++) {
    const th = (i / 72) * 2 * Math.PI;
    const px = ux * Math.cos(th) + vx * Math.sin(th);
    const py = uy * Math.cos(th) + vy * Math.sin(th);
    const pz = uz * Math.cos(th) + vz * Math.sin(th);
    const lat = (Math.asin(Math.max(-1, Math.min(1, pz))) * 180) / Math.PI;
    const lng = (Math.atan2(py, px) * 180) / Math.PI;
    out.push(baseGlobePoint({ id: -5000000 - i, kind: "terminator", title: "", latitude: lat, longitude: lng, coordinate_source: "solar" }));
  }
  return out;
}

export function GlobeMap({
  range = "all",
  onFallback,
  onPointPick,
}: {
  range?: GlobeRange;
  onPointPick?: (p: MapPoint) => void;  // Batch 56
  onFallback?: (reason?: string) => void;
}) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const globeRef = useRef<InstanceType<typeof ThreeGlobe> | null>(null);
  const failedRef = useRef(false);
  const fallbackRef = useRef(onFallback);
  const pickCbRef = useRef(onPointPick);  // Batch 56
  pickCbRef.current = onPointPick;
  const pickGroupRef = useRef<THREE.Group | null>(null);
  const pickMeshRef = useRef<THREE.InstancedMesh | null>(null);
  const pickPointsRef = useRef<MapPoint[]>([]);
  fallbackRef.current = onFallback;

  const rangeHours = range === "all" ? 0 : range === "7d" ? 168 : parseInt(range, 10) || 24;
  const dateFrom = rangeHours === 0 ? undefined : new Date(Date.now() - rangeHours * 36e5).toISOString().slice(0, 10);
  const query = { date_from: dateFrom };

  const newsQ = useQuery({
    queryKey: ["globe-news", query],
    queryFn: () => api.getMapPoints("news", query),
    retry: false,
  });
  const eventsQ = useQuery({
    queryKey: ["globe-events", query],
    queryFn: () => api.getMapPoints("events", query),
    retry: false,
  });
  const socialQ = useQuery({
    queryKey: ["globe-social", query],
    queryFn: () => api.getMapPoints("social", query),
    retry: false,
  });
  const earthquakesQ = useQuery({
    queryKey: ["globe-earthquakes"],
    queryFn: fetchEarthquakes,
    retry: false,
    staleTime: 300000,
  });
  const satellitesQ = useQuery({
    queryKey: ["globe-satellites"],
    queryFn: fetchSatellites,
    retry: false,
    staleTime: 60000,
    refetchInterval: 60000,
  });
  const flightsQ = useQuery({
    queryKey: ["globe-flights"],
    queryFn: () => api.getFlights(),
    retry: false,
    staleTime: 20000,
    refetchInterval: 30000,
  });
  const weatherQ = useQuery({
    queryKey: ["globe-weather"],
    queryFn: () => api.getWeather(),
    retry: false,
    staleTime: 900000,
  });
  const cablesQ = useQuery({
    queryKey: ["globe-cables"],
    queryFn: () => api.getCables(),
    retry: false,
    staleTime: 86400000,
  });
  const portsQ = useQuery({
    queryKey: ["globe-ports"],
    queryFn: () => api.getPorts(),
    retry: false,
    staleTime: 86400000,
  });
  const windQ = useQuery({
    queryKey: ["globe-wind"],
    queryFn: () => api.getWind(),
    retry: false,
    staleTime: 1800000,
  });
  const aqiQ = useQuery({
    queryKey: ["globe-aqi"],
    queryFn: () => api.getAqi(),
    retry: false,
    staleTime: 900000,
  });
  const chokepointsQ = useQuery({
    queryKey: ["globe-chokepoints"],
    queryFn: () => api.getChokepoints(),
    retry: false,
    staleTime: 86400000,
  });
  const kpQ = useQuery({
    queryKey: ["globe-kp"],
    queryFn: () => api.getKp(),
    retry: false,
    staleTime: 900000,
    refetchInterval: 900000,
  });
  const wavesQ = useQuery({
    queryKey: ["globe-waves"],
    queryFn: () => api.getWaves(),
    retry: false,
    staleTime: 1800000,
  });
  const camerasQ = useQuery({
    queryKey: ["globe-cameras"],
    queryFn: async () => {
      const first = await api.getCameras({ enabled_only: true, size: 100, page: 1 });
      const pages = Math.min(first.meta?.pages ?? 1, 3);
      if (pages <= 1) return first.items;
      const rest = await Promise.all(
        Array.from({ length: pages - 1 }, (_, i) =>
          api.getCameras({ enabled_only: true, size: 100, page: i + 2 })));
      return [...first.items, ...rest.flatMap((r) => r.items)];
    },
    retry: false,
    staleTime: 300000,
  });

  const fail = (reason?: string) => {
    if (failedRef.current) return;
    failedRef.current = true;
    if (reason) console.error("[globe] fallback:", reason);
    fallbackRef.current?.(reason);
  };

  // Boot once: WebGL probe -> renderer/scene/camera -> globe + controls.
  useEffect(() => {
    const el = mountRef.current;
    if (!el) return;
    let probe: WebGLRenderingContext | null = null;
    try {
      const canvas = document.createElement("canvas");
      probe =
        (canvas.getContext("webgl2") as WebGLRenderingContext | null) ??
        canvas.getContext("webgl");
    } catch {
      probe = null;
    }
    if (!probe) {
      fail("WEBGL_UNAVAILABLE");
      return;
    }

    let renderer: THREE.WebGLRenderer;
    let controls: OrbitControls;
    let raf = 0;
    let resumeTimer: ReturnType<typeof setTimeout> | null = null;
    let ro: ResizeObserver | null = null;
    try {
      const width = el.clientWidth || 1;
      const height = el.clientHeight || 1;
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
      renderer.setSize(width, height, false);
      renderer.setClearColor(0x000000, 0);
      el.replaceChildren(renderer.domElement);
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      renderer.domElement.style.display = "block";

      const scene = new THREE.Scene();
      // Batch 24: the points layer is MeshLambertMaterial — without
      // lights every point rendered BLACK (user screenshot). The
      // sphere material is MeshBasicMaterial and ignores lights.
      scene.add(new THREE.AmbientLight(0xffffff, 1.7));
      const keyLight = new THREE.DirectionalLight(0xffffff, 1.1);
      keyLight.position.copy(latLngToVec3(24, 45, 300));
      scene.add(keyLight);
      const camera = new THREE.PerspectiveCamera(42, width / height, 1, 3000);
      camera.position.copy(latLngToVec3(28, 42, 380));
      camera.lookAt(0, 0, 0);

      const globe = new ThreeGlobe({ waitForGlobeReady: false, animateIn: false })
        .globeMaterial(
          new THREE.MeshBasicMaterial({ color: new THREE.Color("#0a1016") })
        )
        .showAtmosphere(true)
        .showGraticules(true)
        .atmosphereColor("#22d3ee")
        .atmosphereAltitude(0.24);
      scene.add(globe);
      globeRef.current = globe;
      const pickGroup = new THREE.Group();  // Batch 56 pick targets
      scene.add(pickGroup);
      pickGroupRef.current = pickGroup;

      controls = new OrbitControls(camera, renderer.domElement);
      controls.enablePan = false;
      controls.enableZoom = true;
      controls.minDistance = 135;
      controls.maxDistance = 600;
      controls.rotateSpeed = 0.55;
      controls.autoRotate = true;
      controls.autoRotateSpeed = 0.08;
      let userInteracted = false;
      controls.addEventListener("start", () => {
        userInteracted = true;
        controls.autoRotate = false;
        if (resumeTimer) clearTimeout(resumeTimer);
      });
      controls.addEventListener("end", () => {
        resumeTimer = setTimeout(() => {
          controls.autoRotate = true;
        }, 4000);
      });

      // Batch 56: click-to-inspect via raycast against the pick mesh
      // (three-globe 2.42 has no onPointClick). Drags are ignored so
      // orbit rotation never triggers a pick.
      const raycaster = new THREE.Raycaster();
      const ndc = new THREE.Vector2();
      const pickAt = (ev: PointerEvent): MapPoint | null => {
        const mesh = pickMeshRef.current;
        if (!mesh) return null;
        const rect = renderer.domElement.getBoundingClientRect();
        ndc.x = ((ev.clientX - rect.left) / rect.width) * 2 - 1;
        ndc.y = -(((ev.clientY - rect.top) / rect.height) * 2 - 1);
        raycaster.setFromCamera(ndc, camera);
        const hits = raycaster.intersectObject(mesh, false);
        const id = hits[0]?.instanceId;
        return id == null ? null : (pickPointsRef.current[id] ?? null);
      };
      let downX = 0, downY = 0, downT = 0, lastHover = 0;
      const onPointerDown = (ev: PointerEvent) => {
        downX = ev.clientX; downY = ev.clientY; downT = performance.now();
      };
      const onPointerUp = (ev: PointerEvent) => {
        if (Math.hypot(ev.clientX - downX, ev.clientY - downY) > 6) return;
        if (performance.now() - downT > 600) return;
        const hit = pickAt(ev);
        if (hit) pickCbRef.current?.(hit);
      };
      const onPointerMove = (ev: PointerEvent) => {
        if (ev.buttons !== 0) return;
        const now = performance.now();
        if (now - lastHover < 60) return;
        lastHover = now;
        renderer.domElement.style.cursor = pickAt(ev) ? "pointer" : "";
      };
      renderer.domElement.addEventListener("pointerdown", onPointerDown);
      renderer.domElement.addEventListener("pointerup", onPointerUp);
      renderer.domElement.addEventListener("pointermove", onPointerMove);

      globe.setPointOfView(camera);
      const tick = () => {
        raf = requestAnimationFrame(tick);
        controls.update();
        // Documented integration: layers (labels/arcs) need the live
        // camera POV to stay synchronized with the view.
        globe.setPointOfView(camera);
        renderer.render(scene, camera);
      };
      tick();

      // Batch 24: distance that fits sphere+halo inside BOTH axes of
      // the (short, wide) panel — the reference shows the whole
      // globe with its halo, never clipped by the panel edges.
      // (Batch 26: no fittedOnce latch — see fit() below.)
      const fitDistance = (aspect: number) => {
        // Batch 29: SPHERE diameter is 135% of the limiting
        // dimension — deliberately clipped top/bottom like the
        // reference (Batch 28 line below kept for the math record).
        // Batch 28: SPHERE diameter fills 96% of the limiting
        // dimension (projected fractions, not angular): the halo
        // then grazes top/bottom edges exactly like the reference.
        const halfV = THREE.MathUtils.degToRad(camera.fov / 2);
        const halfH = Math.atan(Math.tan(halfV) * aspect);
        const limiting = Math.min(halfV, halfH);
        const alpha = Math.atan(Math.tan(limiting) * 1.35);
        return 100 / Math.sin(alpha);
      };
      const fit = () => {
        const w = el.clientWidth || 1;
        const h = el.clientHeight || 1;
        renderer.setSize(w, h, false);
        camera.aspect = w / h;
        camera.updateProjectionMatrix();
        if (!userInteracted) {
          // Refit on every resize until first interaction: the very
          // first measurement can catch a transient layout aspect
          // (Batch 26 tiny-globe screenshot).
          const dir = camera.position.clone().normalize();
          camera.position.copy(dir.multiplyScalar(fitDistance(w / h)));
          camera.lookAt(0, 0, 0);
        }
        try {
          globe.rendererSize(new THREE.Vector2(w, h));
        } catch {
          /* internal sizing hint only */
        }
      };
      fit();
      ro = new ResizeObserver(fit);
      ro.observe(el);

      // Theater polygons (Yemen amber / Iran red over dark landmass).
      let cancelled = false;
      fetch(COUNTRIES_URL)
        .then((r) => r.json())
        .then((d: GeoJSON.FeatureCollection) => {
          if (cancelled) return;
          const features = (d.features ?? []).map((f) => ({
            ...f,
            properties: { ...(f.properties ?? {}), iso: String(f.id ?? "") },
          }));
          globe
            .polygonsData(features)
            .polygonCapColor((f: { properties?: { iso?: string } }) => {
              const iso = f.properties?.iso ?? "";
              if (iso === "YEM") return "rgba(245,158,11,0.30)";
              if (iso === "IRN") return "rgba(239,68,68,0.24)";
              return "rgba(148,163,184,0.10)";
            })
            .polygonSideColor(() => "rgba(0,0,0,0)")
            .polygonStrokeColor((f: { properties?: { iso?: string } }) => {
              const iso = f.properties?.iso ?? "";
              if (iso === "YEM") return "rgba(245,158,11,0.95)";
              if (iso === "IRN") return "rgba(239,68,68,0.85)";
              return "rgba(125,211,252,0.22)";
            })
            .polygonAltitude(() => 0.004);
        })
        .catch(() => undefined);

      return () => {
        cancelled = true;
        cancelAnimationFrame(raf);
        if (resumeTimer) clearTimeout(resumeTimer);
        ro?.disconnect();
        renderer.domElement.removeEventListener("pointerdown", onPointerDown);
        renderer.domElement.removeEventListener("pointerup", onPointerUp);
        renderer.domElement.removeEventListener("pointermove", onPointerMove);
        controls.dispose();
        renderer.dispose();
        globe.traverse((obj: THREE.Object3D) => {
          // eslint-disable-next-line @typescript-eslint/no-explicit-any
          const mesh = obj as any;
          if (mesh.geometry) mesh.geometry.dispose();
          const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
          for (const m of mats) m?.dispose?.();
        });
        globeRef.current = null;
        el.replaceChildren();
      };
    } catch (err) {
      fail("BOOT: " + (err instanceof Error ? err.message : String(err)));
      return;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Live data -> points, hub arcs, city labels.
  const pointsKey = `${range}:${newsQ.dataUpdatedAt}:${eventsQ.dataUpdatedAt}:${socialQ.dataUpdatedAt}:${earthquakesQ.dataUpdatedAt}:${satellitesQ.dataUpdatedAt}:${flightsQ.dataUpdatedAt}:${weatherQ.dataUpdatedAt}:${cablesQ.dataUpdatedAt}:${portsQ.dataUpdatedAt}:${windQ.dataUpdatedAt}:${aqiQ.dataUpdatedAt}:${chokepointsQ.dataUpdatedAt}:${kpQ.dataUpdatedAt}:${wavesQ.dataUpdatedAt}:${camerasQ.dataUpdatedAt}`;
  useEffect(() => {
    const globe = globeRef.current;
    if (!globe) return;
    const pts: MapPoint[] = [
      ...(newsQ.data?.points ?? []),
      ...(eventsQ.data?.points ?? []),
      ...(socialQ.data?.points ?? []),
    ]
      .filter(
        (p) =>
          Number.isFinite(p.latitude) &&
          Number.isFinite(p.longitude) &&
          Math.abs(p.latitude) <= 90
      )
      .sort((a, b) => Number(b.is_breaking ?? false) - Number(a.is_breaking ?? false))
      .slice(0, 350);

    const cities = aggregateCities(pts);
    const top = cities.slice(0, 8);
    const arcs = top
      .filter((c) => Math.abs(c.lat - HUB.lat) > 0.5 || Math.abs(c.lng - HUB.lng) > 0.5)
      .map((c) => ({
        startLat: HUB.lat,
        startLng: HUB.lng,
        endLat: c.lat,
        endLng: c.lng,
        color: c.color,
      }));

    const terminatorPts = sunTerminatorPoints(new Date());
    const flightPts = (flightsQ.data ?? []).map((f, i) => baseGlobePoint({
      id: -3000000 - i, kind: "flight",
      title: `${f.flight || "Aircraft"}${f.atype ? " (" + f.atype + ")" : ""}`,
      place_name: f.flight || "", time: new Date().toISOString(),
      latitude: f.lat, longitude: f.lon,
      coordinate_source: "ADS-B (adsb.lol)", _alt: f.alt, _mil: f.mil ?? false,
    }));
    const weatherPts = (weatherQ.data ?? []).map((w, i) => baseGlobePoint({
      id: -4000000 - i, kind: "weather", title: w.name, place_name: w.name,
      latitude: w.lat, longitude: w.lon,
      coordinate_source: "Open-Meteo", _temp: w.temp,
      _precip: w.precip_mm ?? 0, _wind: w.wind_kmh ?? 0,
    }));
    const portPts = (portsQ.data ?? []).map((p, i) => baseGlobePoint({
      id: -6000000 - i, kind: "port", title: p.name, place_name: p.name,
      latitude: p.lat, longitude: p.lon,
      coordinate_source: "Natural Earth ports",
    }));
    const aqiPts = (aqiQ.data ?? []).map((w, i) => baseGlobePoint({
      id: -7000000 - i, kind: "aqi", title: w.name, place_name: w.name,
      // Offset NE of the weather dot so both stay visible (Batch 54).
      latitude: w.lat + 1.5, longitude: w.lon + 1.5,
      coordinate_source: "Open-Meteo air quality", _aqi: w.aqi,
    }));
    const chokepointPts = (chokepointsQ.data ?? []).map((c, i) => baseGlobePoint({
      id: -8000000 - i, kind: "chokepoint", title: c.name, place_name: c.name,
      latitude: c.lat, longitude: c.lon,
      coordinate_source: "Strategic chokepoint",
    }));
    const wavePts = (wavesQ.data ?? []).map((w, i) => baseGlobePoint({
      id: -10000000 - i, kind: "wave", title: "Wave height " + w.h.toFixed(1) + "m",
      place_name: "", time: new Date().toISOString(),
      latitude: w.lat, longitude: w.lon,
      coordinate_source: "Open-Meteo marine", _h: w.h,
    }));
    const auroraPts = kpQ.data ? auroraRingPoints(kpQ.data.kp) : [];
    const cameraPts = [...(camerasQ.data ?? [])]
      .sort((a, b) => Number(Boolean(b.stream_url)) - Number(Boolean(a.stream_url)))
      .filter((c) => c.latitude != null && c.longitude != null && Number.isFinite(c.latitude) && Number.isFinite(c.longitude))
      .map((c, i) => baseGlobePoint({
        id: -11000000 - i, kind: "camera", title: c.name,
        place_name: c.location_name || c.country_code || "",
        time: c.last_seen_at ?? c.last_checked_at ?? null,
        latitude: c.latitude as number, longitude: c.longitude as number,
        coordinate_source: "Camera", _camera: c,
      }));

    const allPts = [...pts, ...(earthquakesQ.data ?? []), ...(satellitesQ.data ?? []), ...flightPts, ...weatherPts, ...portPts, ...aqiPts, ...chokepointPts, ...wavePts, ...auroraPts, ...cameraPts, ...terminatorPts];
    pickPointsRef.current = allPts;

    try {
      globe
        .pointsData(allPts)
        .pointLat((d) => (d as MapPoint).latitude)
        .pointLng((d) => (d as MapPoint).longitude)
        .pointColor((d) => pointColor(d as MapPoint))
        .pointRadius((d) => {
          const gp = d as MapPoint;
          if (gp.kind === "terminator") return 0.3;
          if (gp.kind === "chokepoint") return 0.85;
          if (gp.kind === "aurora") return 0.22 + Math.min(9, Number((gp as { _kp?: unknown })._kp ?? 0)) * 0.02;
          if (gp.kind === "wave") return 0.35 + Math.min(0.4, Number((gp as { _h?: unknown })._h ?? 0) / 6 * 0.4);
          if (gp.kind === "camera") return 0.55;
          if (gp.kind === "flight") return (gp as { _mil?: unknown })._mil ? 0.45 : 0.3; // Batch 54
          if (gp.kind === "weather") return 0.55 + Math.min(0.4, Number((gp as { _wind?: unknown })._wind ?? 0) / 150); // Batch 53 wind swell
          if (gp.kind === "aqi") return 0.5;
          if (gp.kind === "satellite") return 0.32;
          if (gp.kind === "earthquake") return Math.min(1.15, 0.45 + Number((gp as { _mag?: unknown })._mag ?? 4.5) * 0.09);
          return gp.is_breaking ? 0.95 : 0.65;
        })
        .pointResolution(20)
        .pointAltitude((d) => {
          const gp = d as MapPoint;
          if (gp.kind === "flight") return 0.02 + Math.min(0.1, Number((gp as { _alt?: unknown })._alt ?? 0) / 400000);
          return 0.02;
        })
        // NOTE: no .pointLabel in three-globe 2.42 (globe.gl only) —
        // Batch 23 removed it; city labels below carry the names.
        .arcsData(arcs)
        .arcColor((d: unknown) => (d as { color: string }).color)
        .arcStroke(0.35)
        .arcDashLength(0.38)
        .arcDashGap(0.12)
        .arcDashAnimateTime(4200)
        .labelsData([
          { lat: HUB.lat, lng: HUB.lng, name: HUB.name, count: 999, color: "#f59e0b" },
          // Batch 25: Latin labels only (Helvetiker has no Arabic
          // glyphs — Arabic names rendered as ????? tofu boxes).
          ...cities
            .filter((c) => c.label && c.name !== HUB.name)
            .map((c) => ({ ...c, name: c.label })),
        ].slice(0, 12))
        .labelLat((d) => (d as CityAgg).lat)
        .labelLng((d) => (d as CityAgg).lng)
        .labelText((d) => (d as CityAgg).name)
        .labelAltitude(() => 0.02)
        .labelSize(() => 1.5)
        .labelDotRadius(() => 0.45)
        .labelIncludeDot(true)
        // NOTE: no .labelDotColor in three-globe 2.42 — the dot takes
        // the label color (Batch 23).
        .labelColor(() => "rgba(226,246,255,0.92)")
        .labelResolution(2)
        .pathsData([...(cablesQ.data ?? []).map((c) => ({ ...c, kind: "cable" })), ...(windQ.data ?? [])])
        .pathPoints((d) => (d as { coords: [number, number][] }).coords)
        .pathPointLat((pt) => (pt as [number, number])[0])
        .pathPointLng((pt) => (pt as [number, number])[1])
        .pathPointAlt(() => 0.008)
        .pathColor((d: unknown) => ((d as { kind?: string }).kind === "wind" ? "rgba(147,197,253,0.35)" : "rgba(56,189,248,0.4)"))
        .pathStroke((d: unknown) => ((d as { kind?: string }).kind === "wind" ? 0.3 : 0.55))
        .pathTransitionDuration(0);
        // Batch 56: invisible pick mesh mirroring pointsData for raycast clicks.
        const group = pickGroupRef.current;
        if (group) {
          while (group.children.length > 0) {
            const child = group.children[0] as THREE.InstancedMesh;
            group.remove(child);
            child.geometry.dispose();
            (child.material as THREE.Material).dispose();
            child.dispose();
          }
          const geo = new THREE.SphereGeometry(1.15, 8, 6);
          const mat = new THREE.MeshBasicMaterial({ transparent: true, opacity: 0, depthWrite: false });
          const mesh = new THREE.InstancedMesh(geo, mat, Math.max(1, allPts.length));
          const m4 = new THREE.Matrix4();
          allPts.forEach((pt, idx) => {
            const alt = pt.kind === "flight"
              ? 0.02 + Math.min(0.1, Number((pt as { _alt?: unknown })._alt ?? 0) / 400000)
              : 0.02;
            m4.setPosition(latLngToVec3(Number(pt.latitude), Number(pt.longitude), 100 * (1 + alt)));
            mesh.setMatrixAt(idx, m4);
          });
          mesh.count = allPts.length;
          mesh.instanceMatrix.needsUpdate = true;
          group.add(mesh);
          pickMeshRef.current = mesh;
        }
    } catch (err) {
      fail("DATA: " + (err instanceof Error ? err.message : String(err)));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [pointsKey]);

  return <div ref={mountRef} className="h-full w-full" aria-label="3D tactical globe" />;
}
