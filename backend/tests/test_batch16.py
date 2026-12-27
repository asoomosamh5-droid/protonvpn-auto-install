"""Batch 16 (REFERENCE WALL): the user rejected the Batch 15 render —
satellite basemap everywhere, the full-page map's heavy chrome inside
the dashboard, a half-empty flash column, an unavailable live embed,
and non-Yemen headlines in the Yemen rail. Root causes fixed here:

- basemap default was "satellite" (and the theme-follow effect forced
  satellite on the dark UI) -> dark tactical basemap by default
  everywhere; satellite remains one click away in the toggle.
- IntelMap gains a `compact` mode for the ops wall: dark base, slim
  overlay (basemap + layers only), slim detail card, no counts row,
  no unlocated/cluster dump cards.
- Clusters render as cyan holographic discs (World Monitor reference)
  instead of opaque olive blobs.
- Dashboard: compact map with legend strip, flash rail stretches to
  fill its column, live panel carries a direct source fallback link.
- Yemen purity: country_code + region_class server-side plus a
  client-side country guard in the dashboard rails and NewsFeed, so a
  miscategorised source can never leak world/sports news into Yemen.

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_dark_basemap_is_the_default():
    m = _read("src/components/feed/intel-map.tsx")
    assert 'useState<BasemapKind>("dark")' in m
    assert 'useState<BasemapKind>("satellite")' not in m
    assert 'resolvedTheme === "light" ? "light" : "dark"' in m


def test_cyan_holographic_clusters():
    m = _read("src/components/feed/intel-map.tsx")
    assert '"rgba(34,211,238,0.30)"' in m  # Batch 17: solid glow (was 0.16)
    assert '"circle-stroke-color": "#22d3ee"' in m
    assert '"#171a14"' not in m  # opaque olive cluster fill is gone


def test_compact_ops_wall_map_mode():
    m = _read("src/components/feed/intel-map.tsx")
    assert "compact?: boolean" in m
    assert "!compact && counts" in m  # no counts-badge row in the wall
    assert "showSatellites && !compact" in m  # no satellite filter block
    assert 'compact ? "hidden"' in m  # advanced selects stay on /map


def test_dashboard_uses_compact_map_with_legend():
    dash = _read("src/app/dashboard/page.tsx")
    assert "<IntelMap compact overlayClassName=" in dash  # Batch 20: layers offset past rail
    assert 'background: "#d64545"' in dash  # Batch 20 legend: alert levels
    assert 'background: "#f59e0b"' in dash  # events dot retained
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float
    # Flash column stretches to fill; no dead void above the status card
    assert 'className="min-h-0 flex-1 overflow-y-auto px-2.5 py-1"' in dash
    assert 'className="mt-auto"' not in dash


def test_live_panel_has_source_fallback():
    dash = _read("src/app/dashboard/page.tsx")
    assert "youtube.com/channel/${liveCh.channelId}/live" in dash


def test_yemen_rail_purity():
    dash = _read("src/app/dashboard/page.tsx")
    # Batch 17 supersession: the region_class="yemen" condition emptied the
    # rail against production data (older articles carry NULL region_class).
    # country_code=YE + the client guard below carry purity alone.
    # Batch 23: region_class returns ONLY as a secondary merged door in
    # fetchYemenClean (union with the country door, never a sole gate).
    assert 'region_class: "yemen", sort: "date_desc", size: 100' in dash
    assert 'country_code: "YE"' in dash
    # Client-side guard on both Yemen rails (hero + filter rail)
    assert dash.count("filter(yemenClean)") == 1  # Batch 23: single shared fetchYemenClean filter


def test_yemen_page_and_feed_guard():
    page = _read("src/app/yemen/page.tsx")
    assert 'preset={{ country_code: "YE" }}' in page  # Batch 17: no region_class condition
    feed = _read("src/components/feed/news-feed.tsx")
    assert "Preset-country purity" in feed
    assert "a.country.code?.toUpperCase() !== code" in feed  # Batch 18 guard v2
