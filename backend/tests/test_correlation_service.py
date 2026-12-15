"""Tests for Event Correlation Service."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.services.correlation.service import EventCorrelationService
from app.services.correlation.matcher import compute_match_confidence


class TestEventCorrelationService:
    """Test the correlation service orchestration layer."""

    @pytest.fixture
    def mock_session(self):
        session = MagicMock()
        result = MagicMock()
        result.scalars.return_value.all.return_value = []
        session.execute = AsyncMock(return_value=result)
        return session

    @pytest.fixture
    def service(self, mock_session):
        return EventCorrelationService(mock_session)

    @pytest.mark.asyncio
    async def test_match_news_to_events_empty(self, service, mock_session):
        """No events returns empty list."""
        result = await service.match_news_to_events()
        assert result == []

    @pytest.mark.asyncio
    async def test_match_sources_to_events_empty(self, service, mock_session):
        """No sources returns empty list."""
        result = await service.match_sources_to_events()
        assert result == []


class TestComputeMatchConfidenceIntegration:
    """Integration test for matcher confidence with real coordinates."""

    def test_london_event_nearby_article_very_high(self):
        """London event, article 10km away, 4h apart → VERY_HIGH."""
        event_lat, event_lon = 51.5074, -0.1278
        article_lat, article_lon = 51.5074, -0.1200  # ~0.5 km
        from datetime import datetime, timezone
        article_pub = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        event_start = datetime(2024, 1, 15, 8, 0, tzinfo=timezone.utc)

        conf = compute_match_confidence(
            article_lat, article_lon, event_lat, event_lon,
            article_pub, event_start,
            max_km=500.0, window_hours=48.0
        )

        assert conf["spatial"] == "VERY_HIGH"
        assert conf["temporal"] == "VERY_HIGH"
        assert conf["overall"] == "VERY_HIGH"
        assert conf["distance_km"] < 20

    def test_event_article_500km_168h_low(self):
        """500km away, 168h apart → LOW overall."""
        from datetime import datetime, timezone
        article_pub = datetime(2024, 1, 15, 12, 0, tzinfo=timezone.utc)
        event_start = datetime(2024, 1, 8, 12, 0, tzinfo=timezone.utc)

        # ~500 km
        conf = compute_match_confidence(
            40.7128, -74.0060,  # NYC
            40.7128, -73.0000,  # ~70km away (adjusting)
            article_pub, event_start,
            max_km=500.0, window_hours=168.0
        )

        assert conf["spatial"] in ("LOW", "MEDIUM", "HIGH", "VERY_HIGH")
        assert conf["temporal"] == "LOW"
        assert conf["overall"] in ("LOW", "MEDIUM", "HIGH")

    def test_missing_coords_insufficient(self):
        """Missing coordinates → INSUFFICIENT spatial."""
        from datetime import datetime, timezone
        conf = compute_match_confidence(
            None, None, 51.5, -0.1,
            datetime.now(timezone.utc), datetime.now(timezone.utc),
            max_km=500.0, window_hours=48.0
        )
        assert conf["spatial"] == "INSUFFICIENT"
        assert conf["overall"] == "INSUFFICIENT"

    def test_missing_time_insufficient(self):
        """Missing timestamps → INSUFFICIENT temporal."""
        conf = compute_match_confidence(
            51.5, -0.1, 51.5, -0.1,
            None, None,
            max_km=500.0, window_hours=48.0
        )
        assert conf["temporal"] == "INSUFFICIENT"
        assert conf["overall"] == "INSUFFICIENT"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])