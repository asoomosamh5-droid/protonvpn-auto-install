"""Tests for correlation matcher — pure functions, no DB."""

from datetime import datetime, timezone

from app.services.correlation.matcher import (
    haversine_km,
    spatial_confidence,
    temporal_confidence,
    combined_confidence,
    compute_match_confidence,
    match_reason,
    bbox_intersection,
)


class TestHaversine:
    def test_identical_points(self):
        assert haversine_km(0, 0, 0, 0) == 0.0

    def test_known_distance(self):
        # London (51.5074, -0.1278) to Paris (48.8566, 2.3522) ≈ 344 km
        dist = haversine_km(51.5074, -0.1278, 48.8566, 2.3522)
        assert dist is not None
        assert 340 < dist < 350

    def test_none_returns_none(self):
        assert haversine_km(None, 0, 0, 0) is None
        assert haversine_km(0, 0, None, 0) is None


class TestSpatialConfidence:
    def test_very_high_within_20km(self):
        # Distance ~15 km
        assert spatial_confidence(0, 0, 0.135, 0) == "VERY_HIGH"

    def test_high_within_50km(self):
        assert spatial_confidence(0, 0, 0.4, 0) == "HIGH"

    def test_medium_within_200km(self):
        assert spatial_confidence(0, 0, 1.7, 0) == "MEDIUM"

    def test_low_within_500km(self):
        assert spatial_confidence(0, 0, 4.0, 0) == "LOW"

    def test_insufficient_beyond_500km(self):
        assert spatial_confidence(0, 0, 10.0, 0) == "INSUFFICIENT"

    def test_missing_coords_insufficient(self):
        assert spatial_confidence(None, 0, 0, 0) == "INSUFFICIENT"
        assert spatial_confidence(0, 0, None, 0) == "INSUFFICIENT"


