"""Part 34 Phase D — Camera Provider Architecture (Batch 2).

Pluggable, SSRF-safe, no-fake-data camera provider framework.

Exports the unified contracts used by Batch 5 (Map Integration)
and Batch 7 (Event Correlation).
"""

from app.services.cameras.models import (
    CameraContentType,
    CameraCategory,
    CameraSourceStatus,
    CameraRecord,
)
from app.services.cameras.provider import (
    CameraProvider,
    CameraProviderType,
    CameraProviderFeature,
    CameraProviderCapability,
    ProviderNotConfiguredError as CameraProviderNotConfiguredError,
)
from app.services.cameras.registry import CameraProviderRegistry
from app.services.cameras.normalizer import CameraNormalizer, redact_secrets
from app.services.cameras.health import CameraHealthChecker, derive_camera_status

__all__ = [
    "CameraRecord",
    "CameraContentType",
    "CameraCategory",
    "CameraSourceStatus",
    "CameraProvider",
    "CameraProviderType",
    "CameraProviderFeature",
    "CameraProviderCapability",
    "CameraProviderNotConfiguredError",
    "CameraProviderRegistry",
    "CameraNormalizer",
    "redact_secrets",
    "CameraHealthChecker",
    "derive_camera_status",
]
