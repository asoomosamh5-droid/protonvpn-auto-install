"""Batch 23 (GLOBE API TRUTH): the Batch 22 screenshot's diagnostic
chip read `...pointLng(...).poi... is not a function` — truncated by
a max-width chip, but enough: Batch 21/22 called globe.gl-style
methods that do not exist in three-globe 2.42.4 (`pointLabel`,
`arcStrokeWidth`, `labelDotColor`), hidden from the compiler by an
`any`-typed globe ref. Verified against the installed package's
.d.ts + dist JS: all three are absent; the real names are
`arcStroke`, no pointLabel at all, and `labelIncludeDot` (dot takes
the label color). Also wires the documented `setPointOfView(camera)`
per frame, types the ref so wrong names fail the build, unwraps the
diagnostic chip (no truncation), and fixes Yemen starvation v3:
region_class derives from the SOURCE country, so world-agency Yemen
stories were rejected — the guard now lets an assigned country=YE
win, gates region only for country-less rows, rescues bare-code
rows only with a corroborating Yemen city location, and both hero
and rail share one merged fetch (country door + region door).

Static-contract tests (isolated). Live proof is the production build
+ Jest run alongside this file — the typed ref means the build
itself now proves every chained method exists in the .d.ts.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_no_phantom_globe_methods_remain():
    g = _read("src/components/feed/globe-map.tsx")
    assert ".pointLabel(" not in g
    assert ".arcStrokeWidth(" not in g
    assert ".labelDotColor(" not in g


def test_real_242_api_and_typed_ref():
    g = _read("src/components/feed/globe-map.tsx")
    assert ".arcStroke(0.35)" in g
    assert ".labelIncludeDot(true)" in g
    assert "globe.setPointOfView(camera)" in g
    assert "useRef<InstanceType<typeof ThreeGlobe> | null>" in g


def test_diagnostic_chip_never_truncates_reason():
    dash = _read("src/app/dashboard/page.tsx")
    assert "max-w-[420px] truncate" not in dash
    assert "break-words" in dash


def test_yemen_guard_v3_country_wins_region_gatesless_only():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'if (!a.country && a.region_class && a.region_class !== "yemen") return false;' in dash
    assert "corroborated" in dash


def test_yemen_shared_merged_fetch():
    dash = _read("src/app/dashboard/page.tsx")
    assert "async function fetchYemenClean()" in dash
    assert 'api.getNews({ region_class: "yemen", sort: "date_desc", size: 100 })' in dash
    assert "setYemenHero(y.slice(0, 20))" in dash
