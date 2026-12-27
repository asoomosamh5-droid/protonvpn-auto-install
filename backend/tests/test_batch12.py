"""Batch 12 (radical UI): Yemen-first slim rail + "More" drawer,
Yemen spotlight + on-demand news dashboard, violet identity,
restyled PageHeader and NewsCard.

Static-contract tests (same isolated style as batches 5-11).
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_yemen_is_first_primary_nav_item():
    shell = _read("src/components/layout/app-shell.tsx")
    yemen = shell.find('href: "/yemen"')
    dash = shell.find('href: "/dashboard"')
    news = shell.find('href: "/news"')
    assert yemen > 0 and dash > 0 and news > 0
    assert yemen < dash < news  # Yemen, then Home, then News
    assert '["/yemen", "/news", "/live"]' in shell  # Batch 33: breaking out of sidebar


def test_reduced_tabs_secondary_in_more_drawer():
    shell = _read("src/components/layout/app-shell.tsx")
    # Drawer groups carry the secondary surfaces (Batch 12 keys).
    for key in ["nav_more", "nav_more_regions", "nav_more_analysis", "nav_more_system"]:
        assert f'key: "{key}"' in shell or f't("{key}")' in shell, key
    assert "drawerOpen" in shell
    assert "LayoutGrid" in shell  # the "More" affordance icon
    # Old five-group sidebar is gone.
    assert "nav_g_command_center" not in shell
    assert "NAV_GROUPS" not in shell


def test_dashboard_yemen_spotlight_and_on_demand():
    dash = _read("src/app/dashboard/page.tsx")
    assert "hero-yemen" in dash
    assert "YEMEN OPS" in dash  # Batch 13 situation-bar label
    assert "dash_on_demand" in dash
    assert 'country_code: "YE"' in dash
    assert "is_breaking: true" in dash
    assert 'region_class: "middle_east"' in dash
    assert 'region_class: "international"' in dash
    assert "listBookmarks" in dash
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float  # Batch 19 floating wall  # Batch 13 rail
    assert "dash_webcams" in dash  # Batch 15 bottom mosaic


def test_violet_identity_and_surfaces():
    # Batch 13 supersedes the violet hue with Gotham ice-cyan (198).
    css = _read("src/app/globals.css")
    assert "--primary: 198" in css
    assert ".hero-yemen" in css
    assert "drawer-in" in css
    assert ".surface-card" in css


def test_page_header_and_news_card_restyled():
    ph = _read("src/components/ui/page-header.tsx")
    assert "text-3xl font-black" in ph
    card = _read("src/components/feed/news-card.tsx")
    assert "text-base font-extrabold" in card
    assert "h-44 w-full" in card
    assert "surface-card" in card


def test_batch12_i18n_keys_bilingual():
    i18n = _read("src/lib/i18n.tsx")
    for key in [
        "nav_more", "nav_more_regions", "nav_more_analysis", "nav_more_system",
        "dash_yemen_kicker", "dash_yemen_sub", "dash_on_demand", "dash_live_now",
    ]:
        assert i18n.count(f"{key}:") >= 2, key
