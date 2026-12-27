"""Batch 8: UI refresh — navigation coverage, mobile bottom bar,
shared PageHeader adoption, responsive dashboard, i18n keys, and
the unified surface styling.

Static-contract tests (same style as batches 5-7): the real proof is
`npm run build` + Jest, run alongside this file in CI/manual checks.
Isolated — no DB, no network.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_shell_exposes_all_core_sections():
    shell = _read("src/components/layout/app-shell.tsx")
    for href in [
        "/dashboard", "/map", "/news", "/news?bookmarks=1",  # Batch 33: /breaking out of nav
        "/search", "/yemen", "/middle-east", "/world", "/cameras",
        "/social", "/media", "/satellite", "/ai", "/threats", "/alerts",
        "/notifications", "/reports", "/correlations", "/entities",
        "/timeline", "/sources", "/json-sources", "/system-health",
        "/admin/users", "/admin/audit", "/settings",
    ]:
        assert f'href: "{href}"' in shell, href


def test_mobile_bottom_navigation_and_search_shortcut():
    shell = _read("src/components/layout/app-shell.tsx")
    assert 'MOBILE_PRIMARY_HREFS' not in shell  # hrefs live in the map below
    # Batch 12: Yemen first on mobile too (was dashboard/news/map/social/cameras).
    assert '["/yemen", "/news", "/live"]' in shell  # Batch 33: breaking out of sidebar
    assert "fixed inset-x-0 bottom-0" in shell
    assert "pb-[env(safe-area-inset-bottom)]" in shell
    # Ctrl/Cmd+K focuses global search.
    assert "ctrlKey" in shell and "metaKey" in shell
    assert 'e.key.toLowerCase() === "k"' in shell
    # Free-tier note + breadcrumb group label rendered.
    assert 't("ui_free_tier")' in shell
    assert "activeGroup" in shell


def test_page_header_adopted_by_section_pages():
    component = _read("src/components/ui/page-header.tsx")
    assert "export function PageHeader" in component
    for rel in [
        "src/app/news/page.tsx",
        "src/app/breaking/page.tsx",
        "src/app/yemen/page.tsx",
        "src/app/middle-east/page.tsx",
        "src/app/world/page.tsx",
        "src/app/events/page.tsx",
        "src/app/cameras/page.tsx",
        "src/app/search/page.tsx",
        "src/app/satellite/page.tsx",
    ]:
        text = _read(rel)
        assert "PageHeader" in text, rel
        assert 'from "@/components/ui/page-header"' in text, rel


def test_dashboard_is_responsive_with_map_first_on_mobile():
    # Batch 12 supersedes the Batch 8 dashboard: Yemen spotlight first,
    # on-demand news filters, two-column main/rail arrangement.
    dash = _read("src/app/dashboard/page.tsx")
    assert "grid-cols-1" in dash
    # Batch 13: tactical map-first grid supersedes Batch 12's rail.
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float  # Batch 19 floating wall
    assert "YEMEN OPS" in dash
    assert 'country_code: "YE"' in dash
    assert "is_breaking: true" in dash
    assert 'region_class: "middle_east"' in dash
    assert "listBookmarks" in dash


def test_new_i18n_keys_exist_in_both_languages():
    i18n = _read("src/lib/i18n.tsx")
    for key in [
        "ui_free_tier", "ui_free_tier_note", "ui_searchShortcut",
        "page_cameras_subtitle", "page_breaking_subtitle",
        "page_yemen_subtitle", "page_middle_east_subtitle",
        "page_world_subtitle", "page_search_subtitle",
        "dash_openLiveMap", "dash_openCameras", "dash_openSocial",
        "dash_openYemen",
    ]:
        assert i18n.count(f"{key}:") >= 2, key


def test_unified_surface_and_reduced_motion_styles():
    css = _read("src/app/globals.css")
    assert ".surface-card" in css
    assert ".chip" in css
    assert "prefers-reduced-motion" in css
    # Mobile map controls stay clear of the bottom navigation bar.
    assert "maplibregl-ctrl-bottom-right" in css


def test_feeds_use_surface_cards():
    for rel in [
        "src/components/feed/news-feed.tsx",
        "src/components/feed/news-card.tsx",
        "src/components/feed/social-feed.tsx",
        "src/components/feed/states.tsx",
    ]:
        assert "surface-card" in _read(rel), rel


def test_cameras_page_shows_source_names_and_stats():
    page = _read("src/app/cameras/page.tsx")
    assert "srcItems.find" in page
    assert "page_cameras_subtitle" in page
    assert 't("src_stateActive")' in page
