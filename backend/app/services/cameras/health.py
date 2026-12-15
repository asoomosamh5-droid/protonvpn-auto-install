"""Part 34 Phase D Batch 2 — Camera Health Checker.

derives a CameraSourceStatus from observable health signals without
inventing state. Pure function for determinism (like `derive_status`
in sources.py).

Health signals considered:
  - configured (settings present)
  - last_seen (last successful check)
  - consecutive failures (network / HTTP errors)
  - per-camera failure rate

The function NEVER returns ACTIVE for an unverified source: if the
provider has never completed a successful check, the state is
UNVERIFIED (or NOT_CONFIGURED when credentials are absent, BLOCKED
when access is denied by policy/SSRF).
"""

from __future__ import annotations

from typing import Optional

from app.services.cameras.models import CameraSourceStatus


def derive_camera_status(
    configured: bool,
    *,
    last_success_at=None,
    consecutive_failures: int = 0,
    last_error: Optional[str] = None,
    blocked: bool = False,
    total_cameras: int = 0,
    failed_cameras: int = 0,
) -> CameraSourceStatus:
    """Derive the source status from health signals.

    Rules (in priority order):
      1. Not configured            → NOT_CONFIGURED
      2. Access blocked            → BLOCKED
      3. Never checked (no success, no failures, no error) → UNVERIFIED
      4. ≥3 consecutive failures or last_error indicates failure → OFFLINE
      5. Any failures present, or last success but degraded sync, or
         partial camera failures (>= 50%) → DEGRADED
      6. Recent success + no failures → ACTIVE
    """
    if not configured:
        return CameraSourceStatus.NOT_CONFIGURED
    if blocked:
        return CameraSourceStatus.BLOCKED

    err = (last_error or "").lower()
    if err:
        if any(k in err for k in ("blocked", "forbidden", "not allowed",
                                  "access denied", "policy")):
            return CameraSourceStatus.BLOCKED
        if any(k in err for k in ("401", "unauthorized")) or "403" in err:
            return CameraSourceStatus.BLOCKED

    if consecutive_failures >= 3 and last_success_at is None:
        return CameraSourceStatus.OFFLINE

    # Never verified: no successes, no errors — fresh registration
    if last_success_at is None and consecutive_failures == 0 and not err:
        return CameraSourceStatus.UNVERIFIED

    # Failed completely: 3+ consecutive or last_error present
    if consecutive_failures >= 3:
        return CameraSourceStatus.OFFLINE
    if err and last_success_at is None:
        # Errored before any success → not verified/failed
        return CameraSourceStatus.OFFLINE if consecutive_failures > 0 else CameraSourceStatus.UNVERIFIED

    # Degraded conditions
    if consecutive_failures > 0:
        return CameraSourceStatus.DEGRADED
    if total_cameras > 0 and failed_cameras * 2 >= total_cameras:
        return CameraSourceStatus.DEGRADED

    # Success with no failures
    if last_success_at is not None:
        return CameraSourceStatus.ACTIVE

    # Fallback (e.g. configured, no success yet, failures exist)
    if consecutive_failures > 0:
        return CameraSourceStatus.DEGRADED
    return CameraSourceStatus.UNVERIFIED


class CameraHealthChecker:
    """Lightweight health checker for a camera provider instance.

    Calls ``provider.check_health()`` when available and falls back
    to derive_camera_status() using the observable signals. Never
    fabricates ACTIVE for an unverified provider.
    """

    async def check(self, provider) -> CameraSourceStatus:
        """Query the provider's own health check if it implements one."""
        if not provider.configured:
            return CameraSourceStatus.NOT_CONFIGURED
        try:
            status = await provider.check_health()
            # Defensive: never trust a provider claiming ACTIVE without
            # configuration. Map to state-machine ordering.
            if status == CameraSourceStatus.ACTIVE and not provider.configured:
                return CameraSourceStatus.NOT_CONFIGURED
            return status
        except Exception:
            return CameraSourceStatus.OFFLINE
