## Phase C Migration Proposal

**Purpose:** Define database schema changes and infrastructure additions required to support the new geocoding provider architecture, precision/confidence evaluation, and map data enrichment without modifying existing production data.

### 1. New Columns on `NewsArticle`

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `location_precision` | VARCHAR(30) | YES | NULL | Explicit precision tier (city\|region\|country_centroid\|exact\|unknown) derived from geocode result at time of processing. |
| `geolocation_confidence` | VARCHAR(30) | YES | NULL | Confidence tier (HIGH\|MEDIUM\|LOW\|UNVERIFIED\|UNKNOWN) from evaluation engine. |
| `geolocation_method` | VARCHAR(50) | YES | NULL | Method used: `gazetteer_match` \| `provider_search` \| `country_centroid` \| `no_match`. |
| `geolocation_provider` | VARCHAR(50) | YES | NULL | Provider name: `gazetteer` \| `nominatim` \| `none`. |
| `geocoded_at` | TIMESTAMPTZ | YES | NULL | UTC timestamp when geo was last computed for this article. |

**Rationale:** These columns allow the API and UI to serve pre-computed geo enrichment without re-running the extraction pipeline on every request. They also serve as the "source of truth" for display and review, while keeping the original `article_metadata` JSONB as the audit trail.

### 2. New Columns on `Event`

| Column | Type | Nullable | Default | Description |
|--------|------|----------|---------|-------------|
| `event_location_precision` | VARCHAR(30) | YES | NULL | Precision tier for the event's associated location. |
| `event_geolocation_confidence` | VARCHAR(30) | YES | NULL | Confidence tier for the event location. |
| `event_geolocation_method` | VARCHAR(50) | YES | NULL | Method used (same vocabulary as NewsArticle). |
| `event_geolocation_provider` | VARCHAR(50) | YES | NULL | Provider name. |
| `event_geocoded_at` | TIMESTAMPTZ | YES | NULL | UTC timestamp. |

### 3. Persistent Geocode Cache Table (optional, separate approval)

A `geocode_cache` table to avoid repeated provider calls in production, storing:
- `query` TEXT (normalized form)
- `provider` VARCHAR(50)
- `result_json` JSONB (the GeocodeResult serialized)
- `created_at` TIMESTAMPTZ
- `expires_at` TIMESTAMPTZ (TTL-based eviction)

**Note:** This table requires migration approval and is not included in the minimum viable Phase C. The in-memory `TTLCache` (already implemented) suffices for Phase C read-only validation.

### 4. Indexes for Performance

Recommended indexes (add after schema approval):
- `ix_news_articles_location_precision` on `NewsArticle(location_precision)`
- `ix_news_articles_geocoded_at` on `NewsArticle(geocoded_at)`
- `ix_events_event_location_precision` on `Event(event_location_precision)`

### 5. Migration Script (Python/Alembic example)

```python
"""Add Phase C geo enrichment columns"""

from alembic import op
import sqlalchemy as sa

def upgrade():
    # NewsArticle columns
    op.add_column("news_articles", sa.Column("location_precision", sa.String(30), nullable=True))
    op.add_column("news_articles", sa.Column("geolocation_confidence", sa.String(30), nullable=True))
    op.add_column("news_articles", sa.Column("geolocation_method", sa.String(50), nullable=True))
    op.add_column("news_articles", sa.Column("geolocation_provider", sa.String(50), nullable=True))
    op.add_column("news_articles", sa.Column("geocoded_at", sa.DateTime(timezone=True), nullable=True))
    
    # Event columns
    op.add_column("events", sa.Column("event_location_precision", sa.String(30), nullable=True))
    op.add_column("events", sa.Column("event_geolocation_confidence", sa.String(30), nullable=True))
    op.add_column("events", sa.Column("event_geolocation_method", sa.String(50), nullable=True))
    op.add_column("events", sa.Column("event_geolocation_provider", sa.String(50), nullable=True))
    op.add_column("events", sa.Column("event_geocoded_at", sa.DateTime(timezone=True), nullable=True))

def downgrade():
    for col in ["event_geocoded_at", "event_geolocation_provider", "event_geolocation_method",
                "event_geolocation_confidence", "event_location_precision",
                "geocoded_at", "geolocation_provider", "geolocation_method",
                "geolocation_confidence", "location_precision"]:
        op.drop_column("news_articles", col)
        op.drop_column("events", col)
```

### 6. Integration with Existing Code

- **Existing columns remain untouched:** `country_id`, `location_id`, `article_metadata` JSONB continue to work as before. The new columns are derived/read-only in Phase C; writes to them are gated behind a migration approval step.
- **Backward compatibility:** Old API responses (before Phase C fields) omit the new columns; the `_point` function in `map.py` adds them optionally via `article_metadata_geo`. Existing callers that don't set these fields will see default/derived values.
- **Audit trail:** Every geocode computation (via `extract_record_geo`) writes its `evaluation` dict into `article_metadata["geo"]` (or `"geolocation"` if already present). This ensures the provenance is always stored alongside the record.

### 7. Deployment Checklist

- [ ] Approve migration proposal and run Alembic upgrade against staging DB.
- [ ] Verify that `seed_geo()` + `normalize_unlocated_articles()` populate the new columns without breaking existing data.
- [ ] Confirm API endpoints `/map/news`, `/map/events`, `/map/overview` return the new fields correctly.
- [ ] Validate that read-only reprocessing of existing articles (as demonstrated) produces the expected precision distribution.
- [ ] Document the new fields in the API spec and UI specifications.
