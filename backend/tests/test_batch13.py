"""Batch 13 (Gotham-grade tactical UI): ice-cyan identity, sharp
corners, Zulu clock + classification strip, operational tab names,
big tactical map dashboard with segmented intel filters.

Static-contract tests (isolated, same style as batches 5-12).
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_gotham_tokens_and_sharp_corners():
    css = _read("src/app/globals.css")
    assert "--primary: 198" in css
    assert "--radius: 0.25rem" in css
    assert "border-radius: 0.375rem" in css  # flat tactical surfaces
    assert ".hero-yemen" in css
    tw = _read("tailwind.config.ts")
    assert '"2xl": "0.5rem"' in tw
    assert 'xl: "0.375rem"' in tw


def test_military_shell_zulu_and_classification():
    shell = _read("src/components/layout/app-shell.tsx")
    assert "ZULU" in shell
    assert 'timeZone: "UTC"' in shell
    assert "UNCLASSIFIED" in shell
    # Sharp rail icon boxes (no soft rounded-2xl rail items left).
    assert "rounded-[4px]" in shell
    assert "rounded-[3px]" in shell


def test_operational_tab_names():
    i18n = _read("src/lib/i18n.tsx")
    for value in ["مركز القيادة", "الموجز", "مسارح العمليات",
                  "خريطة تكتيكية", "المسرح الأول — اليمن", "التحليل والاستهداف"]:
        assert f'"{value}"' in i18n, value
    for value in ["Command Center", "Intel Feed", "Theaters", "Tac Map"]:
        assert f'"{value}"' in i18n, value


def test_dashboard_big_tac_map_and_segmented_filters():
    dash = _read("src/app/dashboard/page.tsx")
    assert "IntelMap" in dash
    assert "GLOBAL SITUATION" in dash  # Batch 20 header
    assert "dash_open_tacmap" in dash
    assert "dash_all_yemen" in dash
    assert "grid-cols-3" in dash  # segmented filter control
    assert "overflow-y-auto" in dash  # scrollable intel list
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float  # Batch 19 floating wall


def test_flat_sharp_primitives():
    button = _read("src/components/ui/button.tsx")
    assert "bg-gradient-to-b from-primary" not in button
    badge = _read("src/components/ui/badge.tsx")
    assert "rounded-[2px]" in badge
    ph = _read("src/components/ui/page-header.tsx")
    assert "rounded-[4px]" in ph
    card = _read("src/components/feed/news-card.tsx")
    assert "font-mono text-[11px]" in card
    assert "border-t-red-500/80" in card
