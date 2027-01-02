"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { keepPreviousData, useInfiniteQuery, useQuery, useQueries } from "@tanstack/react-query";  // Batch 70: keepPreviousData; Batch 89: infinite
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { ExternalLink, List, Map as MapIcon, Video, Image, Info, Camera, Play, Satellite, Search, Filter, Clock, Globe, X, Moon, Sun, Tv } from "lucide-react";  // Batch 67: Tv
import { useTheme } from "next-themes";
import { CamThumb } from "@/components/feed/cam-thumb";  // Batch 62 (HLS poster fallback)
import { matchCityInText, matchCountryInText } from "@/lib/city-gazetteer";  // Batch 67: headline-geo news points; Batch 70: country capitals
import { CameraViewer } from "@/components/feed/camera-viewer";  // Batch 60
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { EmptyState, LoadingState } from "@/components/feed/states";  // Batch 65: overview errors no longer block the map
import { InfiniteSentinel } from "@/components/feed/infinite-scroll";  // Batch 89: continuous scroll
import { api, type MapPoint, type CameraItem, type CameraSourceItem, type SatelliteSceneItem, type SatelliteSearchQuery, type SatelliteProviderItem } from "@/lib/api";
import { bbToCenter, bbToPolygon, acqColor } from "@/lib/satellite-geo";
import { useI18n } from "@/lib/i18n";
import { formatDate, formatNumber } from "@/lib/format";

const inputCls =
  "h-9 w-full rounded-md border border-input bg-background px-3 text-sm focus-visible:outline-none focus-visible:ring-1 focus-visible:ring-ring";
const labelCls = "text-xs font-medium text-muted-foreground";
// Batch 14: Esri official services (keyless, verified HTTP 200) —
// Carto raster tiles began serving "API KEY REQUIRED" watermarks.
const TILE_URL = process.env.NEXT_PUBLIC_MAP_TILE_URL || "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}"; // Batch 19: Esri dark raster = fallback basemap (CARTO tiles proved key-walled in-browser under the "API KEY REQUIRED" watermark)
const LIGHT_TILE_URL = process.env.NEXT_PUBLIC_MAP_LIGHT_TILE_URL || "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_TILE_URL = process.env.NEXT_PUBLIC_MAP_SATELLITE_URL || "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_LABELS_URL = "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";
// Batch 19: keyless OpenFreeMap vector dark style (near-black landmass,
// pale boundaries — the reference command-display look). Any style-load
// failure falls back automatically to the Esri raster style above.
const OFM_DARK_STYLE = "https://tiles.openfreemap.org/styles/dark";
// Batch 20: country polygons for theater highlights (feature id = ISO3).
const COUNTRIES_URL = "https://cdn.jsdelivr.net/gh/johan/world.geo.json@master/countries.geo.json";
type BasemapKind = "satellite" | "dark" | "light";
const KIND_COLORS: Record<string, string> = { news: "#2dd4bf", event: "#f59e0b", social_post: "#a78bfa" };
// Batch 65: live-TV channel points at their real HQ cities (click opens
// the channel popup / official HLS side viewer for Al Jazeera family).
const CHANNEL_POINTS: { cid: string; name: string; city: string; lat: number; lng: number; hls?: string }[] = [
  { cid: "UCfiwzLy-8yKzIbsmZTzxDgw", name: "الجزيرة", city: "الدوحة — قطر", lat: 25.2854, lng: 51.5310, hls: "https://live-hls-apps-aja-fa.getaj.net/AJA/index.m3u8" },
  { cid: "UCNye-wNBqNL5ZzHSJj3l8Bg", name: "Al Jazeera English", city: "الدوحة — قطر", lat: 25.3200, lng: 51.4700, hls: "https://live-hls-apps-aje-fa.getaj.net/AJE/index.m3u8" },
  { cid: "UCIJXOvggjKtCagMfxvcCzAA", name: "سكاي نيوز عربية", city: "أبوظبي — الإمارات", lat: 24.4539, lng: 54.3773 },
  { cid: "UCelk6aHijZq-GJBBB9YpReA", name: "بي بي سي نيوز عربي", city: "لندن — بريطانيا", lat: 51.5180, lng: -0.1430 },
  { cid: "UC7nv41HpN5wqwjC2EQykymQ", name: "الجزيرة نت", city: "الدوحة — قطر", lat: 25.2500, lng: 51.5600, hls: "https://live-hls-apps-aja-fa.getaj.net/AJA/index.m3u8" },
  { cid: "UCahpxixMCwoANAftn6IxkTg", name: "العربية", city: "الرياض — السعودية", lat: 24.7136, lng: 46.6753 },  // Batch 72: HQ Riyadh (was wrongly Dubai)
  { cid: "UCknLrEdhRCp1aegoMqRaCZg", name: "DW News", city: "بون — ألمانيا", lat: 50.7374, lng: 7.0982 },
  { cid: "UCCCPCZNChQdGa9EkATeye4g", name: "France 24", city: "باريس — فرنسا", lat: 48.8260, lng: 2.2790 },
  { cid: "UCCv1Pd24oPErw5S7zJWltnQ", name: "الجزيرة مباشر", city: "الدوحة — قطر", lat: 25.3000, lng: 51.6000, hls: "https://live-hls-apps-ajm-fa.getaj.net/AJM/index.m3u8" },
  { cid: "UCrj5BGAhtWxDfqbza9T9hqA", name: "الحدث", city: "الرياض — السعودية", lat: 24.6900, lng: 46.7200 },  // Batch 72: HQ Riyadh (was wrongly Dubai)
  { cid: "UCRJUVYt9gjg8MnlGacySUdg", name: "الشرق للأخبار", city: "الرياض — السعودية", lat: 24.7000, lng: 46.6800 },  // Batch 72: HQ Riyadh (was wrongly Dubai)
  { cid: "UC30ditU5JI16o5NbFsHde_Q", name: "DW عربية", city: "بون — ألمانيا", lat: 50.7000, lng: 7.0600 },
  { cid: "UCMzjDiWXZgo3iwSxEn6by4A", name: "سي إن بي سي عربية", city: "دبي — الإمارات", lat: 25.1600, lng: 55.2200 },
  { cid: "UCupvZG-5ko_eiXAupbDfxWw", name: "CNN", city: "أتلانتا — أمريكا", lat: 33.7490, lng: -84.3880 },
  { cid: "UC16niRr50-MSBwiO3YDb3RA", name: "BBC News", city: "لندن — بريطانيا", lat: 51.5000, lng: -0.1200 },
  { cid: "UCQXHTFnQYFTqN0MqmNh9EIA", name: "BBC World Service", city: "لندن — بريطانيا", lat: 51.5300, lng: -0.1600 },
  { cid: "UCkFclpi8U9VJjfxLYoms7Aw", name: "Sky News", city: "لندن — بريطانيا", lat: 51.5100, lng: -0.1300 },
  { cid: "UCTrQ7HXWRRxr7OsOtodr2_w", name: "Channel 4 News", city: "لندن — بريطانيا", lat: 51.5050, lng: -0.1000 },
  { cid: "UCFQgi22Ht00CpaOQLtvZx2A", name: "ITV News", city: "لندن — بريطانيا", lat: 51.5250, lng: -0.0900 },
  { cid: "UCR0fZh5SBxxMNYdg0VzRFkg", name: "Middle East Eye", city: "لندن — بريطانيا", lat: 51.4950, lng: -0.1500 },
  { cid: "UCSrZ3UV4jOidv8ppoVuvW9Q", name: "euronews", city: "ليون — فرنسا", lat: 45.7643, lng: 4.8357 },
  { cid: "UC-SJ6nODDmufqBzPBwCvYvQ", name: "CBS News", city: "نيويورك — أمريكا", lat: 40.7580, lng: -73.9855 },
  { cid: "UChDKyKQ59fYz3JO2fl0Z6sg", name: "NBC News", city: "نيويورك — أمريكا", lat: 40.7600, lng: -73.9800 },
  { cid: "UCBi2mrWuNuyYy4gbM6fU18Q", name: "ABC News", city: "نيويورك — أمريكا", lat: 40.7550, lng: -73.9900 },
  { cid: "UCqlYzSgsh5jdtWYfVIBoTDw", name: "Fox News", city: "نيويورك — أمريكا", lat: 40.7620, lng: -73.9750 },
  { cid: "UCH5_L3ytGbBziX0CLuYdQ1Q", name: "CNBC", city: "نيويورك — أمريكا", lat: 40.7500, lng: -73.9950 },
  { cid: "UCCGAgYBFjY4GnsyAFJ8JSxw", name: "PBS NewsHour", city: "واشنطن — أمريكا", lat: 38.8951, lng: -77.0364 },
  { cid: "UCnyCrv8b7bu0oWFXGyHaPzg", name: "TRT World", city: "إسطنبول — تركيا", lat: 41.0082, lng: 28.9784 },
  { cid: "UCWEIPvoxRwn6llPOIn555rQ", name: "WION", city: "نيودلهي — الهند", lat: 28.6139, lng: 77.2090 },
  { cid: "UC6RJ7-PaXg6TIH2BzZfTV7w", name: "Times Now", city: "مومباي — الهند", lat: 19.0760, lng: 72.8777 },
  { cid: "UCZFMm1mMw0F81Z37aaEzTUA", name: "NDTV", city: "نيودلهي — الهند", lat: 28.6000, lng: 77.2200 },
  { cid: "UCYPvAwZP8pZhSMW8qs7cVCw", name: "India Today", city: "نوي‌دا — الهند", lat: 28.5700, lng: 77.3200 },  // Batch 72: this cid is India Today (Noida)
  { cid: "UCd94YCD7yp6d-YZSRYWyeFA", name: "CGTN", city: "بكين — الصين", lat: 39.9042, lng: 116.4074 },
  { cid: "UCSPEjw8F2nQDtmUKPFNF7_A", name: "NHK WORLD-JAPAN", city: "طوكيو — اليابان", lat: 35.6762, lng: 139.6503 },
  { cid: "UC83jt4dlz1Gjl58fzQrrKZg", name: "CNA", city: "سنغافورة", lat: 1.3521, lng: 103.8198 },
  { cid: "UCi97xPhaYMe9HAzLCh8CC9g", name: "القاهرة الإخبارية", city: "القاهرة — مصر", lat: 30.0444, lng: 31.2357 },
  { cid: "UCB6sc84dcg6VQGB_d89sx2g", name: "سي بي سي مصر", city: "القاهرة — مصر", lat: 30.0620, lng: 31.2490 },
  { cid: "UC9_XmAwE5szLHF76FjMylaw", name: "إم تي في لبنان", city: "بيروت — لبنان", lat: 33.8938, lng: 35.5016 },
  { cid: "UC7raIdFUzRZDaMPOpMZ_2PA", name: "الجديد", city: "بيروت — لبنان", lat: 33.8890, lng: 35.4920 },
  { cid: "UCyscVWiJELkATSuU-RF2NLg", name: "الحرة", city: "واشنطن — أمريكا", lat: 38.8977, lng: -77.0365 },
  { cid: "UC5GvVahlgulCyo4cshSmbcg", name: "TRT عربي", city: "إسطنبول — تركيا", lat: 41.0150, lng: 28.9900 },
  { cid: "UC5H45mcbuKR3aGRTpOO7Btg", name: "روسيا اليوم", city: "موسكو — روسيا", lat: 55.7558, lng: 37.6173 },
  { cid: "UC_vt34wimdCzdkrzVejwX9g", name: "جيو نيوز", city: "كراتشي — باكستان", lat: 24.8607, lng: 67.0011 },
  { cid: "UCJekW1Vj5fCVEGdye_mBN6Q", name: "سماء تي في", city: "كراتشي — باكستان", lat: 24.8700, lng: 67.0100 },
  { cid: "UCG7xCQTxgy93j6r49wl48rw", name: "دنيا نيوز", city: "لاهور — باكستان", lat: 31.5497, lng: 74.3433 },
  { cid: "UCRWFSbif-RFENbBrSiez1DA", name: "ABP News", city: "نوي‌دا — الهند", lat: 28.5750, lng: 77.3250 },
  { cid: "UCIvaYmXn910QMdemBG3v1pQ", name: "زي نيوز", city: "نوي‌دا — الهند", lat: 28.5780, lng: 77.3280 },
  { cid: "UCPP3etACgdUWvizcES1dJ8Q", name: "News18 India", city: "نوي‌دا — الهند", lat: 28.5650, lng: 77.3150 },
  { cid: "UCBgTP2LOFVPmq15W-RH-WXA", name: "TRT Haber", city: "أنقرة — تركيا", lat: 39.9334, lng: 32.8597 },
  { cid: "UCKQhfw-lzz0uKnE1fY1PsAA", name: "A Haber", city: "إسطنبول — تركيا", lat: 41.0200, lng: 29.0000 },
  { cid: "UCV6zcRug6Hqp1UX_FdyUeBg", name: "CNN TÜRK", city: "إسطنبول — تركيا", lat: 41.0250, lng: 28.9750 },
  { cid: "UC1_E8NeF5QHY2dtdLRBCCLA", name: "Africanews", city: "بوانت نوار — الكونغو", lat: -4.7790, lng: 11.8450 },
  { cid: "UChLtXXpo4Ge1ReTEboVvTDg", name: "Global News", city: "تورونتو — كندا", lat: 43.6532, lng: -79.3832 },
  { cid: "UCi7Zk9baY1tvdlgxIML8MXg", name: "CTV News", city: "تورونتو — كندا", lat: 43.6700, lng: -79.3950 },  // Batch 72: verified wave 2
];
const CHANNEL_GEOJSON: GeoJSON.FeatureCollection = {
  type: "FeatureCollection",
  features: CHANNEL_POINTS.map((c) => ({
    type: "Feature",
    geometry: { type: "Point", coordinates: [c.lng, c.lat] },
    properties: { cid: c.cid, name: c.name, city: c.city, hls: c.hls ?? "" },
  })),
};

