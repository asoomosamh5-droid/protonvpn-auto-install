"""Batch 9: live TV page, HK camera official coordinates, Arabic-first
breaking ticker, map deep-link fallback, search pagination/debounce.

Backend-decidable parts are tested here; frontend rendering is proven
by `npm run build` + Jest. Isolated — no DB, no network.
"""

import importlib.util
import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def _load_seed_sources():
    spec = importlib.util.spec_from_file_location(
        "seed_sources_b9", BACKEND / "seed_sources.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_hk_cameras_carry_official_coordinates():
    mod = _load_seed_sources()
    assert len(mod.CAMERAS) == 21  # Batch 43: 11 HK snapshots + 10 Caltrans HLS
    for cam in [c for c in mod.CAMERAS if c["country_code"] == "HK"]:  # Batch 43: HK subset
        lat, lng = cam["latitude"], cam["longitude"]
        assert lat is not None and lng is not None, cam["provider_camera_id"]
        # Hong Kong bounding box (TD published coordinates).
        assert 22.1 <= lat <= 22.6, cam
        assert 113.8 <= lng <= 114.6, cam
    coords = {(c["latitude"], c["longitude"]) for c in mod.CAMERAS if c["country_code"] == "HK"}
    assert len(coords) == 11
    # Spot-check two published values from the TD locations XML.
    by_id = {c["provider_camera_id"]: c for c in mod.CAMERAS}
    assert by_id["hk-h429f"]["latitude"] == 22.24845
    assert by_id["hk-h429f"]["longitude"] == 114.1505
    assert by_id["hk-sm936f"]["latitude"] == 22.376537


def test_seeder_reconciles_coordinates_onto_existing_rows():
    text = (BACKEND / "seed_sources.py").read_text(encoding="utf-8")
    assert 'latitude=cam.get("latitude")' in text
    assert "existing.latitude = cam[\"latitude\"]" in text


def test_breaking_ticker_prefers_stored_arabic_title():
    text = _read("src/components/feed/breaking-ticker.tsx")
    assert "a.title_ar" in text
    assert "mainTitle" in text
    # Manual translate button must not show when a stored title exists.
    assert "!storedTitle" in text


def test_live_tv_page_and_nav():
    comp = _read("src/components/feed/live-tv.tsx")
    assert "www.youtube.com/embed/${" in comp  # Batch 40 by-id embeds
    ids = set(re.findall(r"UC[A-Za-z0-9_-]{22}", comp))
    assert len(ids) >= 5
    page = _read("src/app/live/page.tsx")
    assert "LiveTv" in page
    shell = _read("src/components/layout/app-shell.tsx")
    assert 'href: "/live"' in shell
    assert "nav_live_tv" in shell


def test_map_deeplink_falls_back_to_article_fetch():
    text = _read("src/components/feed/intel-map.tsx")
    assert "deepLinkTriedRef" in text
    assert "api.getNewsDetail(aid)" in text
    assert "a.location?.latitude" in text


def test_search_pagination_and_debounce():
    text = _read("src/app/search/page.tsx")
    assert "useDebounced" in text
    assert "InfiniteSentinel" in text and 't("previous")' not in text  # Batch 89: continuous scroll, no page flipping
    # Broken total-pages display is gone.
    assert "Math.ceil(results.length / size)" not in text
    # Row keys are unique across scopes.
    assert '`${r.kind ?? "item"}-${r.id}`' in text


def test_live_i18n_keys_both_languages():
    i18n = _read("src/lib/i18n.tsx")
    for key in ["nav_live_tv", "live_subtitle", "live_officialNote", "live_openOnYouTube"]:
        assert i18n.count(f"{key}:") >= 2, key
