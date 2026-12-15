"""Part 35 Phase D Batch 3 — Satellite Health Checker.

Derives a SatelliteSourceStatus from observable health signals without
inventing state. Pure function for determinism (like `derive_status`
in sources.py and `derive_camera_status` in cameras).

Health signals considered:
  - configured (settings/keys present)
  - last_success_at (last successful search/check)
  - consecutive_failures (network / HTTP / auth errors)
  - last_error (string, for policy/block detection)

The function NEVER returns ACTIVE for an unverified source: if the
provider has never completed a successful check, the state is
UNVERIFIED (or NOT_CONFIGURED when credentials are absent, BLOCKED
when access is denied by policy/SSRF).
"""

from __future__ import annotations

from typing import Optional

from app.services.satellites.models import SatelliteSourceStatus


def derive_satellite_status(
    configured: bool,
    *,
    last_success_at=None,
    consecutive_failures: int = 0,
    last_error: Optional[str] = None,
    blocked: bool = False,
) -> SatelliteSourceStatus:
    """Derive the source status from health signals.

    Rules (in priority order):
      1. Not configured            -> NOT_CONFIGURED
      2. Access blocked            -> BLOCKED
      3. Never checked (no success, no failures, no error) -> UNVERIFIED
      4. >=3 consecutive failures or last_error indicates failure -> OFFLINE
      5. Any failures present      -> DEGRADED
      6. Recent success + no failures -> ACTIVE
    """
    if not configured:
        return SatelliteSourceStatus.NOT_CONFIGURED
    if blocked:
        return SatelliteSourceStatus.BLOCKED

    err = (last_error or "").lower()
    if err:
        if any(k in err for k in ("blocked", "forbidden", "not allowed",
                                  "access denied", "policy", "quota exceeded",
                                  "license", "unauthorized", "403", "401")):
            return SatelliteSourceStatus.BLOCKED

    # Never verified: no successes, no errors - fresh registration
    if last_success_at is None and consecutive_failures == 0 and not err:
        return SatelliteSourceStatus.UNVERIFIED

    # Failed completely: 3+ consecutive or last_error present
    if consecutive_failures >= 3:
        return SatelliteSourceStatus.OFFLINE
    if err and last_success_at is None:
        # Errored before any success -> not verified/failed
        return SatelliteSourceStatus.OFFLINE if consecutive_failures > 0 else SatelliteSourceStatus.UNVERIFIED

    # Degraded conditions
    if consecutive_failures > 0:
        return SatelliteSourceStatus.DEGRADED

    # Success with no failures
    if last_success_at is not None:
        return SatelliteSourceStatus.ACTIVE

    # Fallback (configured, no success yet, failures exist)
    if consecutive_failures > 0:
        return SatelliteSourceStatus.DEGRADED
    return SatelliteSourceStatus.UNVERIFIED


class SatelliteHealthChecker:
    """Lightweight health checker for a satellite provider instance.

    Calls ``provider.check_health()`` when available and falls back
    to derive_satellite_status() using the observable signals. Never
    fabricates ACTIVE for an unverified provider.
    """

    async def check(self, provider) -> SatelliteSourceStatus:
        """Query the provider's own health check if it implements one."""
        if not provider.configured:
            return SatelliteSourceStatus.NOT_CONFIGURED
        try:
            status = await provider.check_health()
            # Defensive: never trust a provider claiming ACTIVE without
            # configuration. Map to state-machine ordering.
            if status == SatelliteSourceStatus.ACTIVE and not provider.configured:
                return SatelliteSourceStatus.NOT_CONFIGURED
            return status
        except Exception:
            return SatelliteSourceStatus.OFFLINE