class TestTemporalConfidence:
    def test_very_high_within_6h(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 1, 15, 15, 0, tzinfo=timezone.utc)  # 3h diff
        assert temporal_confidence(t1, t2) == "VERY_HIGH"

    def test_high_within_24h(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 1, 16, 10, 0, tzinfo=timezone.utc)  # 22h diff
        assert temporal_confidence(t1, t2) == "HIGH"

    def test_medium_within_48h(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 1, 17, 10, 0, tzinfo=timezone.utc)  # 46h diff
        assert temporal_confidence(t1, t2) == "MEDIUM"

    def test_low_within_168h(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 1, 20, 10, 0, tzinfo=timezone.utc)  # ~118h diff
        assert temporal_confidence(t1, t2) == "LOW"

    def test_insufficient_beyond_168h(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        t2 = datetime(2024, 2, 1, 10, 0, tzinfo=timezone.utc)  # > 168h
        assert temporal_confidence(t1, t2) == "INSUFFICIENT"

    def test_missing_times_insufficient(self):
        t1 = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        assert temporal_confidence(None, t1) == "INSUFFICIENT"
        assert temporal_confidence(t1, None) == "INSUFFICIENT"


class TestCombinedConfidence:
    def test_very_high_requires_both_very_high(self):
        assert combined_confidence("VERY_HIGH", "VERY_HIGH") == "VERY_HIGH"
        assert combined_confidence("VERY_HIGH", "HIGH") == "HIGH"
        assert combined_confidence("HIGH", "VERY_HIGH") == "HIGH"

    def test_high_from_high_plus_medium_or_higher(self):
        assert combined_confidence("HIGH", "HIGH") == "HIGH"
        assert combined_confidence("HIGH", "MEDIUM") == "HIGH"
        assert combined_confidence("MEDIUM", "HIGH") == "HIGH"

    def test_medium_from_medium_plus_low_or_higher(self):
        assert combined_confidence("MEDIUM", "MEDIUM") == "MEDIUM"
        assert combined_confidence("MEDIUM", "LOW") == "MEDIUM"
        assert combined_confidence("LOW", "MEDIUM") == "MEDIUM"

    def test_low_from_low_plus_low_or_higher(self):
        # LOW + LOW = LOW
        assert combined_confidence("LOW", "LOW") == "LOW"
        # LOW + MEDIUM = MEDIUM
        assert combined_confidence("LOW", "MEDIUM") == "MEDIUM"
        # HIGH wins over LOW when combined
        assert combined_confidence("LOW", "HIGH") == "HIGH"
        assert combined_confidence("HIGH", "LOW") == "HIGH"

    def test_insufficient_propagates(self):
        assert combined_confidence("INSUFFICIENT", "VERY_HIGH") == "INSUFFICIENT"
        assert combined_confidence("HIGH", "INSUFFICIENT") == "INSUFFICIENT"

    def test_rejected_propagates(self):
        assert combined_confidence("REJECTED", "VERY_HIGH") == "REJECTED"
        assert combined_confidence("HIGH", "REJECTED") == "REJECTED"

    def test_rejected_propagates(self):
        assert combined_confidence("REJECTED", "VERY_HIGH") == "REJECTED"
        assert combined_confidence("HIGH", "REJECTED") == "REJECTED"


class TestComputeMatchConfidence:
    def test_full_breakdown(self):
        # London event, article 10km away, 4h apart
        event_lat, event_lon = 51.5074, -0.1278
        article_lat, article_lon = 51.5074, -0.1200  # ~0.5 km
        art_time = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        evt_time = datetime(2024, 1, 15, 14, 0, tzinfo=timezone.utc)

        conf = compute_match_confidence(
            article_lat, article_lon,
            event_lat, event_lon,
            art_time, evt_time
        )
        assert conf["spatial"] == "VERY_HIGH"
        assert conf["temporal"] == "VERY_HIGH"
        assert conf["overall"] == "VERY_HIGH"
        assert conf["distance_km"] is not None
        assert conf["time_diff_hours"] == 2.0

    def test_missing_spatial(self):
        conf = compute_match_confidence(
            None, None, 0, 0,  # article has no location
            datetime.now(timezone.utc), datetime.now(timezone.utc)
        )
        assert conf["spatial"] == "INSUFFICIENT"
        assert conf["overall"] == "INSUFFICIENT"

    def test_missing_temporal(self):
        conf = compute_match_confidence(
            0, 0, 0, 0,
            None, datetime.now(timezone.utc)  # article has no published_at
        )
        assert conf["temporal"] == "INSUFFICIENT"
        assert conf["overall"] == "INSUFFICIENT"


class TestMatchReason:
    def test_both_present(self):
        assert match_reason("HIGH", "MEDIUM") == "spatial=HIGH; temporal=MEDIUM"

    def test_spatial_only(self):
        assert match_reason("HIGH", "INSUFFICIENT") == "spatial=HIGH"

    def test_temporal_only(self):
        assert match_reason("INSUFFICIENT", "HIGH") == "temporal=HIGH"

    def test_neither(self):
        assert match_reason("INSUFFICIENT", "INSUFFICIENT") == "no location or time data"


class TestBboxIntersection:
    def test_intersecting(self):
        bb1 = {"west": -10, "south": 20, "east": 30, "north": 50}
        bb2 = {"west": 10, "south": 30, "east": 40, "north": 60}
        assert bbox_intersection(bb1, bb2) is True

    def test_non_intersecting_east_west(self):
        bb1 = {"west": -10, "south": 20, "east": 30, "north": 50}
        bb2 = {"west": 40, "south": 30, "east": 60, "north": 60}
        assert bbox_intersection(bb1, bb2) is False

    def test_non_intersecting_north_south(self):
        bb1 = {"west": -10, "south": 20, "east": 30, "north": 50}
        bb2 = {"west": 10, "south": 60, "east": 40, "north": 80}
        assert bbox_intersection(bb1, bb2) is False

    def test_edge_touching_is_intersect(self):
        # n1 = s2 + 0 — zero-area overlap; treat touching as intersecting (true)
        bb1 = {"west": -10, "south": 20, "east": 30, "north": 50}
        bb2 = {"west": 30, "south": 20, "east": 50, "north": 50}
        assert bbox_intersection(bb1, bb2) is True

    def test_invalid_bbox_returns_false(self):
        bb1 = {"west": 30, "south": 20, "east": 30, "north": 50}  # w >= e
        bb2 = {"west": -10, "south": 20, "east": 30, "north": 50}
        assert bbox_intersection(bb1, bb2) is False

    def test_out_of_range_returns_false(self):
        bb1 = {"west": -200, "south": 20, "east": 30, "north": 50}  # west < -180
        bb2 = {"west": -10, "south": 20, "east": 30, "north": 50}
        assert bbox_intersection(bb1, bb2) is False

    def test_missing_keys_returns_false(self):
        assert bbox_intersection({"west": -10, "south": 20}, {"east": 30, "north": 50}) is False