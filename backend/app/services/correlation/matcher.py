"""Event Correlation Matcher — pure, testable spatial + temporal matching.

No DB dependencies. All data passed explicitly. Follows PART 5 spec:
- Spatial: verified location proximity (km) with confidence tiers
- Temporal: article published_at vs. event start_at (never substitutes timestamps)
- Combined confidence: VERY_HIGH, HIGH, MEDIUM, LOW, INSUFFICIENT, REJECTED
"""

from datetime import datetime, timezone
from math import radians, cos, sin, asin, sqrt
from typing import Optional, Tuple


# ---- Distance ----

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> Optional[float]:
    """Great-circle distance in km between two WGS84 points."""
    if lat1 is None or lon1 is None or lat2 is None or lon2 is None:
        return None
    lat1, lon1, lat2, lon2 = map(radians, [lat1, lon1, lat2, lon2])
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    c = 2 * asin(sqrt(a))
    return 6371.0 * c


# ---- Confidence Levels ----

def spatial_confidence(
    article_lat: Optional[float], article_lon: Optional[float],
    event_lat: Optional[float], event_lon: Optional[float],
    max_km: float = 500.0
) -> str:
    """Spatial confidence tier based on distance between verified locations."""
    dist = haversine_km(article_lat, article_lon, event_lat, event_lon)
    if dist is None:
        return "INSUFFICIENT"
    if dist <= 20:
        return "VERY_HIGH"
    if dist <= 50:
        return "HIGH"
    if dist <= 200:
        return "MEDIUM"
    if dist <= 500:
        return "LOW"
    return "INSUFFICIENT"


def temporal_confidence(
    article_published: Optional[datetime],
    event_start: Optional[datetime],
    window_hours: float = 48.0
) -> str:
    """Temporal confidence tier based on |article published_at - event start_at|."""
    if article_published is None or event_start is None:
        return "INSUFFICIENT"
    diff_hours = abs((article_published - event_start).total_seconds()) / 3600.0
    if diff_hours <= 6:
        return "VERY_HIGH"
    if diff_hours <= 24:
        return "HIGH"
    if diff_hours <= 48:
        return "MEDIUM"
    if diff_hours <= 168:  # 7 days
        return "LOW"
    return "INSUFFICIENT"


def combined_confidence(spatial: str, temporal: str) -> str:
    """Overall confidence per PART 5 spec combining spatial + temporal."""
    # Rank each: VERY_HIGH=4, HIGH=3, MEDIUM=2, LOW=1, INSUFFICIENT=0, REJECTED=-1
    rank = {"VERY_HIGH": 4, "HIGH": 3, "MEDIUM": 2, "LOW": 1, "INSUFFICIENT": 0, "REJECTED": -1}
    inv = {v: k for k, v in rank.items()}
    s = rank.get(spatial, 0)
    t = rank.get(temporal, 0)
    # REJECTED dominates everything
    if s == -1 or t == -1:
        return "REJECTED"
    # INSUFFICIENT dominates if either is INSUFFICIENT
    if s == 0 or t == 0:
        return "INSUFFICIENT"
    # Both VERY_HIGH → VERY_HIGH (handled above; everything else follows)
    if s != 4 and t != 4:
        pass  # not very high: fall through to max
    elif min(s, t) < 4:
        # One side is VERY_HIGH but the other is not → overall is HIGH
        return "HIGH"
    # The stronger side determines HIGH/MEDIUM/LOW
    overall = max(s, t)
    return inv[overall]


def compute_match_confidence(
    article_lat: Optional[float], article_lon: Optional[float],
    event_lat: Optional[float], event_lon: Optional[float],
    article_published: Optional[datetime],
    event_start: Optional[datetime],
    max_km: float = 500.0,
    window_hours: float = 48.0
) -> dict:
    """Full confidence breakdown for one article-event pair."""
    spatial = spatial_confidence(article_lat, article_lon, event_lat, event_lon, max_km)
    temporal = temporal_confidence(article_published, event_start, window_hours)
    overall = combined_confidence(spatial, temporal)
    return {
        "spatial": spatial,
        "temporal": temporal,
        "overall": overall,
        "distance_km": haversine_km(article_lat, article_lon, event_lat, event_lon),
        "time_diff_hours": (
            abs((article_published - event_start).total_seconds()) / 3600.0
            if article_published and event_start else None
        ),
    }


def match_reason(spatial: str, temporal: str) -> str:
    parts = []
    if spatial != "INSUFFICIENT":
        parts.append(f"spatial={spatial}")
    if temporal != "INSUFFICIENT":
        parts.append(f"temporal={temporal}")
    return "; ".join(parts) if parts else "no location or time data"


# ---- Bounding Box Intersection (for satellite/camera) ----

def bbox_intersection(bb1: dict, bb2: dict) -> bool:
    """Check if two WGS84 bboxes {west, south, east, north} properly intersect."""
    w1, s1, e1, n1 = bb1.get("west"), bb1.get("south"), bb1.get("east"), bb1.get("north")
    w2, s2, e2, n2 = bb2.get("west"), bb2.get("south"), bb2.get("east"), bb2.get("north")
    if w1 is None or s1 is None or e1 is None or n1 is None:
        return False
    if w2 is None or s2 is None or e2 is None or n2 is None:
        return False
    if w1 >= e1 or s1 >= n1 or w2 >= e2 or s2 >= n2:
        return False
    if w1 < -180 or e1 > 180 or w2 < -180 or e2 > 180:
        return False
    if s1 < -90 or n1 > 90 or s2 < -90 or n2 > 90:
        return False
    return not (e1 < w2 or e2 < w1 or n1 < s2 or n2 < s1)


__all__ = [
    "haversine_km",
    "spatial_confidence",
    "temporal_confidence",
    "combined_confidence",
    "compute_match_confidence",
    "match_reason",
    "bbox_intersection",
]