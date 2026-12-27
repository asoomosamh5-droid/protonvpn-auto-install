"""Batch 18 (ROOT FIX): the Yemen rail kept surfacing world/sports news
(Punch Nigeria, Fox News, Japan Times) despite three rounds of UI-side
filtering. Root cause found in geo matching: `match_country_in_text`
tested the 2-letter country CODE as a raw substring — "ye" matched
inside "yesterday/years", "in" inside half of English — so any article
naming no full country inherited an arbitrary country (in production,
YE). Fix: short names (incl. codes) require clean word boundaries via
_city_name_hit; codes are excluded from the entity index; the match
fingerprint is exposed (geo_matched_country) so the UI can drop
pre-fix artifacts. Also: keyless CARTO dark basemap (near-black
landmass like the reference displays) replaces flat Esri gray, the
Batch 17 canvas-darkening filter (which blacked out the map) is
removed, and the dashboard goes full-bleed with a slimmer bottom strip.

Isolated tests; the matcher tests need no DB.
"""

from pathlib import Path
from types import SimpleNamespace as NS

BACKEND = Path(__file__).resolve().parent.parent
FRONTEND = BACKEND.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def _countries():
    return [
        NS(code="YE", name_en="Yemen", name_ar="اليمن"),
        NS(code="NG", name_en="Nigeria", name_ar="نيجيريا"),
        NS(code="US", name_en="United States", name_ar="الولايات المتحدة"),
        NS(code="IN", name_en="India", name_ar="الهند"),
    ]


def test_country_code_no_longer_matches_inside_words():
    from app.services.geo import match_country_in_text

    # The production pollution pattern: no country named, "ye" inside words.
    assert match_country_in_text(
        "I battled poultry losses put my brother through university yesterday",
        _countries(),
    ) is None
    # "in" inside ordinary English must not yield India either.
    assert match_country_in_text(
        "Reading the news in the morning briefing", _countries()
    ) is None


def test_country_names_still_match():
    from app.services.geo import match_country_in_text

    m = match_country_in_text("Protests erupt in Sanaa as Yemen rallies", _countries())
    assert m is not None and m[0].code == "YE"
    m = match_country_in_text("آخر أخبار اليمن اليوم من عدن", _countries())
    assert m is not None and m[0].code == "YE"
    m = match_country_in_text("The Nigerian league resumes this weekend", _countries())
    assert m is None or m[0].code == "NG"


def test_country_codes_never_match_free_text():
    from app.services.geo import match_country_in_text

    # Codes collide with English function words ("in", "us") — even a
    # standalone acronym is not a reliable text signal; names are.
    assert match_country_in_text("YE officials confirmed the report", _countries()) is None
    assert match_country_in_text("US officials confirmed the report", _countries()) is None


def test_geo_fingerprint_exposed_by_api():
    schema = (BACKEND / "app/schemas/news.py").read_text(encoding="utf-8")
    assert "geo_matched_country" in schema
    api = (BACKEND / "app/api/v1/news.py").read_text(encoding="utf-8")
    assert 'geo_matched_country=((article.article_metadata or {}).get("geo")' in api


def test_frontend_drops_code_substring_artifacts():
    dash = _read("src/app/dashboard/page.tsx")
    assert "function yemenClean" in dash
    assert "geo_matched_country" in dash
    assert dash.count("filter(yemenClean)") == 1  # Batch 23: rail+hero share fetchYemenClean
    feed = _read("src/components/feed/news-feed.tsx")
    assert "geo_matched_country" in feed  # preset guard v2


def test_dark_landmass_basemap_and_no_canvas_filter():
    m = _read("src/components/feed/intel-map.tsx")
    assert "tiles.openfreemap.org/styles/dark" in m  # Batch 19: CARTO key-walled in production browser
    assert "[filter:brightness" not in m  # Batch 17 blackout filter removed
    assert "min-h-[420px]" not in m  # legend no longer clipped by forced height


def test_full_bleed_wall_and_slimmer_strip():
    dash = _read("src/app/dashboard/page.tsx")
    assert 'className="flex w-full flex-col gap-3 p-2.5' in dash
    assert "max-w-[1700px]" not in dash
    assert 'h-[128px]' in dash  # Batch 22: slimmer strip, globe dominates
