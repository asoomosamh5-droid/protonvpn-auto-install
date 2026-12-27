"""Batch 17 (FULL WALL): the user reviewed every page after Batch 16 and
found only slight changes — the dashboard was still a scrolling page,
the Yemen rail empty (Batch 16's region_class condition against NULL
production values), every YouTube embed "unavailable", the search page
a void, and broken publisher thumbnails everywhere. Batch 17 makes the
whole platform the reference shape:

- Dashboard = fixed viewport-height ops wall on xl (theater bar, flex
  main row with internal rail scroll, bottom mosaic) — no page scroll.
- Compact map: Arabian-Peninsula framing, darkened canvas filter,
  solid glowing clusters.
- Live TV (page + dashboard): click-to-load branded posters; iframes
  mount on demand only; direct YouTube /live link always present.
- Search page opens on the operating picture (latest flash + theater
  presets) instead of a void.
- News thumbnails collapse to placeholders when the image fails.

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_fixed_viewport_ops_wall():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:h-[calc(100dvh-124px)]" in dash  # Batch 19: measured shell offset
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float  # Batch 19: floating rails over the map
    assert 'className="order-1 surface-card mil-panel flex h-[440px]' in dash  # map fills the area
    assert 'className="min-h-0 flex-1"' in dash  # flash rail stretches, scrolls inside


def test_yemen_rail_not_emptied_by_region_class():
    dash = _read("src/app/dashboard/page.tsx")
    # Batch 23: region door is a UNION source in fetchYemenClean, not a gate.
    assert 'region_class: "yemen", sort: "date_desc", size: 100' in dash
    assert 'country_code: "YE"' in dash
    assert dash.count("filter(yemenClean)") == 1  # Batch 23: single shared fetchYemenClean filter
    page = _read("src/app/yemen/page.tsx")
    assert "region_class" not in page


def test_compact_map_framing_and_mood():
    m = _read("src/components/feed/intel-map.tsx")
    assert "compact ? [40, 29]" in m  # Arabian Peninsula framing
    assert "[filter:brightness" not in m  # Batch 18: filter blacked out the map; CARTO dark instead
    assert '"rgba(34,211,238,0.30)"' in m  # solid glow clusters


def test_live_click_to_load_posters():
    dash = _read("src/app/dashboard/page.tsx")
    assert "liveVideoId" in dash  # Batch 40 resolver state
    assert "CLICK TO PLAY LIVE" in dash
    assert "setLiveVideoId(undefined)" in dash  # Batch 40: switching channel resets the poster
    tv = _read("src/components/feed/live-tv.tsx")
    assert "resolveLiveStream" in tv  # Batch 40 resolver flow
    assert "youtube.com/channel/${ch.channelId}/live" in tv


def test_search_page_opens_on_operating_picture():
    page = _read("src/app/search/page.tsx")
    assert "loadQuick" in page
    assert "{ is_breaking: true }" in page
    assert '{ country_code: "YE" }' in page
    assert "mil-panel" in page


def test_thumbnails_collapse_when_broken():
    card = _read("src/components/feed/news-card.tsx")
    assert "imgOk" in card
    assert "onError={() => setImgOk(false)}" in card
    dash = _read("src/app/dashboard/page.tsx")
    assert "e.currentTarget.style.display" in dash  # NewsRow + guard
    cams = _read("src/app/cameras/page.tsx")
    assert "AuthedImg" in cams  # Batch 41: blob imgs render nothing on failure