function kindBadge(kind: string, t: ReturnType<typeof useI18n>["t"]) {
  if (kind === "event") return <Badge className="bg-amber-500/20 text-amber-300 border-amber-500/40" variant="outline">{t("ai_events")}</Badge>;
  if (kind === "social_post") return <Badge className="bg-violet-500/20 text-violet-300 border-violet-500/40" variant="outline">{t("nav_social")}</Badge>;
  if (kind === "camera") return <Badge className="bg-emerald-500/20 text-emerald-300 border-emerald-500/40" variant="outline">{t("cam_cameras")}</Badge>;
  if (kind === "satellite") return <Badge className="bg-sky-500/20 text-sky-300 border-sky-500/40" variant="outline"><Satellite className="me-1 h-3.5 w-3.5" />{t("sat_scene")}</Badge>;
  return <Badge className="bg-sky-500/20 text-sky-300 border-sky-500/40" variant="outline">{t("nav_news")}</Badge>;
}

export function IntelMap({ compact = false, overlayClassName = "" }: { compact?: boolean; overlayClassName?: string } = {}) {
  const { t, lang } = useI18n();
  const [view, setView] = useState<"map" | "list">("map");
  const [basemap, setBasemapState] = useState<BasemapKind>("dark");
  const basemapManualRef = useRef(false);
  // Batch 19: basemap is a STYLE swap (OFM dark vector <-> Esri raster).
  // styleEpoch bumps on every style.load so data effects rebuild sources.
  const [styleEpoch, setStyleEpoch] = useState(0);
  const styleEpochRef = useRef(0);
  const styleKindRef = useRef<"ofm" | "raster">("raster");
  const ofmFailedRef = useRef(false);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const rasterStyleRef = useRef<any>(null);
  const { resolvedTheme } = useTheme();
  const setBasemap = (k: BasemapKind) => { basemapManualRef.current = true; setBasemapState(k); };
  // Default basemap follows UI theme until the user picks one manually:
  // Batch 16: dark UI -> dark tactical basemap (never satellite by
  // default — satellite stays one click away in the basemap toggle).
  useEffect(() => {
    if (basemapManualRef.current || !resolvedTheme) return;
    setBasemapState(resolvedTheme === "light" ? "light" : "dark");
  }, [resolvedTheme]);
  const [timeRange, setTimeRange] = useState<"all" | "24h" | "7d">("all");
  const countriesDataRef = useRef<GeoJSON.FeatureCollection | null>(null);
  const [showNews, setShowNews] = useState(true);
  const [showEvents, setShowEvents] = useState(true);
  const [showSocial, setShowSocial] = useState(true);
  const [countryId, setCountryId] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [eventStatus, setEventStatus] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [selected, setSelected] = useState<MapPoint | null>(null);
  const [verifiedOnly, setVerifiedOnly] = useState(false);  // Batch 64: approx (country) points shown by default — true hid most news
  const [threatLevel, setThreatLevel] = useState("");
  const [clusterPoints, setClusterPoints] = useState<MapPoint[] | null>(null);
  const [connectorD, setConnectorD] = useState<string | null>(null);
  const [showCameras, setShowCameras] = useState(true);
  const [showChannels, setShowChannels] = useState(true);  // Batch 65: TV channel HQ points
  const [camVerif, setCamVerif] = useState<"all" | "verified" | "unverified">("all");
  const [camContentType, setCamContentType] = useState<"all" | "LIVE_STREAM" | "SNAPSHOT" | "METADATA_ONLY">("all");
  const [showSatellites, setShowSatellites] = useState(false);
  const [satVerif, setSatVerif] = useState<"all" | "verified" | "unverified" | "failed">("all");
  const [satAcquisitionType, setSatAcquisitionType] = useState<"all" | "live" | "near_real_time" | "recent" | "archive" | "metadata_only" | "unknown">("all");
  const [satAvailability, setSatAvailability] = useState<"all" | "available" | "offline" | "unavailable" | "unknown">("all");
  const [satVerification, setSatVerification] = useState<"all" | "verified" | "unverified" | "failed">("all");
  const [satProvider, setSatProvider] = useState<string | null>(null);
  const [satSatellite, setSatSatellite] = useState<string | null>(null);
  const [satSensor, setSatSensor] = useState<string | null>(null);
  const [satCollection, setSatCollection] = useState<string | null>(null);
  const [satMaxCloudCover, setSatMaxCloudCover] = useState<number | null>(null);
  const [satMinSpatialRes, setSatMinSpatialRes] = useState<number | null>(null);
  const [satMaxSpatialRes, setSatMaxSpatialRes] = useState<number | null>(null);
  const [debouncedBounds, setDebouncedBounds] = useState<{ west: number; south: number; east: number; north: number } | null>(null);
  const [satSelected, setSatSelected] = useState<SatelliteSceneItem | null>(null);
  // Batch 57: theme-added WS/live-fetch effects removed (subscribeMapLive/fetchFilter do not exist); points are derived from the queries below.
  const [satPage, setSatPage] = useState(1);
  const [satPages, setSatPages] = useState(1);
  const [satTimeline, setSatTimeline] = useState<SatelliteSceneItem[] | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const cardRef = useRef<HTMLDivElement | null>(null);

  const mapContainerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<maplibregl.Map | null>(null);
  const popupRef = useRef<maplibregl.Popup | null>(null);
  const [viewingCam, setViewingCam] = useState<CameraItem | null>(null);  // Batch 60: side live window
  const [camThumbs, setCamThumbs] = useState<{ cam: CameraItem; x: number; y: number }[]>([]);  // Batch 60: zoom>=13 previews
  const [chanThumbs, setChanThumbs] = useState<{ ch: (typeof CHANNEL_POINTS)[number]; x: number; y: number }[]>([]);
  const [newsErr, setNewsErr] = useState("");  // Batch 73: last layer-creation error (ensureAll), shown at HUD front
  const [mapErr, setMapErr] = useState("");  // Batch 74: last maplibre layer/expression rejection (fires error event, never throws)
  const [newsDebug, setNewsDebug] = useState("NEWS-DIAG …");  // Batch 71  // Batch 67: zoom>=11 channel mini-screens
  const camListRef = useRef<CameraItem[]>([]);  // Batch 60: latest cameras for map-move handler
  // Batch 67: channel click -> the SAME bottom side window as cameras,
  // playing the channel video (official HLS for AJ, YouTube live embed otherwise).
  const openChannelViewer = (ch: (typeof CHANNEL_POINTS)[number]) => {
    popupRef.current?.remove(); popupRef.current = null;
    setViewingCam({
      id: 900000 + CHANNEL_POINTS.indexOf(ch), name: ch.name,
      source_url: `https://www.youtube.com/channel/${ch.cid}/live`,
      stream_url: ch.hls ?? null, location_name: ch.city,
      latitude: ch.lat, longitude: ch.lng, content_type: "LIVE_STREAM",
      provider_camera_id: ch.cid, camera_type: "TV", status: "live", country_code: "",
      youtube_channel_id: ch.hls ? null : ch.cid,
    } as unknown as CameraItem);
  };
  const popupUrlsRef = useRef<Set<string>>(new Set());  // Batch 60: snapshot object URLs to revoke
  // Latest points/popup-builder for the once-registered map click handlers.
  // Handlers registered inside the per-data-change source recreation below
  // accumulated across generations: stale closures then won async races
  // (wrong cluster leaves, bogus expansion-zoom easeTo) — verified in-browser.
  const pointsRef = useRef<MapPoint[]>([]);
  const newsPointsRef = useRef<MapPoint[]>([]);
  const popupBuilderRef = useRef<((p: MapPoint) => HTMLDivElement) | null>(null);
  const deepLinkTriedRef = useRef<number>(0);

  const query = {
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
    country_id: countryId ? Number(countryId) : undefined,
    category_id: categoryId ? Number(categoryId) : undefined,
    source_id: sourceId ? Number(sourceId) : undefined,
    event_status: eventStatus || undefined,
    verified_only: verifiedOnly ? "true" : undefined,
    threat_level: threatLevel || undefined,
  };

  const overview = useQuery({ queryKey: ["map-overview", query], queryFn: () => api.getMapOverview(query), retry: 1, staleTime: 300_000 });  // Batch 67: heavy endpoint, cache it
  const meta = useQuery({ queryKey: ["meta"], queryFn: api.getMeta, retry: false });
  const newsQ = useQuery({
    queryKey: ["map-news", query, showNews],
    queryFn: () => api.getMapPoints("news", query),
    enabled: showNews, retry: 2, placeholderData: keepPreviousData,
  });
  const eventsQ = useQuery({
    queryKey: ["map-events", query, showEvents],
    queryFn: () => api.getMapPoints("events", query),
    enabled: showEvents, retry: 2, placeholderData: keepPreviousData,
  });
  const socialQ = useQuery({
    queryKey: ["map-social", query, showSocial],
    queryFn: () => api.getMapPoints("social", query),
    enabled: showSocial, retry: 2, placeholderData: keepPreviousData,
  });
  // Batch 67: news points derived client-side from the working /news list
  // (backend /map/news kept returning nothing on the free tier).
  const clientNewsQ = useQuery({
    queryKey: ["map-news-client"],
    queryFn: async () => {
      const [p1, p2] = await Promise.all([
        api.getNews({ page: 1, size: 100, sort: "date_desc" }),
        api.getNews({ page: 2, size: 100, sort: "date_desc" }),
      ]);
      return { items: [...(p1.items ?? []), ...(p2.items ?? [])], total: p1.total, page: 1, size: 200 };
    },
    enabled: showNews, retry: 2, staleTime: 120_000, placeholderData: keepPreviousData,
  });
  const unlocated = useInfiniteQuery({  // Batch 89: continuous scroll
    queryKey: ["map-unlocated"],
    queryFn: ({ pageParam = 1 }) => api.getMapUnlocated("all", pageParam, 20),
    initialPageParam: 1,
    getNextPageParam: (last) => (last.page * last.size < last.total ? last.page + 1 : undefined),  // Batch 89
    retry: false,
  });
  const unlocatedItems = useMemo(() => {  // Batch 89: appended pages, deduped
    const seen = new Map<string, NonNullable<typeof unlocated.data>["pages"][number]["items"][number]>();
    for (const p of unlocated.data?.pages ?? []) for (const it of p.items) { const k = String(`${it.kind}-${it.id}`); if (!seen.has(k)) seen.set(k, it); }
    return [...seen.values()];
  }, [unlocated.data]);

  const camerasQ = useQuery({
    queryKey: ["cameras", { active_only: true }],
    queryFn: () => api.getCameras({ page: 1, size: 100, enabled_only: true }),
    retry: false,
  });
  // Batch 68: dynamic extra camera pages (2..N, cap 24 = 2400 points),
  // driven by the page-1 total so later imports (ARGUS, Digitraffic)
  // always reach the map instead of sitting beyond a fixed window.
  const camPages = Math.min(camerasQ.data?.meta?.pages ?? 1, 24);
  const extraCamQs = useQueries({
    queries: Array.from({ length: Math.max(0, camPages - 1) }, (_, i) => ({
      queryKey: ["cameras", `map-p${i + 2}`],
      queryFn: () => api.getCameras({ page: i + 2, size: 100, enabled_only: true }),
      retry: false,
    })),
  });
  const cameraSourcesQ = useQuery({
    queryKey: ["cameras-sources"],
    queryFn: () => api.getCameraSources({ active_only: true }),
    retry: false,
  });

  const satProvidersQ = useQuery({
    queryKey: ["satellites-providers"],
    queryFn: api.getSatelliteProviders,
    retry: false,
  });

  // Satellite search query
  const satQuery: SatelliteSearchQuery = {
    bbox: debouncedBounds && showSatellites ? debouncedBounds : undefined,
    datetime_from: dateFrom || undefined,
    datetime_to: dateTo || undefined,
    provider_id: satProvider || undefined,
    satellite: satSatellite || undefined,
    sensor: satSensor || undefined,
    collection: satCollection || undefined,
    max_cloud_cover: satMaxCloudCover ?? undefined,
    min_spatial_resolution: satMinSpatialRes ?? undefined,
    max_spatial_resolution: satMaxSpatialRes ?? undefined,
    acquisition_type: satAcquisitionType !== "all" ? satAcquisitionType : undefined,
    availability_status: satAvailability !== "all" ? satAvailability : undefined,
    verification_status: satVerification !== "all" ? satVerification : undefined,
    page: satPage,
    size: 200,
  };

  const satQ = useQuery({
    queryKey: ["satellites-search", satQuery, showSatellites],
    queryFn: () => api.searchSatellites(satQuery),
    enabled: showSatellites,
    retry: false,
  });

  // Keep selected scene in sync when results refresh
  useEffect(() => {
    if (satQ.data) {
      setSatPages(Math.max(1, Math.ceil(satQ.data.total / 200)));
      const withTime = satQ.data.items.filter((s) => s.acquisition_time);
      if (withTime.length > 0) {
        const sorted = [...withTime].sort((a, b) =>
          new Date(b.acquisition_time!).getTime() - new Date(a.acquisition_time!).getTime()
        );
        setSatTimeline(sorted);
      } else {
        setSatTimeline(null);
      }
    }
  }, [satQ.data]);

  // Camera data derivation
  function camValid(c: CameraItem): boolean {
    if (c.latitude === null || c.longitude === null) return false;
    if (!Number.isFinite(c.latitude) || !Number.isFinite(c.longitude)) return false;
    if (c.latitude < -90 || c.latitude > 90 || c.longitude < -180 || c.longitude > 180) return false;
    if (camVerif === "verified" && c.verification_status !== "verified") return false;
    if (camVerif === "unverified" && c.verification_status === "verified") return false;
    if (camContentType !== "all" && c.content_type !== camContentType) return false;
    return true;
  }
  const camList: CameraItem[] = Array.from(new Map([...(camerasQ.data?.items ?? []), ...extraCamQs.flatMap((q) => q.data?.items ?? [])].map((c) => [c.id, c])).values());
  const camSources: CameraSourceItem[] = cameraSourcesQ.data ?? [];
  const sourceNameById = new Map(camSources.map((s) => [s.id, s.name]));
  const camPoints: MapPoint[] = camList.filter(camValid).map((c) => ({
    id: c.id,
    kind: "camera",
    title: c.name,
    url: c.source_url ?? c.metadata_url,
    time: c.last_seen_at,
    latitude: c.latitude as number,
    longitude: c.longitude as number,
    precision: c.location_name ? "site" : "provider",
    coordinate_source: "camera-provider",
    verification_status: c.verification_status ?? "unverified",
    approx: false,
    city: c.location_name,
    place_name: c.location_name,
    description: c.description ?? undefined,
    content_type: c.content_type,
    camera_type: c.camera_type,
    status: c.status,
    stream_url: c.stream_url,  // Batch 60: live HLS for popup viewer
    provider_camera_id: c.provider_camera_id,
    source_id: c.source_id,
    source_name: sourceNameById.get(c.source_id) ?? undefined,
  } as MapPoint));
  camListRef.current = camList;  // Batch 60
  // Batch 60: floating video previews pinned above nearby cameras at deep zoom.
  function updateCamThumbs() {
    const map = mapRef.current;
    if (!map) return;
    if (map.getZoom() < 13) {
      setCamThumbs((prev) => (prev.length ? [] : prev));
      return;
    }
    const b = map.getBounds();
    const c = map.getCenter();
    const inView = camListRef.current
      .filter((cc) => cc.latitude != null && cc.longitude != null && cc.longitude >= b.getWest() && cc.longitude <= b.getEast() && cc.latitude >= b.getSouth() && cc.latitude <= b.getNorth())
      .sort((a2, b2) => ((a2.longitude! - c.lng) ** 2 + (a2.latitude! - c.lat) ** 2) - ((b2.longitude! - c.lng) ** 2 + (b2.latitude! - c.lat) ** 2));
    setCamThumbs(inView.slice(0, 6).map((cc) => {
      const pt = map.project([cc.longitude as number, cc.latitude as number]);
      return { cam: cc, x: pt.x, y: pt.y };
    }));
  }

  // Batch 67: floating channel mini-screens pinned above HQ points when
  // zoomed in — same motion as the camera thumbs (follows pan/zoom).
  function updateChanThumbs() {
    const map = mapRef.current;
    if (!map) return;
    if (map.getZoom() < 11) {
      setChanThumbs((prev) => (prev.length ? [] : prev));
      return;
    }
    const b = map.getBounds();
    const inView = CHANNEL_POINTS.filter((c) => c.lng >= b.getWest() && c.lng <= b.getEast() && c.lat >= b.getSouth() && c.lat <= b.getNorth());
    setChanThumbs(inView.map((ch) => {
      const pt = map.project([ch.lng, ch.lat]);
      return { ch, x: pt.x, y: pt.y };
    }));
  }

  // Batch 61: keep canvas sized across fullscreen toggles.
  useEffect(() => {
    const onFs = () => mapRef.current?.resize();
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);

  // Batch 50: Use live-updated points state
  // The points state is now updated via WebSocket subscription and initial fetch,
  // Batch 50: Live-updated points from WebSocket subscription and initial fetch
  // Batch 67: headline-geo news points (city named in the article's own
  // title/summary) from the working /news list — merged with backend points.
  const clientNewsPoints: MapPoint[] = (clientNewsQ.data?.items ?? []).flatMap((a) => {
    const titleText = `${a.title_ar || ""} ${a.title}`;  // Batch 75: headline geography first
    const restText = `${a.summary_ar || ""} ${a.summary ?? ""}`;
    const base = {
      id: a.id, kind: "news", title: a.title, title_ar: a.title_ar, url: a.url,
      time: a.published_at, verification_status: a.verification_status ?? "unknown",
      source_name: a.source?.name ?? null, is_breaking: a.is_breaking,
      threat_level: a.threat_level ?? "", threat_score: a.threat_score,
    };
    const city = matchCityInText(titleText) ?? matchCityInText(restText);  // Batch 75
    if (city && Number.isFinite(city.lat) && Number.isFinite(city.lng)) {
      return [{ ...base, latitude: city.lat, longitude: city.lng, precision: "city", coordinate_source: "headline-gazetteer", approx: false, city: city.ar, place_name: `${city.ar} (${city.en})` } as unknown as MapPoint];
    }
    const country = matchCountryInText(titleText);  // Batch 76: no summary-country fallback (name-drops are usually actors/comparisons, not the story place)
    if (!country || !Number.isFinite(country.lat) || !Number.isFinite(country.lng)) return [];
    const h1 = ((a.id * 2654435761) % 1000) / 1000 - 0.5;
    const h2 = ((a.id * 40503 + 7) % 1000) / 1000 - 0.5;
    return [{ ...base, latitude: country.lat + h1 * 0.7, longitude: country.lng + h2 * 0.7, precision: "country-capital", coordinate_source: "headline-country-capital", approx: true, city: country.capAr, place_name: `${country.ar} — ${country.capAr}` } as unknown as MapPoint];
  });
  const _apiPointsRaw: MapPoint[] = [
    ...(showNews ? [...(newsQ.data?.points ?? []), ...clientNewsPoints] : []),
    ...(showEvents ? eventsQ.data?.points ?? [] : []),
    ...(showSocial ? socialQ.data?.points ?? [] : []),
    ...(showCameras ? camPoints : []),
  ];
  const _apiPoints: MapPoint[] = Array.from(new Map(_apiPointsRaw.map((p) => [`${p.kind}:${p.id}`, p])).values());  // Batch 67: dedupe backend vs client news
  const _livePoints: MapPoint[] = _apiPoints; // Batch 57: derived from queries (theme WS state removed)

  // Merge live and API data: live items first, then unique API items
  const _mergedPoints: MapPoint[] = [..._livePoints, ..._apiPoints.filter(
    (apiPt) => !_livePoints.some((livePt) => livePt.id === apiPt.id)
  )];
  const newsPoints: MapPoint[] = showNews ? _apiPoints.filter((p) => p.kind === "news") : [];
  const points = _mergedPoints; // Batch 57: single derived points list

  // Anchored popup window shown at the clicked point itself (DOM built with
  // textContent only — DB titles can never inject markup).
  // Batch 76: military-HUD redesign — gunmetal body, threat edge bar,
  // classification strip, Arabic-first title with on-demand auto-translation
  // while the popup is open (stored translation reused when present).
  const buildPointPopup = (p: MapPoint): HTMLDivElement => {
    const threatColors: Record<string, string> = {
      CRITICAL: "#f87171", HIGH: "#fb923c", MEDIUM: "#facc15", LOW: "#34d399",
    };
    const tl = typeof p.threat_level === "string" ? p.threat_level : "";
    const threatCol = threatColors[tl] ?? "#2dd4bf";
    const tAr = (p as { title_ar?: string | null }).title_ar || "";

    const wrap = document.createElement("div");
    wrap.className = "abbad-popup-wrap space-y-2 p-3.5 text-start";
    wrap.dir = "auto";
    wrap.style.cssText = `position:relative;border-inline-start:3px solid ${threatCol};overflow:hidden;background:repeating-linear-gradient(0deg,rgba(255,255,255,.018) 0 1px,transparent 1px 3px),linear-gradient(165deg,rgba(20,38,58,.92),rgba(8,18,32,.96) 55%,rgba(10,22,38,.94))`;

    const strip = document.createElement("div");
    strip.style.cssText = "display:flex;align-items:center;justify-content:space-between;gap:8px;border-bottom:1px solid rgba(45,212,191,.22);padding-bottom:6px";
    const stripL = document.createElement("span");
    stripL.style.cssText = "font-family:ui-monospace,Menlo,monospace;font-size:8.5px;font-weight:700;letter-spacing:.16em;color:rgba(94,234,212,.8)";
    stripL.textContent = lang === "ar" ? "OSINT // مفتوح المصدر" : "OSINT // UNCLASSIFIED";
    strip.appendChild(stripL);
    const stripR = document.createElement("span");
    stripR.dir = "ltr";
    stripR.style.cssText = "font-family:ui-monospace,Menlo,monospace;font-size:8.5px;font-weight:700;letter-spacing:.14em;color:rgba(56,189,248,.75);text-align:end";
    stripR.textContent = tl ? `${tl}${typeof p.threat_score === "number" && p.threat_score >= 0 ? ` · ${p.threat_score}` : ""}` : (p.kind || "").toUpperCase();
    strip.appendChild(stripR);
    wrap.appendChild(strip);

    const head = document.createElement("div");
    head.className = "flex flex-wrap items-center gap-1.5";
    const kind = document.createElement("span");
    kind.style.cssText = "font-size:10px;font-weight:800;padding:2px 8px;border-radius:3px;border:1px solid rgba(45,212,191,.55);color:#5eead4;background:rgba(45,212,191,.08)";
    kind.textContent = p.kind === "event" ? t("ai_events") : p.kind === "social_post" ? t("nav_social") : p.kind === "camera" ? t("cam_cameras") : t("nav_news");
    head.appendChild(kind);
    if (tl) {
      const badge = document.createElement("span");
      badge.style.cssText = `font-size:10px;font-weight:800;padding:2px 8px;border-radius:3px;color:#0b1220;background:${threatCol}`;
      badge.textContent = tl;
      head.appendChild(badge);
    }
    if (p.kind !== "camera") {
      const prec = document.createElement("span");
      const pcol = p.approx ? "#fbbf24" : "#34d399";
      prec.style.cssText = `font-size:10px;font-weight:700;padding:2px 8px;border-radius:3px;border:1px solid ${pcol}66;color:${pcol};background:${pcol}14`;
      prec.textContent = p.approx ? t("map_approx") : t("map_verifiedCity");
      head.appendChild(prec);
    }
    wrap.appendChild(head);

    const h = document.createElement("h4");
    h.style.cssText = "font-size:14.5px;font-weight:800;line-height:1.5;color:#f0f7ff";
    h.textContent = tAr || p.title;  // Batch 62: Arabic title first
    wrap.appendChild(h);
    const origLine = document.createElement("p");
    origLine.style.cssText = "font-size:11px;line-height:1.45;color:rgba(165,199,230,.72);display:none";
    origLine.textContent = p.title;
    wrap.appendChild(origLine);
    if (tAr && tAr !== p.title) origLine.style.display = "";
    if (lang === "ar" && !tAr && (p.kind === "news" || (p as { article_id?: number | null }).article_id)) {  // Batch 90: events translate via linked article too
      const trState = document.createElement("span");
      trState.className = "animate-pulse";
      trState.style.cssText = "display:inline-block;font-family:ui-monospace,Menlo,monospace;font-size:9.5px;font-weight:700;letter-spacing:.08em;color:#5eead4";
      trState.textContent = "جارٍ ترجمة العنوان…";
      wrap.appendChild(trState);
      void (async () => {
        try {
          let tr: string | null = null;
          const aid = (p as { article_id?: number | null }).article_id ?? p.id;  // Batch 90
          const ex = await api.getTranslation(aid, "ar");
          if (ex.available && ex.translated_title) tr = ex.translated_title;
          if (!tr) {
            await api.translateArticle(aid, "ar").catch(() => undefined);
            for (let i = 0; i < 15 && !tr; i++) {
              await new Promise((r) => setTimeout(r, 2000));
              const g = await api.getTranslation(aid, "ar");
              if (g.available && g.translated_title) tr = g.translated_title;
            }
          }
          if (tr && wrap.isConnected) {
            h.textContent = tr;
            if (tr !== p.title) origLine.style.display = "";
          }
        } catch { /* keep the original title */ }
        finally { trState.remove(); }
      })();
    }

    const div = document.createElement("div");
    div.style.cssText = "height:1px;background:linear-gradient(90deg,transparent,rgba(45,212,191,.5),transparent)";
    wrap.appendChild(div);

    const metaRow = document.createElement("div");
    metaRow.className = "flex flex-wrap items-center gap-1.5";
    if (p.source_name) {
      const sc = document.createElement("span");
      sc.style.cssText = "font-size:10px;font-weight:700;padding:2px 8px;border-radius:3px;border:1px solid rgba(125,211,252,.35);color:#7dd3fc;background:rgba(56,189,248,.08)";
      sc.textContent = p.source_name;
      metaRow.appendChild(sc);
    }
    if (p.time) {
      const tm = document.createElement("span");
      tm.style.cssText = "font-size:10.5px;color:rgba(180,205,230,.85)";
      tm.textContent = formatDate(p.time, lang);
      metaRow.appendChild(tm);
    }
    const coords = document.createElement("span");
    coords.dir = "ltr";
    coords.style.cssText = "margin-inline-start:auto;font-family:ui-monospace,Menlo,monospace;font-size:10px;font-weight:700;color:#5eead4;border:1px solid rgba(45,212,191,.4);background:rgba(45,212,191,.07);padding:2px 7px;border-radius:3px;white-space:nowrap";
    coords.textContent = `${Math.abs(p.latitude).toFixed(4)}° ${p.latitude >= 0 ? "N" : "S"} · ${Math.abs(p.longitude).toFixed(4)}° ${p.longitude >= 0 ? "E" : "W"}`;
    metaRow.appendChild(coords);
    wrap.appendChild(metaRow);

    const note = document.createElement("p");
    note.style.cssText = "font-size:10px;line-height:1.5;color:rgba(160,190,220,.78)";
    note.textContent = p.kind === "camera"
      ? `${t("map_provenance")}: ${p.coordinate_source}`
      : p.approx ? t("map_countryNote") : t("map_cityNote");
    wrap.appendChild(note);

    if (p.kind === "camera") {
      // Batch 60: snapshot preview + live-view button inside the point window.
      const stream = (p as { stream_url?: string | null }).stream_url ?? null;
      const box = document.createElement("div");
      box.style.cssText = "position:relative;width:100%;aspect-ratio:16/9;margin-top:6px;background:#0a1622;border:1px solid rgba(45,212,191,.5);overflow:hidden;border-radius:8px";
      const img = document.createElement("img");
      img.alt = "";
      img.onerror = () => { box.style.display = "none"; };  // Batch 61: no snapshot -> no empty box
      img.style.cssText = "position:absolute;inset:0;width:100%;height:100%;object-fit:cover";
      box.appendChild(img);
      api.getCameraSnapshot(p.id).then((blob) => {
        const u = URL.createObjectURL(blob);
        popupUrlsRef.current.add(u);
        img.alt = p.title;
        img.src = u;
      }).catch(() => { box.style.display = "none"; });
      setTimeout(() => { if (!img.complete || img.naturalWidth === 0) box.style.display = "none"; }, 6000);  // Batch 63
      wrap.appendChild(box);
      const liveBtn = document.createElement("button");
      liveBtn.type = "button";
      liveBtn.textContent = stream ? "▶ بث مباشر — مشاهدة حية" : "مشاهدة الكاميرا";
      liveBtn.style.cssText = "width:100%;margin-top:6px;padding:7px 10px;font-size:12px;font-weight:800;color:#06202b;background:linear-gradient(90deg,#22d3ee,#2dd4bf);border:none;border-radius:8px;cursor:pointer;box-shadow:0 4px 14px rgba(45,212,191,.25)";
      liveBtn.addEventListener("click", () => setViewingCam({
        id: p.id, name: p.title, source_url: p.url, stream_url: stream, location_name: p.city ?? null,
      } as CameraItem));
      wrap.appendChild(liveBtn);
    }

    const links = document.createElement("div");
    links.className = "flex flex-wrap items-center gap-2 pt-0.5";
    if (p.kind === "news") {
      const a = document.createElement("a");
      a.href = `/news/${p.id}`;
      a.style.cssText = "display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:800;color:#04222b;background:linear-gradient(90deg,#2dd4bf,#22d3ee);padding:6px 12px;border-radius:6px;text-decoration:none;box-shadow:0 4px 14px rgba(45,212,191,.25)";
      a.textContent = t("map_openArticle");
      links.appendChild(a);
    }
    if (p.url) {
      const a = document.createElement("a");
      a.href = p.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.style.cssText = "display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:700;color:#5eead4;border:1px solid rgba(45,212,191,.45);padding:6px 12px;border-radius:6px;text-decoration:none;background:rgba(45,212,191,.06)";
      a.textContent = `${t("originalLink")} ↗`;
      links.appendChild(a);
    }
    if (links.childNodes.length) wrap.appendChild(links);
    return wrap;
  };

  pointsRef.current = points;
  newsPointsRef.current = newsPoints;
  popupBuilderRef.current = buildPointPopup;

  // Satellite points for list view (bbox center only)
  const satPoints: MapPoint[] = showSatellites ? (satQ.data?.items ?? []).map((s) => {
    const center = bbToCenter(s.bounding_box);
    if (!center) return null;
    const item: MapPoint = {
      id: s.id,
      kind: "satellite",
      title: `${s.satellite_name ?? "SAT"} ${s.provider_scene_id ?? ""}`,
      url: s.source_url ?? s.metadata_url,
      time: s.acquisition_time,
      latitude: center.lat,
      longitude: center.lng,
      precision: "satellite-scene",
      coordinate_source: "satellite-provider",
      verification_status: s.verification_status ?? "unverified",
      approx: true,
      provider_id: s.provider_id,
      provider_scene_id: s.provider_scene_id,
      sensor_name: s.sensor_name,
      collection_id: s.collection_id,
      acquisition_type: s.acquisition_type,
      availability_status: s.availability_status,
      cloud_cover_percentage: s.cloud_cover_percentage,
      spatial_resolution_meters: s.spatial_resolution_meters,
    };
    return item;
  }).filter(Boolean) as MapPoint[] : [];

  // Deep-link ?article=<id> from news cards
  useEffect(() => {
    if (typeof window === "undefined") return;
    const aid = Number(new URLSearchParams(window.location.search).get("article"));
    if (!Number.isFinite(aid) || aid <= 0) return;
    const found = points.find((pt) => pt.kind === "news" && pt.id === aid);
    if (found) {
      setView("map");
      setSelected(found);
      mapRef.current?.flyTo({ center: [found.longitude, found.latitude], zoom: 6, essential: true });
      return;
    }
    // Batch 9 fallback: the article may sit outside the current map
    // filters (unverified, another country...). Fetch it directly and
    // fly to its stored coordinates instead of silently doing nothing.
    if (deepLinkTriedRef.current === aid) return;
    deepLinkTriedRef.current = aid;
    let cancelled = false;
    api.getNewsDetail(aid)
      .then((detail) => {
        if (cancelled) return;
        const a = detail.article;
        const lat = a.location?.latitude;
        const lng = a.location?.longitude;
        if (lat === null || lat === undefined || lng === null || lng === undefined) return;
        const pt: MapPoint = {
          id: a.id,
          kind: "news",
          title: (lang === "ar" && a.title_ar ? a.title_ar : a.title) ?? "",
          url: a.url ?? null,
          time: a.published_at ?? null,
          latitude: lat,
          longitude: lng,
          precision: a.location?.precision ?? "provider",
          coordinate_source: a.location?.coordinate_source ?? "article-geo",
          verification_status: a.verification_status ?? "unverified",
          approx: (a.location?.precision ?? "") !== "site",
          country_id: a.country?.id ?? null,
          source_id: a.source?.id ?? null,
          source_name: a.source?.name ?? null,
          language: a.language ?? null,
          is_breaking: a.is_breaking,
          city: a.location?.city ?? null,
          place_name: a.location?.place_name ?? null,
          description: a.summary ?? null,
        };
        setView("map");
        setSelected(pt);
        mapRef.current?.flyTo({ center: [lng, lat], zoom: 7, essential: true });
      })
      .catch(() => { /* article has no stored geo: deep link is a no-op */ });
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points.map((pt) => pt.id).join(",")]);

  // Curved SVG connector: projected map point -> selected card edge
  useEffect(() => {
    const update = () => {
      const wrap = wrapRef.current, mapEl = mapContainerRef.current, card = cardRef.current;
      const map = mapRef.current;
      if (!wrap || !mapEl || !card || !map || !selected || view !== "map") { setConnectorD(null); return; }
      const pt = map.project([selected.longitude, selected.latitude]);
      const wr = wrap.getBoundingClientRect(), mr = mapEl.getBoundingClientRect(), cr = card.getBoundingClientRect();
      const x1 = mr.left - wr.left + pt.x, y1 = mr.top - wr.top + pt.y;
      const cardRightOfMap = cr.left >= mr.right - 4;
      const x2 = cardRightOfMap ? cr.left - wr.left : cr.right - wr.left;
      const y2 = cr.top - wr.top + cr.height / 2;
      const mx = (x1 + x2) / 2;
      setConnectorD(`M ${x1} ${y1} Q ${mx} ${y1 - 48} ${x2} ${y2}`);
    };
    update();
    const map = mapRef.current;
    if (map) { map.on("move", update); map.on("zoom", update); }
    window.addEventListener("resize", update);
    const raf = requestAnimationFrame(update);
    return () => {
      cancelAnimationFrame(raf);
      if (map) { map.off("move", update); map.off("zoom", update); }
      window.removeEventListener("resize", update);
    };
  }, [selected, view]);

  // Init map once
  const [mapError, setMapError] = useState<string | null>(null);

  useEffect(() => {
    if (!mapContainerRef.current || mapRef.current) return;
    // WebGL availability check — maplibre-gl requires WebGL; without it the
    // canvas stays black. Fall back to list view instead of showing black map.
    try {
      const canvas = document.createElement("canvas");
      const gl =
        canvas.getContext("webgl") || canvas.getContext("experimental-webgl");
      if (!gl) {
        setMapError("WebGL غير مدعوم في هذا المتصفح — يتم عرض القائمة بدلاً من الخريطة.");
        return;
      }
    } catch {
      setMapError("فشل تهيئة WebGL — يتم عرض القائمة بدلاً من الخريطة.");
      return;
    }
    try {
      const rasterStyle: maplibregl.StyleSpecification = {
        version: 8,
        glyphs: "https://fonts.openmaptiles.org/{fontstack}/{range}.pbf",
        sources: {
          satellite: {
            type: "raster",
            tiles: [SATELLITE_TILE_URL],
            tileSize: 256,
            attribution: "Esri World Imagery",
          },
          "sat-labels": {
            type: "raster",
            tiles: [SATELLITE_LABELS_URL],
            tileSize: 256,
            attribution: "Esri — World Boundaries and Places",
          },
          osm: {
            type: "raster",
            tiles: [TILE_URL],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
          light: {
            type: "raster",
            tiles: [LIGHT_TILE_URL],
            tileSize: 256,
            attribution: "© OpenStreetMap contributors",
          },
        },
        layers: [
          { id: "basemap-satellite", type: "raster", source: "satellite", layout: { visibility: "visible" } },
          { id: "basemap-sat-labels", type: "raster", source: "sat-labels", layout: { visibility: "visible" } },
          { id: "basemap-dark", type: "raster", source: "osm", layout: { visibility: "none" } },
          { id: "basemap-light", type: "raster", source: "light", layout: { visibility: "none" } },
        ],
      };
      rasterStyleRef.current = rasterStyle;
      styleKindRef.current = ofmFailedRef.current ? "raster" : "ofm";
      const map = new maplibregl.Map({
        container: mapContainerRef.current,
        style: styleKindRef.current === "ofm" ? OFM_DARK_STYLE : rasterStyle,
        center: compact ? [42, 27] : [35, 32],  // Batch 63: Arabia/Africa framing
        zoom: compact ? 4 : 3,
        minZoom: 2,  // Batch 64: no triple-world wrap at zoom 0-1
        renderWorldCopies: false,  // Batch 64
      });
    map.addControl(new maplibregl.NavigationControl(), "bottom-right");
    map.on("style.load", () => {
      styleEpochRef.current += 1;
      setStyleEpoch(styleEpochRef.current);
    });
    map.on("error", (e) => {
      const msg = ((e as { error?: Error }).error?.message ?? "").toLowerCase();
      if (styleKindRef.current === "ofm" && !ofmFailedRef.current &&
          (msg.includes("style") || msg.includes("sprite") || msg.includes("openfreemap"))) {
        fallbackToRaster(map);
      }
    });
    // Click handlers registered ONCE here (not in the source-sync effect):
    // delegated listeners survive layer/source recreation under the same
    // layer ids, and refs keep them reading current data.
    map.on("click", "clusters", (e) => {
      if (!map.getLayer("clusters")) return;  // Batch 64: source is unclustered now
      const features = map.queryRenderedFeatures(e.point, { layers: ["clusters"] });
      const clusterId = features[0]?.properties?.cluster_id;
      const source = map.getSource("points") as maplibregl.GeoJSONSource | undefined;
      if (clusterId === undefined || !source?.getClusterExpansionZoom || !source?.getClusterLeaves) return;
      const center = (features[0].geometry as GeoJSON.Point).coordinates as [number, number];
      source.getClusterLeaves(Number(clusterId), 100, 0).then((leaves) => {
        const ids = new Set(leaves.map((lf) => {
          const pr = lf.properties as { id?: number; kind?: string } | undefined;
          return pr?.id !== undefined ? `${pr.kind}:${pr.id}` : "";
        }));
        setClusterPoints(pointsRef.current.filter((pt) => ids.has(`${pt.kind}:${pt.id}`)));
      }).catch(() => undefined);
      source.getClusterExpansionZoom(Number(clusterId)).then((zoom) => {
        if (typeof zoom === "number" && Number.isFinite(zoom)) map.easeTo({ center, zoom: Math.min(zoom, 16) });
      }).catch(() => undefined);
    });
    map.on("click", ["points-news-direct", "points-news", "points-news-low", "points-news-medium", "points-news-high", "points-news-critical", "points-news-breaking", "points-event", "points-social", "points-camera", "points-camera-verified"], (e) => {  // Batch 74: band layers
      const f = e.features?.[0];
      if (!f) return;
      const props = f.properties as { id: number; kind: string };
      const found = pointsRef.current.find((p) => p.id === Number(props.id) && p.kind === props.kind);
      if (!found) return;
      if (props.kind === "camera") {  // Batch 64: side viewer, never a random-position popup
        popupRef.current?.remove(); popupRef.current = null;  // Batch 66: never two windows at once
        const full = camListRef.current.find((c) => c.id === Number(props.id));
        setViewingCam(full ?? ({ id: found.id, name: found.title, source_url: found.url, stream_url: (found as { stream_url?: string | null }).stream_url ?? null, location_name: found.city ?? null } as CameraItem));
        setSelected(null);
        return;
      }
      setSelected(found);
      setSatSelected(null);
    });
    // Batch 67: channel point click -> bottom side window playing the channel
    map.on("click", "points-channel", (e) => {
      const f = e.features?.[0];
      if (!f) return;
      const pr = f.properties as { cid: string };
      const ch = CHANNEL_POINTS.find((c) => c.cid === pr.cid);
      if (ch) openChannelViewer(ch);
    });
    map.on("mouseenter", "points-channel", () => { map.getCanvas().style.cursor = "pointer"; });
    map.on("mouseleave", "points-channel", () => { map.getCanvas().style.cursor = ""; });
    mapRef.current = map;
    map.on("moveend", updateCamThumbs);  // Batch 60: refresh floating previews
    map.on("moveend", updateChanThumbs);  // Batch 67
    map.on("zoomend", updateChanThumbs);  // Batch 67
    (window as unknown as { __intelMap?: maplibregl.Map }).__intelMap = map;
    let boundsTimeout: ReturnType<typeof setTimeout> | null = null;
    const captureBounds = () => {
      const b = map.getBounds();
      if (boundsTimeout) clearTimeout(boundsTimeout);
      boundsTimeout = setTimeout(() => {
        setDebouncedBounds({
          west: Math.max(-180, b.getWest()),
          south: Math.max(-90, b.getSouth()),
          east: Math.min(180, b.getEast()),
          north: Math.min(90, b.getNorth()),
        });
      }, 600);
    };
    map.on("load", captureBounds);
    map.on("moveend", captureBounds);
    map.on("zoomend", captureBounds);
    return () => { map.remove(); mapRef.current = null; };
  } catch (err) {
    setMapError(err instanceof Error ? err.message : "فشل تحميل الخريطة");
  }
}, []);

  // Batch 19: if the OpenFreeMap dark style ever fails to load, drop
  // permanently to the Esri raster style (dark kind = Esri Dark Gray).
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  function fallbackToRaster(mapOverride?: any) {
    const map = mapOverride ?? mapRef.current;
    if (!map || ofmFailedRef.current || !rasterStyleRef.current) return;
    ofmFailedRef.current = true;
    styleKindRef.current = "raster";
    map.setStyle(rasterStyleRef.current);
  }

  // Basemap (satellite | dark | light): dark swaps to the OFM vector
  // style; satellite/light use the raster style with layer visibility.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const applyRaster = () => {
      const vis = (id: string, v: "visible" | "none") => {
        if (map.getLayer(id)) map.setLayoutProperty(id, "visibility", v);
      };
      vis("basemap-satellite", basemap === "satellite" ? "visible" : "none");
      vis("basemap-sat-labels", basemap === "satellite" ? "visible" : "none");
      vis("basemap-dark", basemap === "dark" ? "visible" : "none");
      vis("basemap-light", basemap === "light" ? "visible" : "none");
    };
    if (basemap === "dark" && !ofmFailedRef.current) {
      const justSwitched = styleKindRef.current !== "ofm";
      if (justSwitched) {
        styleKindRef.current = "ofm";
        map.setStyle(OFM_DARK_STYLE);
      }
      if (justSwitched || styleEpochRef.current === 0) {
        // Boot watchdog: style never loads -> Esri fallback (once).
        const epochAtBoot = styleEpochRef.current;
        const t = setTimeout(() => {
          if (styleKindRef.current === "ofm" && styleEpochRef.current === epochAtBoot) {
            fallbackToRaster(map);
          }
        }, 9000);
        return () => clearTimeout(t);
      }
      return;
    }
    if (styleKindRef.current !== "raster" && rasterStyleRef.current) {
      styleKindRef.current = "raster";
      map.setStyle(rasterStyleRef.current);
      return; // style.load bumps the epoch; this effect re-runs and applies visibility
    }
    if (map.isStyleLoaded()) applyRaster();
    else map.once("load", applyRaster);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [basemap, styleEpoch]);

  // Open the anchored popup for ANY selection path (map click, cluster
  // panel, list, ?article= deep link) — not only direct map clicks. Needed
  // because many points share identical city-centre coordinates and can
  // never be clicked individually on the map (they stay one cluster).
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (selected && selected.kind === "camera") {  // Batch 64: cameras always open the side viewer
      popupRef.current?.remove(); popupRef.current = null;  // Batch 66
      const full = camListRef.current.find((c) => c.id === selected.id);
      setViewingCam(full ?? ({ id: selected.id, name: selected.title, source_url: selected.url, stream_url: (selected as { stream_url?: string | null }).stream_url ?? null, location_name: selected.city ?? null } as CameraItem));
      setSelected(null);
      return;
    }
    if (!selected || view !== "map") {
      popupRef.current?.remove();
      popupRef.current = null;
      popupUrlsRef.current.forEach((u) => URL.revokeObjectURL(u));  // Batch 60
      popupUrlsRef.current.clear();
      return;
    }
    const open = () => {
      popupRef.current?.remove();
      const popup = new maplibregl.Popup({ closeButton: true, closeOnClick: false, maxWidth: "360px", offset: 16 })  // Batch 76
        .setLngLat([selected.longitude, selected.latitude])
        .setDOMContent(buildPointPopup(selected))
        .addTo(map);
      popupRef.current = popup;
      popup.on("close", () => {
        if (popupRef.current === popup) popupRef.current = null;
      });
    };
    if (map.isStyleLoaded()) open();
    else map.once("load", open);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected, view]);

  // Batch 64: ONE unclustered source per style + setData updates.
  // Recreating a clustered source on every data change made points
  // flicker/vanish, and giant cluster bubbles at world zoom hid every
  // individual point (map looked empty). Unclustered dots + setData =
  // persistent dense points, OSIRIS-style.
  const pointsToGeoJSON = (): GeoJSON.FeatureCollection => {
    const _seen = new Set<string>();  // Batch 73: news guaranteed in the MAIN source too (deduped)
    const _all: MapPoint[] = [];
    for (const p of [...points, ...newsPointsRef.current]) {
      const k = `${p.kind}:${p.id}`;
      if (_seen.has(k)) continue;
      _seen.add(k);
      _all.push(p);
    }
    return {
      type: "FeatureCollection",
      features: _all.filter((p) => typeof p.latitude === "number" && typeof p.longitude === "number" && Number.isFinite(p.latitude) && Number.isFinite(p.longitude) && Math.abs(p.latitude) <= 90 && Math.abs(p.longitude) <= 180).map((p) => ({  // Batch 71: sanitized
        type: "Feature",
        geometry: { type: "Point", coordinates: [p.longitude, p.latitude] },
        properties: {
          id: p.id, kind: p.kind, title: p.title, approx: p.approx ? "1" : "0",
          threat_level: typeof p.threat_level === "string" ? p.threat_level : "",
        title_ar: (p as { title_ar?: string | null }).title_ar ?? "",  // Batch 75: popup Arabic title
          threat_score: typeof p.threat_score === "number" ? p.threat_score : -1,
          is_breaking: p.is_breaking ? "1" : "0",
          verification_status: p.verification_status ?? "",
        },
      })),
    };
  };

  // Batch 68: dedicated news GeoJSON (own source + layer, exactly like
  // the channel layer that demonstrably renders) so news points no
  // longer depend on the main points-source lifecycle.
  const newsToGeoJSON = (list: MapPoint[]): GeoJSON.FeatureCollection => ({
    type: "FeatureCollection",
    features: list.filter((p) => typeof p.latitude === "number" && typeof p.longitude === "number" && Number.isFinite(p.latitude) && Number.isFinite(p.longitude) && Math.abs(p.latitude) <= 90 && Math.abs(p.longitude) <= 180).map((p) => ({  // Batch 71: sanitized
      type: "Feature",
      geometry: { type: "Point", coordinates: [p.longitude, p.latitude] },
      properties: {
        id: p.id, kind: p.kind, title: p.title, approx: p.approx ? "1" : "0",
        threat_level: typeof p.threat_level === "string" ? p.threat_level : "",
        title_ar: (p as { title_ar?: string | null }).title_ar ?? "",  // Batch 75: popup Arabic title
        threat_score: typeof p.threat_score === "number" ? p.threat_score : -1,
        is_breaking: p.is_breaking ? "1" : "0",
        verification_status: p.verification_status ?? "",
      },
    })),
  });

  // Batch 73: ONE idempotent creation path for every source+layer. Each item
  // is individually guarded and try/caught, so one failing addLayer can never
  // abort the rest (the silent failure behind LAY:NO), partial styles
  // self-heal on every styledata, and real errors surface at the HUD front.
  const ensureAll = (map: maplibregl.Map): boolean => {
    const errs: string[] = [];
    let created = false;
    const attempt = (fn: () => void) => {
      try { fn(); created = true; }
      catch (e) { errs.push(e instanceof Error ? e.message : String(e)); }
    };
    if (!map.getSource("points")) attempt(() => map.addSource("points", { type: "geojson", data: pointsToGeoJSON() }));
    if (!map.getSource("news-points")) attempt(() => map.addSource("news-points", { type: "geojson", data: newsToGeoJSON(newsPointsRef.current) }));
    if (!map.getLayer("points-news-direct")) attempt(() => map.addLayer({
      id: "points-news-direct", type: "circle", source: "news-points",
      paint: {
        "circle-color": "#22d3ee",
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 5.5, 12, 9.5],
        "circle-stroke-color": "#f8fafc", "circle-stroke-width": 1.8, "circle-opacity": 0.97,
      },
    }));  // Batch 74: constant paint — match/case expressions were silently rejected by addLayer (error event, no throw)
    if (!map.getLayer("points-news")) attempt(() => map.addLayer({
      id: "points-news", type: "circle", source: "points", filter: ["==", ["get", "kind"], "news"],
      paint: { "circle-color": "#22d3ee", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4.5, 12, 8], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.4, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-news-low")) attempt(() => map.addLayer({
      id: "points-news-low", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "news"], ["==", ["get", "threat_level"], "LOW"]],
      paint: { "circle-color": "#34d399", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4.5, 12, 8], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.4, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-news-medium")) attempt(() => map.addLayer({
      id: "points-news-medium", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "news"], ["==", ["get", "threat_level"], "MEDIUM"]],
      paint: { "circle-color": "#facc15", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4.5, 12, 8], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.4, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-news-high")) attempt(() => map.addLayer({
      id: "points-news-high", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "news"], ["==", ["get", "threat_level"], "HIGH"]],
      paint: { "circle-color": "#fb923c", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4.5, 12, 8], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.4, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-news-critical")) attempt(() => map.addLayer({
      id: "points-news-critical", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "news"], ["==", ["get", "threat_level"], "CRITICAL"]],
      paint: { "circle-color": "#f87171", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4.5, 12, 8], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.4, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-news-breaking")) attempt(() => map.addLayer({
      id: "points-news-breaking", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "news"], ["==", ["get", "is_breaking"], "1"]],
      paint: { "circle-color": "#22d3ee", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 6, 12, 10], "circle-stroke-color": "#f8fafc", "circle-stroke-width": 1.8, "circle-opacity": 0.97 },
    }));
    if (!map.getLayer("points-event")) attempt(() => map.addLayer({
      id: "points-event", type: "circle", source: "points", filter: ["==", ["get", "kind"], "event"],
      paint: { "circle-color": "#facc15", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 3.5, 12, 7], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.2, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-social")) attempt(() => map.addLayer({
      id: "points-social", type: "circle", source: "points", filter: ["==", ["get", "kind"], "social_post"],
      paint: { "circle-color": KIND_COLORS.social_post, "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 2.5, 12, 5], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.2, "circle-opacity": 0.95 },
    }));
    if (!map.getLayer("points-camera")) attempt(() => map.addLayer({
      id: "points-camera", type: "circle", source: "points", filter: ["==", ["get", "kind"], "camera"],
      paint: { "circle-color": "#fb923c", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 3.4, 8, 4.5, 14, 6.5], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.2, "circle-opacity": 0.95 },
    }));  // Batch 74: unverified cameras (constant paint)
    if (!map.getLayer("points-camera-verified")) attempt(() => map.addLayer({
      id: "points-camera-verified", type: "circle", source: "points", filter: ["all", ["==", ["get", "kind"], "camera"], ["==", ["get", "verification_status"], "verified"]],
      paint: { "circle-color": "#34d399", "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 3.4, 8, 4.5, 14, 6.5], "circle-stroke-color": "#0b1220", "circle-stroke-width": 1.2, "circle-opacity": 0.95 },
    }));  // Batch 74: verified cameras on top (was a case expression — same silent-rejection risk)
    if (!map.getSource("channels")) attempt(() => map.addSource("channels", { type: "geojson", data: CHANNEL_GEOJSON }));
    if (!map.getLayer("points-channel")) attempt(() => map.addLayer({
      id: "points-channel", type: "circle", source: "channels",
      paint: {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 2, 4, 10, 6, 14, 8],
        "circle-color": "#e879f9", "circle-stroke-color": "#ffffff", "circle-stroke-width": 1.4, "circle-opacity": 0.95,
      },
    }));
    setNewsErr(errs.length ? `E:${errs.join("|").slice(0, 160)}` : "");
    return created;
  };

  // Create source+layers once per style epoch (ensureAll is idempotent).
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const run = () => { ensureAll(map); };
    if (map.isStyleLoaded()) run();
    else map.once("load", run);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [styleEpoch]);

  // Push latest points via setData — source/layers are never recreated
  // for data changes, so points accumulate and stay put (no flicker).
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const src = map.getSource("points") as maplibregl.GeoJSONSource | undefined;
    if (src) src.setData(pointsToGeoJSON());
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [points.map((p) => `${p.kind}:${p.id}`).join(","), styleEpoch]);

  // Batch 68: push news points into the dedicated source; toggle with showNews
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    if (map.isStyleLoaded()) ensureAll(map);  // Batch 73
    const src = map.getSource("news-points") as maplibregl.GeoJSONSource | undefined;
    if (src) src.setData(newsToGeoJSON(newsPoints));
    if (map.getLayer("points-news-direct")) {
      map.setLayoutProperty("points-news-direct", "visibility", showNews ? "visible" : "none");
    }
  }, [newsPoints.map((p) => p.id).join(","), styleEpoch, showNews]);

  // Batch 71: on-map diagnostic (visible in screenshots); Batch 73 prepends
  // creation errors and reports each main layer + main-source news count.
  useEffect(() => {
    const map = mapRef.current;
    const srcOk = !!map?.getSource("news-points");
    const layOk = !!map?.getLayer("points-news-direct");
    const pnOk = !!map?.getLayer("points-news");
    const peOk = !!map?.getLayer("points-event");
    const mn = points.filter((p) => p.kind === "news").length;
    setNewsDebug(`${newsErr ? newsErr + " " : ""}${mapErr ? "ME:" + mapErr + " " : ""}SRC:${srcOk ? "OK" : "NO"} LAY:${layOk ? "OK" : "NO"} PN:${pnOk ? "OK" : "NO"} PE:${peOk ? "OK" : "NO"} MN:${mn} NEWS:${newsPoints.length} CLI:${clientNewsPoints.length} BE:${newsQ.data?.points?.length ?? 0} IT:${clientNewsQ.data?.items?.length ?? 0} ERR:${clientNewsQ.isError ? 1 : 0}/${newsQ.isError ? 1 : 0}`);
  }, [newsPoints.length, clientNewsPoints.length, newsQ.data, clientNewsQ.data, clientNewsQ.isError, newsQ.isError, styleEpoch, newsErr, mapErr, points.length]);

  // Batch 73: self-heal every source/layer on load + styledata; push fresh
  // data only when something was actually (re)created in this pass.
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const heal = () => {
      if (!map.getStyle()) return;
      const created = ensureAll(map);
      if (!created) return;
      const ps = map.getSource("points") as maplibregl.GeoJSONSource | undefined;
      if (ps) ps.setData(pointsToGeoJSON());
      const ns = map.getSource("news-points") as maplibregl.GeoJSONSource | undefined;
      if (ns) ns.setData(newsToGeoJSON(newsPointsRef.current));
    };
    if (map.isStyleLoaded()) heal();
    else map.once("load", heal);
    map.on("styledata", heal);
    const onErr = (e: { error?: Error }) => {  // Batch 74: addLayer rejections arrive here, not via catch
      const msg = e?.error?.message ?? "";
      if (/layer|expression|paint|filter|invalid|undeclared/i.test(msg) && !/tile/i.test(msg)) {
        setMapErr((prev) => (prev === msg ? prev : msg.slice(0, 110)));
      }
    };
    map.on("error", onErr);
    return () => { map.off("styledata", heal); map.off("error", onErr); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [styleEpoch]);

  // Batch 65: channel layer visibility toggle
  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const apply = () => {
      if (map.getLayer("points-channel")) map.setLayoutProperty("points-channel", "visibility", showChannels ? "visible" : "none");
    };
    if (map.isStyleLoaded()) apply();
    else map.once("load", apply);
  }, [showChannels, styleEpoch]);

  // Batch 20: fetch country polygons once; tag ISO3 into properties.
  useEffect(() => {
    let cancelled = false;
    fetch(COUNTRIES_URL)
      .then((r) => r.json())
      .then((d: GeoJSON.FeatureCollection) => {
        if (cancelled) return;
        countriesDataRef.current = {
          type: "FeatureCollection",
          features: (d.features ?? []).map((f) => ({
            ...f,
            properties: { ...(f.properties ?? {}), iso: String(f.id ?? "") },
          })),
        };
        styleEpochRef.current += 1;
        setStyleEpoch(styleEpochRef.current);
      })
      .catch(() => undefined);
    return () => { cancelled = true; };
  }, []);

  // Theater highlight layers, inserted under the points/clusters.
  useEffect(() => {
    const map = mapRef.current;
    const data = countriesDataRef.current;
    if (!map || !data || !map.isStyleLoaded()) return;
    const addCountries = () => {
      if (map.getLayer("country-theater-fill-yem")) return;  // Batch 74: constant bands (match paints were silently rejected)
      if (!map.getSource("countries")) map.addSource("countries", { type: "geojson", data });
      const _before = map.getLayer("points-news") ? "points-news" : undefined;  // Batch 64
      const _theater: [string, string, string, string][] = [
        ["yem", "YEM", "rgba(245,158,11,0.20)", "rgba(245,158,11,0.9)"],
        ["irn", "IRN", "rgba(239,68,68,0.18)", "rgba(239,68,68,0.8)"],
      ];
      for (const [slug, iso, fillCol, lineCol] of _theater) {
        map.addLayer({
          id: `country-theater-fill-${slug}`, type: "fill", source: "countries", filter: ["==", ["get", "iso"], iso] as never,
          paint: { "fill-color": fillCol },
        }, _before);
        map.addLayer({
          id: `country-theater-line-${slug}`, type: "line", source: "countries", filter: ["==", ["get", "iso"], iso] as never,
          paint: { "line-color": lineCol, "line-width": 1.5 },
        }, _before);
      }
    };
    if (map.isStyleLoaded()) addCountries();
    else map.once("load", addCountries);
  }, [styleEpoch]);

  // Sync satellite GeoJSON layer (polygon bounding boxes)
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !map.isStyleLoaded()) return;
    const items = satQ.data?.items ?? [];
    const features: GeoJSON.Feature[] = [];
    const seen = new Set<number>();
    for (const scene of items) {
      if (!scene.bounding_box || seen.has(scene.id)) continue;
      seen.add(scene.id);
      const poly = bbToPolygon(scene.bounding_box);
      if (!poly) continue;
      features.push({
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [poly] },
        properties: {
          id: scene.id,
          provider_id: scene.provider_id ?? "",
          provider_scene_id: scene.provider_scene_id ?? "",
          satellite_name: scene.satellite_name ?? "",
          sensor_name: scene.satellite_name ?? "",
          collection_id: scene.collection_id ?? "",
          acquisition_type: scene.acquisition_type ?? "unknown",
          availability_status: scene.availability_status ?? "unknown",
          verification_status: scene.verification_status ?? "unknown",
          acquisition_time: scene.acquisition_time ?? "",
          cloud_cover_percentage: scene.cloud_cover_percentage ?? -1,
          title: `${scene.satellite_name ?? "SAT"} ${scene.provider_scene_id ?? scene.id}`,
        },
      });
    }
    const geojson: GeoJSON.FeatureCollection = { type: "FeatureCollection", features };
    const SAT_LAYER_IDS = ["satellites-fill", "satellites-line", "satellites-fill-live", "satellites-line-live", "satellites-fill-near_real_time", "satellites-line-near_real_time", "satellites-fill-recent", "satellites-line-recent", "satellites-fill-archive", "satellites-line-archive", "satellites-fill-metadata_only", "satellites-line-metadata_only"];  // Batch 74
    const apply = () => {
      if (map.getSource("satellites")) {
        (map.getSource("satellites") as maplibregl.GeoJSONSource).setData(geojson);
        const vis = showSatellites ? "visible" : "none";
        for (const _id of SAT_LAYER_IDS) if (map.getLayer(_id)) map.setLayoutProperty(_id, "visibility", vis);
      } else {
        map.addSource("satellites", { type: "geojson", data: geojson });
        const _bands: [string, string][] = [["live", "#ef4444"], ["near_real_time", "#38bdf8"], ["recent", "#22c55e"], ["archive", "#64748b"], ["metadata_only", "#94a3b8"]];  // Batch 74: match paints silently rejected — constant bands instead
        map.addLayer({
          id: "satellites-fill", type: "fill", source: "satellites",
          paint: { "fill-color": "#64748b", "fill-opacity": 0.22 },
        });
        map.addLayer({
          id: "satellites-line", type: "line", source: "satellites",
          paint: { "line-color": "#64748b", "line-width": 2, "line-opacity": 0.9 },
        });
        for (const [t, col] of _bands) {
          map.addLayer({ id: `satellites-fill-${t}`, type: "fill", source: "satellites", filter: ["==", ["get", "acquisition_type"], t] as never, paint: { "fill-color": col, "fill-opacity": 0.22 } });
          map.addLayer({ id: `satellites-line-${t}`, type: "line", source: "satellites", filter: ["==", ["get", "acquisition_type"], t] as never, paint: { "line-color": col, "line-width": 2, "line-opacity": 0.9 } });
        }
        map.on("click", SAT_LAYER_IDS, (e: any) => {
          const f = e.features?.[0];
          if (!f) return;
          const fid = Number(f.properties?.id);
          const found = items.find((s: SatelliteSceneItem) => s.id === fid);
          if (found) {
            setSatSelected(found);
            setSelected(null);
          }
        });
        for (const _id of SAT_LAYER_IDS) {
          map.on("mouseenter", _id, () => { map.getCanvas().style.cursor = "pointer"; });
          map.on("mouseleave", _id, () => { map.getCanvas().style.cursor = ""; });
        }
      }
    };
    if (map.isStyleLoaded()) apply();
    else map.once("load", apply);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [satQ.data, showSatellites, styleEpoch]);

  const counts = overview.data?.counts;
  const loading = newsQ.isLoading || eventsQ.isLoading || socialQ.isLoading;
  const mapToggleVariant: "default" | "outline" = view === "map" ? "default" : "outline";
  const listToggleVariant: "default" | "outline" = view === "list" ? "default" : "outline";

  return (
    <div className={compact ? "flex h-full min-h-0 flex-col overflow-hidden" : "h-[calc(100dvh-168px)] min-h-[480px] flex flex-col gap-2 overflow-hidden"}>
      {!compact && counts && (
        <div className="flex flex-wrap gap-1 text-[10px]">
          <Badge variant="outline">{t("map_geolocated")}: {formatNumber(counts.articles_geolocated + counts.events_geolocated + counts.social_geolocated, lang)}</Badge>
          <Badge variant="secondary">{t("map_unlocatedCount")}: {formatNumber(counts.articles_unlocated + counts.events_unlocated + counts.social_unlocated, lang)}</Badge>
          <Badge variant="outline">{t("ai_events")}: {formatNumber(counts.events_geolocated, lang)}/{formatNumber(counts.events_total, lang)}</Badge>
          {(counts.articles_verified !== undefined || counts.events_verified !== undefined) && (
            <Badge variant="outline" className="border-emerald-500 text-emerald-400">{t("map_verifiedOnly")}: {formatNumber((counts.articles_verified ?? 0) + (counts.events_verified ?? 0), lang)}</Badge>
          )}
        </div>
      )}

      {view === "map" ? (<p className="inline-block rounded-md bg-[#0b1220]/70 px-2 py-1 text-[11px] text-cyan-300/90 backdrop-blur-sm">{loading ? (lang === "ar" ? "جارٍ تحميل النقاط المباشرة..." : "Loading live points...") : (lang === "ar" ? `الكاميرات: ${camPoints.length} · نقاط الأخبار: ${newsPoints.length} · قنوات البث: ${CHANNEL_POINTS.length}` : `Cameras: ${camPoints.length} · News points: ${newsPoints.length} · TV channels: ${CHANNEL_POINTS.length}`)}</p>) : null}

      {view === "map" ? (
        <div ref={wrapRef} className="relative flex-1 min-h-0">
          <div dir="ltr" className="pointer-events-none absolute left-1/2 top-2 z-30 -translate-x-1/2 rounded-md bg-[#0b1220]/85 px-2 py-1 font-mono text-[11px] whitespace-nowrap text-cyan-200 backdrop-blur-sm">{newsDebug}</div>
          {mapError && (
            <div className="flex flex-col items-center justify-center h-full p-6 rounded-lg border border-destructive/20 bg-destructive/5 text-center">
              <p className="text-destructive font-semibold">{t("map_errorTitle")}</p>
              <p className="text-sm text-muted-foreground">{mapError}</p>
              <button
                onClick={() => setMapError(null)}
                className="mt-4 px-4 py-2 rounded border bg-primary text-primary-foreground hover:bg-primary/90 text-sm"
              >
                {t("retry")}
              </button>
            </div>
          )}
          {!mapError && (
            <svg className="pointer-events-none absolute inset-0 z-10 h-full w-full" aria-hidden="true">
              <path d={connectorD ?? ""} fill="none" stroke="#c8a96b" strokeWidth="2" strokeDasharray="6 4" opacity="0.9" />
            </svg>
          )}
          {/* Inline positioning: maplibre.css sets .maplibregl-map{position:relative},
              which overrides Tailwind's `absolute` — the container then collapses
              to 2px height, the canvas overflows, and real mouse clicks never
              reach it (verified via elementsFromPoint in-browser). */}
          <div ref={mapContainerRef} style={{ position: "absolute", top: 0, right: 0, bottom: 0, left: 0 }} className="rounded-sm border border-primary/25 overflow-hidden bg-muted" aria-label={t("map_title")} />

          {/* Batch 60: deep-zoom floating camera previews (click opens side live window) */}
          <div className="pointer-events-none absolute inset-0 z-20 overflow-hidden" aria-hidden={camThumbs.length === 0}>
            {camThumbs.map(({ cam, x, y }) => (
              <button key={cam.id} type="button" onClick={() => setViewingCam(cam)} className="hud-cam-float" style={{ left: x, top: y }} title={cam.name}>
                <CamThumb cameraId={cam.id} streamUrl={cam.stream_url} alt={cam.name} className="hud-cam-float-img" />
                {cam.stream_url ? <span className="hud-live-tag">LIVE</span> : null}
                <span className="hud-cam-float-name" dir="auto">{cam.name}</span>
              </button>
            ))}
          </div>

          {/* Batch 67: floating channel mini-screens above HQ points (zoom >= 11) */}
          <div className="pointer-events-none absolute inset-0 z-20 overflow-hidden" aria-hidden={chanThumbs.length === 0}>
            {chanThumbs.map(({ ch, x, y }) => (
              <button key={ch.cid} type="button" onClick={() => openChannelViewer(ch)} className="hud-cam-float hud-chan-float" style={{ left: x, top: y }} title={ch.name} aria-label={ch.name}>
                <span className="hud-chan-float-screen">
                  <Tv className="h-5 w-5" aria-hidden="true" />
                  <span className="hud-live-tag">LIVE</span>
                </span>
                <span className="hud-cam-float-name" dir="auto">{ch.name}</span>
              </button>
            ))}
          </div>

          {/* Filter overlay bottom-inline-start */}
          <div className={compact
            ? `absolute top-3 start-3 z-30 flex w-[188px] flex-col gap-2 rounded-sm border border-cyan-400/25 bg-black/55 p-2.5 backdrop-blur-md ${overlayClassName}`
            : "absolute bottom-3 start-3 z-20 flex flex-col gap-1.5 bg-background/70 backdrop-blur-md border border-primary/25 rounded-sm p-2"}>
            {compact && (
              <>
                <p className="flex items-center justify-between border-b border-cyan-400/20 pb-1.5">
                  <span className="font-mono text-[9px] font-bold tracking-[0.3em] text-cyan-300">{lang === "ar" ? "الطبقات" : "LAYERS"}</span>
                  <span className="font-mono text-[8px] tracking-[0.2em] text-muted-foreground" dir="ltr">/// OPS</span>
                </p>
                <div className="flex gap-1" role="tablist" aria-label={lang === "ar" ? "النطاق الزمني" : "Time range"}>
                  {([["all", lang === "ar" ? "الكل" : "ALL"], ["24h", lang === "ar" ? "24 ساعة" : "24H"], ["7d", lang === "ar" ? "7 أيام" : "7D"]] as const).map(([k, label]) => (
                    <button
                      key={k}
                      type="button"
                      role="tab"
                      aria-selected={timeRange === k}
                      onClick={() => {
                        setTimeRange(k);
                        setDateFrom(k === "all" ? "" : new Date(Date.now() - (k === "24h" ? 864e5 : 7 * 864e5)).toISOString().slice(0, 10));
                      }}
                      className={timeRange === k
                        ? "flex-1 bg-primary px-1 py-0.5 font-mono text-[9px] font-bold text-primary-foreground"
                        : "flex-1 border border-border/70 px-1 py-0.5 font-mono text-[9px] font-bold text-muted-foreground transition-colors hover:text-foreground"}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </>
            )}
            <div className={compact ? "flex flex-col gap-1 text-[10px] [&>button]:w-full [&>button]:justify-start" : "flex items-center gap-1 text-[10px]"}>
              {!compact && <span className="hud-label me-1">{t("map_basemap")}:</span>}
              <Button size="sm" variant={basemap === "satellite" ? "default" : "outline"} onClick={() => setBasemap("satellite")} className="h-6 px-1.5 gap-1">
                <Satellite className="h-3 w-3" />{t("map_baseSatellite")}
              </Button>
              <Button size="sm" variant={basemap === "dark" ? "default" : "outline"} onClick={() => setBasemap("dark")} className="h-6 px-1.5 gap-1"><Moon className="h-3 w-3" />{t("map_baseDark")}</Button>
              <Button size="sm" variant={basemap === "light" ? "default" : "outline"} onClick={() => setBasemap("light")} className="h-6 px-1.5 gap-1"><Sun className="h-3 w-3" />{t("map_baseLight")}</Button>
            </div>
            {compact ? (
              <div className="flex flex-col gap-1 border-t border-cyan-400/15 pt-1.5 text-[10px]">
                {([
                  { label: t("nav_news"), color: "#2dd4bf", checked: showNews, set: setShowNews, aria: t("nav_news") },
                  { label: t("ai_events"), color: "#f59e0b", checked: showEvents, set: setShowEvents, aria: t("ai_events") },
                  { label: t("nav_social"), color: "#a78bfa", checked: showSocial, set: setShowSocial, aria: t("nav_social") },
                  { label: t("cam_layer"), color: "#10b981", checked: showCameras, set: setShowCameras, aria: t("cam_layer") },
                  { label: lang === "ar" ? "قنوات مباشرة" : "Live channels", color: "#e879f9", checked: showChannels, set: setShowChannels, aria: lang === "ar" ? "قنوات مباشرة" : "Live channels" },  // Batch 65
                  { label: t("sat_layer"), color: "#38bdf8", checked: showSatellites, set: setShowSatellites, aria: t("toggle_sat_layer") },
                ]).map((row) => (
                  <label key={row.label} className="flex cursor-pointer items-center gap-1.5">
                    <span className="h-2 w-2 shrink-0 rounded-full" style={{ background: row.color }} />
                    <span className="flex-1 truncate text-muted-foreground">{row.label}</span>
                    <input type="checkbox" checked={row.checked} onChange={(e) => row.set(e.target.checked)} className="h-3 w-3 shrink-0 rounded border border-input bg-background text-primary" aria-label={row.aria} />
                  </label>
                ))}
              </div>
            ) : (
            <div className="flex items-center gap-1.5 text-[10px]">
              <span className="text-muted-foreground">{t("nav_news")}:</span>
              <input type="checkbox" checked={showNews} onChange={(e) => setShowNews(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" aria-label={t("nav_news")} />
              <span className="text-muted-foreground">{t("ai_events")}:</span>
              <input type="checkbox" checked={showEvents} onChange={(e) => setShowEvents(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" aria-label={t("ai_events")} />
              <span className="text-muted-foreground">{t("cam_layer")}:</span>
              <input type="checkbox" checked={showCameras} onChange={(e) => setShowCameras(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" aria-label={t("cam_layer")} />
              <span className="text-muted-foreground">{lang === "ar" ? "قنوات:" : "Channels:"}</span>
              <input type="checkbox" checked={showChannels} onChange={(e) => setShowChannels(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" aria-label={lang === "ar" ? "قنوات مباشرة" : "Live channels"} />
              <span className="text-muted-foreground">{t("sat_layer")}:</span>
              <input type="checkbox" checked={showSatellites} onChange={(e) => setShowSatellites(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" aria-label={t("toggle_sat_layer")} />
            </div>
            )}
            <div className={compact ? "hidden" : "flex flex-wrap items-center gap-1 text-[10px]"}>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={countryId} onChange={(e) => setCountryId(e.target.value)}>
                <option value="">{t("country")}: {t("all")}</option>
                {meta.data?.countries.map((c) => <option key={c.id} value={c.id}>{lang === "ar" && c.name_ar ? c.name_ar : c.name_en}</option>)}
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
                <option value="">{t("category")}: {t("all")}</option>
                {meta.data?.categories.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={sourceId} onChange={(e) => setSourceId(e.target.value)}>
                <option value="">{t("source")}: {t("all")}</option>
                {(overview.data?.sources ?? []).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={eventStatus} onChange={(e) => setEventStatus(e.target.value)}>
                <option value="">{t("ai_events")}: {t("all")}</option>
                {["detected", "ongoing", "resolved", "closed"].map((s) => <option key={s}>{s}</option>)}
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={camVerif} onChange={(e) => setCamVerif(e.target.value as "all" | "verified" | "unverified")} aria-label={t("cam_verifFilter")}>
                <option value="all">{t("cam_verifAll")}</option>
                <option value="verified">{t("cam_verifVerified")}</option>
                <option value="unverified">{t("cam_verifUnverified")}</option>
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={camContentType} onChange={(e) => setCamContentType(e.target.value as "all" | "LIVE_STREAM" | "SNAPSHOT" | "METADATA_ONLY")} aria-label={t("cam_typeFilter")}>
                <option value="all">{t("cam_typeAll")}</option>
                <option value="LIVE_STREAM">{t("cam_liveStream")}</option>
                <option value="SNAPSHOT">{t("cam_snapshot")}</option>
                <option value="METADATA_ONLY">{t("cam_metadataOnly")}</option>
              </select>
              <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={threatLevel} onChange={(e) => setThreatLevel(e.target.value)} aria-label={t("threat_score")}>
                <option value="">{t("threat_score")}: {t("all")}</option>
                {["CRITICAL", "HIGH", "MEDIUM", "LOW"].map((lv) => <option key={lv} value={lv}>{lv}</option>)}
              </select>
              <label className="flex items-center gap-1 text-[10px]"><input type="checkbox" checked={verifiedOnly} onChange={(e) => setVerifiedOnly(e.target.checked)} className="w-3 h-3 rounded border border-input bg-background text-primary" />{t("map_verifiedOnly")}</label>
              <input className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} aria-label={t("dateFrom")} />
              <input className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} aria-label={t("dateTo")} />
              <span className="ms-auto flex gap-1">
                <Button size="sm" variant={mapToggleVariant} onClick={() => setView("map")} className="h-6 px-1.5"><MapIcon className="h-3 w-3" /></Button>
                <Button size="sm" variant={listToggleVariant} onClick={() => setView("list")} className="h-6 px-1.5"><List className="h-3 w-3" /></Button>
              </span>
            </div>
            {showSatellites && !compact && (
              <div className="flex flex-wrap gap-1 items-center text-[10px]">
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satVerif} onChange={(e) => setSatVerif(e.target.value as "all" | "verified" | "unverified" | "failed")} aria-label={t("sat_verifFilter")}>
                  <option value="all">{t("sat_verifAll")}</option>
                  <option value="verified">{t("sat_verifVerified")}</option>
                  <option value="unverified">{t("sat_verifUnverified")}</option>
                  <option value="failed">{t("sat_verifFailed")}</option>
                </select>
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satAcquisitionType} onChange={(e) => setSatAcquisitionType(e.target.value as "all" | "live" | "near_real_time" | "recent" | "archive" | "metadata_only" | "unknown")} aria-label={t("sat_acqTypeFilter")}>
                  <option value="all">{t("sat_acqAll")}</option>
                  <option value="live">{t("sat_acqLive")}</option>
                  <option value="near_real_time">{t("sat_acqNrt")}</option>
                  <option value="recent">{t("sat_acqRecent")}</option>
                  <option value="archive">{t("sat_acqArchive")}</option>
                  <option value="metadata_only">{t("sat_acqMetaOnly")}</option>
                  <option value="unknown">{t("sat_acqUnknown")}</option>
                </select>
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satAvailability} onChange={(e) => setSatAvailability(e.target.value as "all" | "available" | "offline" | "unavailable" | "unknown")} aria-label={t("sat_availFilter")}>
                  <option value="all">{t("sat_availAll")}</option>
                  <option value="available">{t("sat_availAvailable")}</option>
                  <option value="offline">{t("sat_availOffline")}</option>
                  <option value="unavailable">{t("sat_availUnavailable")}</option>
                  <option value="unknown">{t("sat_availUnknown")}</option>
                </select>
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satVerification} onChange={(e) => setSatVerification(e.target.value as "all" | "verified" | "unverified" | "failed")} aria-label={t("sat_verifierFilter")}>
                  <option value="all">{t("sat_verifAll")}</option>
                  <option value="verified">{t("sat_verifVerified")}</option>
                  <option value="unverified">{t("sat_verifUnverified")}</option>
                  <option value="failed">{t("sat_verifFailed")}</option>
                </select>
                {satProvidersQ.data && (
                  <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satProvider ?? ""} onChange={(e) => setSatProvider(e.target.value || null)} aria-label={t("sat_provider")}>
                    <option value="">{t("sat_provider")}</option>
                    {satProvidersQ.data.map((p) => <option key={p.name} value={p.name}>{p.name}</option>)}
                  </select>
                )}
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satSatellite ?? ""} onChange={(e) => setSatSatellite(e.target.value || null)} aria-label={t("sat_satellite")}>
                  <option value="">{t("sat_satellite")}</option>
                  {satQ.data?.items.map((s) => s.satellite_name).filter((n): n is string => !!n).filter((n, i, a) => a.indexOf(n) === i).map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satSensor ?? ""} onChange={(e) => setSatSensor(e.target.value || null)} aria-label={t("sat_sensor")}>
                  <option value="">{t("sat_sensor")}</option>
                  {satQ.data?.items.map((s) => s.sensor_name).filter((n): n is string => !!n).filter((n, i, a) => a.indexOf(n) === i).map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
                <select className="h-6 rounded-md border border-input bg-background px-1 text-[10px]" value={satCollection ?? ""} onChange={(e) => setSatCollection(e.target.value || null)} aria-label={t("sat_collection")}>
                  <option value="">{t("sat_collection")}</option>
                  {satQ.data?.items.map((s) => s.collection_id).filter((n): n is string => !!n).filter((n, i, a) => a.indexOf(n) === i).map((n) => <option key={n} value={n}>{n}</option>)}
                </select>
                <span className="flex items-center gap-0.5">{t("sat_cloudCover")}: <input className="h-6 w-12 rounded-md border border-input bg-background px-1 text-[10px]" type="number" min="0" max="100" step="1" value={satMaxCloudCover ?? ""} onChange={(e) => setSatMaxCloudCover(e.target.value ? Number(e.target.value) : null)} /></span>
              </div>
            )}
            {!compact && (<p className="text-[9px] text-muted-foreground">{overview.data?.note ?? ""} · {t("map_provenance")}: builtin-gazetteer-v1 · © OpenStreetMap contributors · OpenFreeMap</p>)}
          </div>

          {/* Selected detail floating panel */}
          <div className={compact ? "absolute bottom-3 end-3 z-20 w-[300px] max-w-[calc(100%-24px)] max-h-[55%] overflow-y-auto xl:end-[324px]" : "absolute top-3 end-3 z-20 w-[320px] max-w-[calc(100%-24px)] max-h-[calc(100%-90px)] overflow-y-auto"}>
            {selected && !compact ? (
              <Card ref={cardRef} className="mil-panel p-3.5 space-y-2">
                <p className="hud-label flex items-center gap-2">
                  <span className="text-primary">///</span> {t("map_selectedTarget")}
                  <button type="button" className="ms-auto inline-flex h-6 w-6 items-center justify-center rounded-sm hover:bg-accent text-muted-foreground hover:text-foreground" onClick={() => setSelected(null)} aria-label="×">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </p>
                <div className="flex flex-wrap items-center gap-1.5">
                  {kindBadge(selected.kind, t)}
                  {selected.kind === "camera" ? (
                    <>
                      <Badge className={selected.verification_status === "verified" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" : "bg-amber-500/20 text-amber-300 border-amber-500/40"} variant="outline">
                        {selected.verification_status === "verified" ? t("cam_verified") : t("cam_unverified")}
                      </Badge>
                      <span className="flex items-center gap-1 text-emerald-300" title={selected.content_type === "LIVE_STREAM" ? t("cam_liveStream") : selected.content_type === "SNAPSHOT" ? t("cam_snapshot") : t("cam_metadataOnly")}>
                        {selected.content_type === "LIVE_STREAM" ? <Video className="h-3.5 w-3.5" /> : selected.content_type === "SNAPSHOT" ? <Image className="h-3.5 w-3.5" /> : <Info className="h-3.5 w-3.5" />}
                      </span>
                      <Badge variant="secondary">{selected.content_type === "LIVE_STREAM" ? t("cam_liveStream") : selected.content_type === "SNAPSHOT" ? t("cam_snapshot") : t("cam_metadataOnly")}</Badge>
                    </>
                  ) : (
                    <Badge variant={selected.approx ? "secondary" : "default"}>{selected.approx ? t("map_approx") : t("map_verifiedCity")}</Badge>
                  )}
                  {typeof selected.threat_level === "string" && selected.threat_level && (
                    <Badge variant="destructive">{t("threat_score")}: {selected.threat_level}{typeof selected.threat_score === "number" ? ` · ${selected.threat_score}` : ""}</Badge>
                  )}
                </div>
                <h3 className="font-semibold text-sm" dir="auto">{selected.title}</h3>
                {selected.kind === "camera" ? (
                  <div className="space-y-1">
                    <p className="text-xs text-muted-foreground">
                      {t("cam_cameraType")}: <span dir="ltr">{String(selected.camera_type ?? "—")}</span> · {t("cam_providerId")}: <span dir="ltr">{String(selected.provider_camera_id ?? selected.id)}</span>
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {t("cam_status")}: <span dir="ltr">{String(selected.status ?? "—")}</span> · {t("map_provenance")}: <span dir="ltr">{selected.coordinate_source}</span>
                    </p>
                    {selected.source_name && (
                      <p className="text-xs text-muted-foreground">
                        {t("cam_source")}: <span dir="auto">{selected.source_name}</span>
                      </p>
                    )}
                    {(selected.city || selected.place_name) && (
                      <p className="text-xs text-muted-foreground">
                        <span dir="auto">{selected.place_name ?? selected.city}</span>
                      </p>
                    )}
                  </div>
                ) : (
                  <>
                    <p className="text-xs text-muted-foreground">
                      {t("map_provenance")}: <span dir="ltr">{selected.coordinate_source}</span> · {t("map_precision")}: <span dir="ltr">{selected.precision}</span>
                    </p>
                    <p className="font-mono text-[11px] tabular-nums text-primary/90" dir="ltr">
                      {t("map_coords")}: {selected.latitude.toFixed(4)}° , {selected.longitude.toFixed(4)}°
                    </p>
                    <p className="text-[10px] leading-snug text-muted-foreground">
                      {selected.approx ? t("map_countryNote") : t("map_cityNote")}
                    </p>
                    <p className="text-xs text-muted-foreground">
                      {selected.city ? `${t("alert_cities")}: ` : ""}<span dir="auto">{selected.place_name ?? selected.city ?? ""}</span>
                    </p>
                  </>
                )}
                <p className="text-xs text-muted-foreground">
                  {selected.time ? formatDate(selected.time, lang) : ""}{selected.time_type ? ` (${t("map_timeType")}: ${selected.time_type})` : ""}
                </p>
                {typeof selected.description === "string" && selected.description && <p className="text-sm" dir="auto">{selected.description}</p>}
                {typeof selected.ai_summary === "string" && selected.ai_summary && (
                  <p className="text-sm text-muted-foreground" dir="auto"><Badge variant="outline">AI</Badge> {selected.ai_summary}</p>
                )}
                {selected.kind === "camera" && (
                  <div className="space-y-1">
                    {selected.content_type === "LIVE_STREAM" && selected.url ? (
                      <div className="space-y-2">
                        <p className="text-xs text-amber-300">{t("cam_liveNote")}</p>
                        <a href={selected.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline text-sm">
                          <Play className="h-3.5 w-3.5" /> {t("cam_openLive")} <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    ) : selected.content_type === "LIVE_STREAM" ? (
                      <p className="text-xs text-muted-foreground">{t("cam_noLiveUrl")}</p>
                    ) : null}
                    {selected.content_type === "SNAPSHOT" && selected.url ? (
                      <div className="space-y-1">
                        <p className="text-xs text-muted-foreground">{t("cam_snapshotNote")}</p>
                        <a href={selected.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline text-sm">
                          <Image className="h-3.5 w-3.5" /> {t("cam_viewSnapshot")} <ExternalLink className="h-3.5 w-3.5" />
                        </a>
                      </div>
                    ) : selected.content_type === "SNAPSHOT" ? (
                      <p className="text-xs text-muted-foreground">{t("cam_noSnapshotUrl")}</p>
                    ) : null}
                    {selected.content_type === "METADATA_ONLY" && (
                      <p className="flex items-center gap-1 text-xs text-muted-foreground"><Info className="h-3.5 w-3.5" /> {t("cam_metadataOnlyNote")}</p>
                    )}
                  </div>
                )}
                {selected.kind !== "camera" && selected.url && (
                  <a href={selected.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline text-sm">
                    {t("originalLink")} <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                )}
                {selected.kind === "news" && (
                  <Link href={`/news/${selected.id}`} className="block text-sm text-primary hover:underline">{t("map_openArticle")}</Link>
                )}
                {selected.kind === "event" && (
                  <a href="/timeline" className="block text-sm text-primary hover:underline">{t("nav_timeline")}</a>
                )}
              </Card>
            ) : satSelected ? (
              <Card ref={cardRef} className="mil-panel p-3.5 space-y-2">
                <p className="hud-label flex items-center gap-2">
                  <span className="text-primary">///</span> {t("map_selectedTarget")}
                  <button type="button" className="ms-auto inline-flex h-6 w-6 items-center justify-center rounded-sm hover:bg-accent text-muted-foreground hover:text-foreground" onClick={() => setSatSelected(null)} aria-label="×">
                    <X className="h-3.5 w-3.5" />
                  </button>
                </p>
                <div className="flex flex-wrap items-center gap-1.5">
                  <Badge className="bg-sky-500/20 text-sky-300 border-sky-500/40" variant="outline">
                    <Satellite className="me-1 h-3.5 w-3.5" /> {t("sat_scene")}
                  </Badge>
                  <Badge className={satSelected.verification_status === "verified" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" : satSelected.verification_status === "unverified" ? "bg-amber-500/20 text-amber-300 border-amber-500/40" : "bg-red-500/20 text-red-300 border-red-500/40"} variant="outline">
                    {satSelected.verification_status === "verified" ? t("cam_verified") : satSelected.verification_status === "unverified" ? t("cam_unverified") : t("sat_verifFailed")}
                  </Badge>
                  <Badge variant="secondary">{satSelected.acquisition_type === "live" ? t("sat_acqLive") : satSelected.acquisition_type === "near_real_time" ? t("sat_acqNrt") : satSelected.acquisition_type === "recent" ? t("sat_acqRecent") : satSelected.acquisition_type === "archive" ? t("sat_acqArchive") : satSelected.acquisition_type === "metadata_only" ? t("sat_acqMetaOnly") : t("sat_acqUnknown")}</Badge>
                  <Badge variant="secondary">{satSelected.availability_status === "available" ? t("sat_availAvailable") : satSelected.availability_status === "offline" ? t("sat_availOffline") : satSelected.availability_status === "unavailable" ? t("sat_availUnavailable") : t("sat_availUnknown")}</Badge>
                </div>
                <h3 className="font-semibold text-sm" dir="auto">{satSelected.satellite_name ?? "SAT"} {satSelected.provider_scene_id ?? ""}</h3>
                <div className="space-y-1 text-xs text-muted-foreground">
                  <p>{t("sat_providerId")}: <span dir="ltr">{satSelected.provider_id ?? "—"}</span></p>
                  <p>{t("sat_sceneId")}: <span dir="ltr">{satSelected.provider_scene_id ?? "—"}</span></p>
                  <p>{t("sat_productId")}: <span dir="ltr">{satSelected.product_id ?? "—"}</span> · {t("sat_collectionId")}: <span dir="ltr">{satSelected.collection_id ?? "—"}</span></p>
                  <p>{t("sat_sensor")}: <span dir="ltr">{satSelected.sensor_name ?? "—"}</span></p>
                  <p>{t("sat_spatialRes")}: {satSelected.spatial_resolution_meters ? `${satSelected.spatial_resolution_meters} m` : "—"} · {t("sat_cloudCover")}: {satSelected.cloud_cover_percentage !== null && satSelected.cloud_cover_percentage >= 0 ? `${satSelected.cloud_cover_percentage}%` : "—"}</p>
                  <p>{t("sat_crs")}: <span dir="ltr">{satSelected.coordinate_reference_system ?? "EPSG:4326"}</span></p>
                </div>
                <div className="space-y-1 text-xs text-muted-foreground border-t pt-2">
                  <p><span className="font-medium">{t("sat_acqTime")}:</span> {satSelected.acquisition_time ? formatDate(satSelected.acquisition_time, lang) : "—"}</p>
                  <p><span className="font-medium">{t("sat_pubTime")}:</span> {satSelected.published_time ? formatDate(satSelected.published_time, lang) : "—"}</p>
                  <p><span className="font-medium">{t("sat_fetchedTime")}:</span> {satSelected.fetched_at ? formatDate(satSelected.fetched_at, lang) : "—"}</p>
                  <p><span className="font-medium">{t("sat_procTime")}:</span> {satSelected.processing_time !== null && satSelected.processing_time !== undefined ? `${satSelected.processing_time} s` : "—"}</p>
                </div>
                {satSelected.bounding_box && (
                  <p className="text-xs text-muted-foreground border-t pt-2 break-all">
                    {t("sat_bbox")}: <span dir="ltr">{JSON.stringify(satSelected.bounding_box)}</span>
                  </p>
                )}
                {satSelected.source_url && (
                  <a href={satSelected.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline text-sm">
                    <ExternalLink className="h-3.5 w-3.5" /> {t("sat_sourceUrl")}
                  </a>
                )}
                {satSelected.metadata_url && (
                  <a href={satSelected.metadata_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-primary hover:underline text-sm">
                    <ExternalLink className="h-3.5 w-3.5" /> {t("sat_metadataUrl")}
                  </a>
                )}
                {satSelected.acquisition_evidence && (
                  <p className="text-xs text-emerald-300 flex items-center gap-1 border-t pt-2">
                    <Info className="h-3.5 w-3.5" /> {t("sat_evidence")}: <span dir="ltr">{satSelected.acquisition_evidence}</span>
                  </p>
                )}
                {satSelected.acquisition_type === "metadata_only" && (
                  <p className="flex items-center gap-1 text-xs text-muted-foreground border-t pt-2"><Info className="h-3.5 w-3.5" /> {t("sat_metadataOnlyNote")}</p>
                )}
                {satSelected.acquisition_type === "live" && !satSelected.acquisition_evidence && (
                  <p className="text-xs text-red-300 flex items-center gap-1 border-t pt-2">
                    <Info className="h-3.5 w-3.5" /> {t("sat_liveNoEvidence")}
                  </p>
                )}
              </Card>
            ) : (
              <Card className={compact ? "hidden" : "p-3 bg-background/70 backdrop-blur-md border-border/60"}>
                <EmptyState message={t("map_selectPoint")} />
              </Card>
            )}

            {clusterPoints && clusterPoints.length > 0 && (
              <Card className={compact ? "hidden" : "p-3 space-y-2 mt-2 bg-background/85 backdrop-blur-md border-border/60 max-h-[260px] overflow-y-auto"}>
                <h3 className="text-sm font-semibold">{t("map_clusterItems")} ({formatNumber(clusterPoints.length, lang)})</h3>
                {clusterPoints.map((pt) => (
                  <button key={`${pt.kind}-${pt.id}`} type="button" className="block w-full text-start text-sm hover:text-primary" onClick={() => setSelected(pt)}>
                    <span dir="auto">{pt.title}</span>
                  </button>
                ))}
              </Card>
            )}
            <Card className={compact ? "hidden" : "p-3 space-y-2 mt-2 bg-background/85 backdrop-blur-md border-border/60 max-h-[260px] overflow-y-auto"}>
              <h3 className="text-sm font-semibold flex items-center gap-2">{t("map_unlocated")}</h3>
              {unlocated.isLoading ? <p className="text-sm text-muted-foreground">{t("loading")}</p>
                : unlocatedItems.map((it) => (
                  <div key={`${it.kind}-${it.id}`} className="text-sm border-b pb-1.5">
                    <span dir="auto">{it.title}</span>
                    <p className="text-xs text-muted-foreground">{it.reason}</p>
                  </div>
                ))}
              <InfiniteSentinel hasNext={!!unlocated.hasNextPage} loading={unlocated.isFetchingNextPage} shown={unlocatedItems.length} total={unlocated.data?.pages[0]?.total ?? 0} onLoadMore={() => void unlocated.fetchNextPage()} />
            </Card>
          </div>
        </div>
      ) : (
        <div className="space-y-2">
          {loading ? <LoadingState rows={3} /> : points.length === 0 && satPoints.length === 0 ? <EmptyState message={t("map_noPoints")} /> : [...points, ...satPoints].map((p) => (
            <Card key={`${p.kind}-${p.id}`} className="p-3.5 flex flex-wrap items-center gap-2 cursor-pointer hover:border-primary/40" onClick={() => {
              if (p.kind === "satellite") {
                setSatSelected((satQ.data?.items ?? []).find(s => s.id === p.id) ?? null);
                setSelected(null);
              } else {
                setSelected(p);
              }
              setView("map");
            }}>
              {kindBadge(p.kind, t)}
              {p.kind === "camera" ? (
                <Badge className={p.verification_status === "verified" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" : "bg-amber-500/20 text-amber-300 border-amber-500/40"} variant="outline">
                  {p.verification_status === "verified" ? t("cam_verified") : t("cam_unverified")}
                </Badge>
              ) : p.kind === "satellite" ? (
                <Badge className={p.verification_status === "verified" ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40" : p.verification_status === "failed" ? "bg-red-500/20 text-red-300 border-red-500/40" : "bg-amber-500/20 text-amber-300 border-amber-500/40"} variant="outline">
                  {p.acquisition_type === "live" ? t("sat_acqLive") : p.acquisition_type === "near_real_time" ? t("sat_acqNrt") : p.acquisition_type === "recent" ? t("sat_acqRecent") : p.acquisition_type === "archive" ? t("sat_acqArchive") : p.acquisition_type === "metadata_only" ? t("sat_acqMetaOnly") : t("sat_acqUnknown")}
                </Badge>
              ) : (
                <Badge variant={p.approx ? "secondary" : "default"}>{p.approx ? t("map_approx") : t("map_verifiedCity")}</Badge>
              )}
              <span className="font-medium" dir="auto">{p.title}</span>
              <span className="ms-auto text-xs text-muted-foreground">{p.time ? formatDate(p.time, lang) : ""} · <span dir="ltr">{p.latitude.toFixed(3)}, {p.longitude.toFixed(3)}</span></span>
            </Card>
          ))}
        </div>
      )}
      {/* Batch 60: side live window for camera points / floating previews */}
      <CameraViewer camera={viewingCam} onClose={() => setViewingCam(null)} />
    </div>
  );
}