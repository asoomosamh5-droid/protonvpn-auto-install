"""Batch 39 (CAMS + LIVE FIXES): user screenshots showed three
defects — (1) the cameras window still opened CENTERED while
every other dock window hugs the left column; (2) camera images
inside the popup rendered black (alt text only): the popup
cache-busted every snapshot URL with a unique ?v= stamp each
minute, which the HK TD origin throttles to black, while the
/cameras page with raw URLs kept working; (3) every clicked
live channel embed showed "This video is unavailable" even for
24/7 channels verified live (sandbox check: channel /live
pages resolve with live videoIds; the IDs are correct) — the
youtube-nocookie embed host is the failing layer. Fixes: cams
joins the dock column (all five windows uniform); popup images
use raw source_url + lazy + onError-hide like the working
/cameras page (camTick/bust removed); embeds switch to the
canonical www.youtube.com host and the open-on-YouTube fallback
becomes a proper button.

Static-contract tests (isolated). Live proof is the production
build + Jest run alongside this file.
"""

from pathlib import Path

FRONTEND = Path(__file__).resolve().parent.parent.parent / "frontend"


def _read(rel: str) -> str:
    return (FRONTEND / rel).read_text(encoding="utf-8")


def test_cams_in_dock_column_and_raw_images():
    dash = _read("src/app/dashboard/page.tsx")
    assert "xl:fixed xl:left-[60px] xl:top-[206px] xl:z-30 xl:h-[420px]" in dash
    assert "camTick" not in dash  # Batch 39: busting removed
    assert "<AuthedImg cameraId={c.id}" in dash  # Batch 41 proxied snapshots
    assert "createObjectURL" in _read("src/components/feed/authed-img.tsx")  # Batch 41 blob render


def test_live_embeds_canonical_host():
    dash = _read("src/app/dashboard/page.tsx")
    comp = _read("src/components/feed/live-tv.tsx")
    assert "www.youtube.com/embed/${liveVideoId}" in dash  # Batch 40
    assert "www.youtube.com/embed/${" in comp  # Batch 40
    assert "youtube-nocookie" not in dash
    assert "youtube-nocookie" not in comp
    assert "border border-primary/40 bg-primary/10" in comp  # fallback button
