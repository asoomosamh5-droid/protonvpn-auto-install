"""Batch 5 (radical development, phase 1): auto-translation pipeline
decisions, Arabic detection, Yemeni gazetteer coverage, seed integrity.

Isolated tests only — no DB, no network.
"""

import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent


def test_looks_arabic():
    from app.ai.analysis import looks_arabic

    assert looks_arabic("انفجار كبير في العاصمة صنعاء اليوم")
    assert not looks_arabic("A huge explosion hit the capital today")
    assert not looks_arabic("")
    assert not looks_arabic(None)


def test_auto_translate_target():
    from app.ai.jobs import auto_translate_target

    assert auto_translate_target("en", "Hello world", "") == "ar"
    assert auto_translate_target("fa", "خبر", "") == "ar"
    assert auto_translate_target("ar", "خبر عربي", "") is None
    assert auto_translate_target("ar-EG", "خبر", "") is None
    # Unknown declared language: deterministic script detection decides.
    assert auto_translate_target(None, "خبر عربي عاجل من صنعاء", "") is None
    assert auto_translate_target(None, "Breaking news from the capital", "") == "ar"
    assert auto_translate_target("", "", "") == "ar"


def test_gazetteer_yemeni_cities():
    from app.services.geo import match_city_in_text

    cases = {
        "انفجار ضخم في صنعاء اليوم": ("صنعاء", "YE"),
        "غارات على مدينة تعز": ("تعز", "YE"),
        "قصف في الحديدة": ("الحديدة", "YE"),
        "مظاهرات في المكلا": ("المكلا", "YE"),
        "معارك قرب مأرب": ("مأرب", "YE"),
        "إطلاق نار في عدن القديمة": ("عدن", "YE"),
        "Aden port resumes work": ("عدن", "YE"),
        "Fighting in Taiz intensifies": ("تعز", "YE"),
        "Clashes near Marib city": ("مأرب", "YE"),
    }
    for text, (name, code) in cases.items():
        hit = match_city_in_text(text)
        assert hit is not None, text
        assert hit["name_ar"] == name, (text, hit)
        assert hit["country_code"] == code, (text, hit)


def test_gazetteer_short_name_boundaries():
    from app.services.geo import match_city_in_text

    # "إب" (Ibb) must match standalone but not inside unrelated words.
    hit = match_city_in_text("اشتباكات في إب اليوم")
    assert hit is not None and hit["name_ar"] == "إب", hit
    hit2 = match_city_in_text("كتاب جديد يتناول الاقتصاد العالمي")
    assert hit2 is None or hit2["name_ar"] != "إب", hit2


def test_seed_sources_integrity():
    text = (BACKEND / "seed_sources.py").read_text(encoding="utf-8")
    entries = re.findall(r'(?<![A-Za-z0-9_])_rss\(\s*"([^"]+)",\s*"([^"]+)",\s*"([a-z]+)"', text)
    assert len(entries) >= 100
    urls = [u for _, u, _ in entries]
    assert len(urls) == len(set(urls)), "duplicate feed urls in seed"
    assert all(u.startswith("https://") for u in urls)
    names = {n for n, _, _ in entries}
    # Verified-live additions present; decommissioned feeds absent.
    assert "RT Arabic" in names and "Al Watan (Saudi)" in names
    assert "Saba News" not in names
    assert not any("feeds.reuters.com" in u or ("sabanews.net" in u and "site%3A" not in u) for u in urls)  # Batch 90: GN site: query allowed, direct feed stays retired
    assert "https://aawsat.com/feed" in urls  # verified successor path
