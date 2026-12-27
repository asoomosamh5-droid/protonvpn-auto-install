"""Batch 31 (PANEL DOCK): the Batch 30 screenshot had the globe
covering the screen, but the three bottom windows (LIVE NEWS /
LIVE WEBCAMS / AI INSIGHTS) ballooned over it. User directive:
those windows should become small buttons on the side of the map;
clicking a button floats its window over the map in a suitable
place.

Batch 31: dock state openPanel (exclusive toggle, default null =
clean globe); three 44px icon buttons docked at the map's left
edge (left-[324px], just inside the status rail, xl only);
panels become xl:fixed popups when their button is active
(live: right-of-center 440x470; cams: centered 720x420; insights:
left-of-center 390x500) and xl:hidden otherwise. Below xl the
stacked mosaic is unchanged (dock hidden, panels always shown).

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_dock_state_and_buttons():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'const [openPanel, setOpenPanel] = useState<"live" | "cams" | "insights" | "intel" | "status" | null>(null);' in dash  # Batch 32: five panels
    assert "setOpenPanel((cur) => (cur === key ? null : key))" in dash
    assert "absolute left-3 top-1/2 z-40 hidden" in dash  # Batch 32: screen-edge dock


def test_panels_float_when_open_hidden_when_closed():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-auto xl:max-h-[calc(100dvh-282px)] xl:w-[440px]' in dash  # Batch 38 beside dock  # Batch 36
    assert 'xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-[420px] xl:max-h-[calc(100dvh-282px)] xl:w-[720px]' in dash  # Batch 39 dock column  # Batch 36
    assert 'xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-auto xl:max-h-[calc(100dvh-282px)] xl:w-[390px]' in dash  # Batch 37 left column
    assert dash.count(": \"xl:hidden\"") == 5  # Batch 32: trio + both rails
