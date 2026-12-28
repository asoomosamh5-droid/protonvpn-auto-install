"""Batch 15 (OPS WALL): Gotham/World-Monitor-style command mosaic —
HUD panels with corner brackets, big central TAC MAP, intel rail
with segmented filters, flash traffic, live broadcast switcher,
real surveillance snapshots, indicator charts, DEFCON-style chip.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_hud_utilities_and_glow():
    css = _read("src/app/globals.css")
    assert ".chamfer" in css
    assert ".scanlines" in css
    assert "hsl(var(--primary) / 0.22)" in css  # border-glow


def test_defcon_style_readiness_chip():
    shell = _read("src/components/layout/app-shell.tsx")
    assert '"READY"' in shell
    assert '"FAULT"' in shell
    assert "tracking-[0.25em]" in shell


def test_ops_wall_layout_and_panels():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px]" in dash  # Batch 38 dock-adjacent  # Batch 36 rail clearance  # Batch 32 dock popup  # Batch 30 full-bleed float  # Batch 16 proportions
    assert "function HudPanel" in dash
    assert "mil-panel" in dash
    assert "chamfer" in dash
    assert "dash_flash" in dash
    assert "dash_webcams" in dash
    assert "dash_indicators" in dash


def test_live_switcher_and_real_cameras():
    dash = _read("src/app/dashboard/page.tsx")
    assert "liveIdx" in dash
    assert "www.youtube.com/embed/${liveVideoId}" in dash  # Batch 40 by-id player
    assert "getCameras({ enabled_only: true, size: 100 })" in dash  # Batch 47 full first hundred
    assert "AuthedImg" in dash  # Batch 41 proxied snapshots
    assert "camTick" not in dash  # Batch 39: busting throttled to black


def test_batch15_i18n_keys_bilingual():
    i18n = _read("src/lib/i18n.tsx")
    for key in ["dash_flash", "dash_webcams", "dash_indicators"]:
        assert i18n.count(f"{key}:") >= 2, key
    for value in ["البلاغات العاجلة", "كاميرات المراقبة", "المؤشرات والأنظمة"]:
        assert f'"{value}"' in i18n, value
    assert '"Flash Traffic"' in i18n
