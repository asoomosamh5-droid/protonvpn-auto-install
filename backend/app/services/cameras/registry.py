"""Part 34 Phase D Batch 2 — CameraProviderRegistry.

Registration and discovery for camera providers. Providers register
themselves via decorators or explicit calls to ``register()``. The
registry is intentionally simple: a dict of {name: provider_class}.

Discovery: ``list_providers()`` returns metadata about all registered
providers; ``get_provider(name)`` returns the class to instantiate.
Instantiation and configuration checks are performed by the caller —
the registry itself does not touch the network or env.
"""

from typing import Dict, List, Optional, Type

from app.services.cameras.models import CameraContentType
from app.services.cameras.provider import CameraProvider, CameraProviderType


class CameraProviderRegistry:
    """Holds camera provider classes by name. No side effects on register()."""

    def __init__(self) -> None:
        self._providers: Dict[str, Type[CameraProvider]] = {}

    def register(self, name: str, provider_class: Type[CameraProvider]) -> None:
        """Register a provider class under a lookup name."""
        if not name:
            raise ValueError("provider name must be non-empty")
        if not (isinstance(provider_class, type)
                and issubclass(provider_class, CameraProvider)):
            raise TypeError("provider_class must subclass CameraProvider")
        self._providers[name] = provider_class

    def get(self, name: str) -> Optional[Type[CameraProvider]]:
        """Return the class registered under ``name``, or None."""
        return self._providers.get(name)

    def list_available(self) -> List[str]:
        """Return registered provider names."""
        return list(self._providers.keys())

    def list_by_type(self, provider_type: CameraProviderType) -> List[str]:
        names = []
        for name, cls in self._providers.items():
            if getattr(cls, "provider_type", None) == provider_type:
                names.append(name)
        return names

    def list_by_content_type(self, cct: CameraContentType) -> List[str]:
        """Return provider names that advertise support for the given content type."""
        names = []
        for name, cls in self._providers.items():
            # capability may declare supported content types
            cap = getattr(cls, "capability", None)
            if cap is not None and cct in (cap.supports_content_types or frozenset()):
                names.append(name)
        return names

    def metadata(self) -> List[dict]:
        """Return descriptive metadata for all registered providers."""
        out = []
        for name, cls in self._providers.items():
            cap = getattr(cls, "capability", None)
            out.append({
                "name": name,
                "provider_type": cls.provider_type.value if hasattr(cls, "provider_type") else None,
                "requires_auth": bool(cap.requires_auth) if cap else False,
                "supports_search": bool(cap.supports_search) if cap else False,
                "rate_limit_per_minute": (cap.rate_limit_per_minute if cap else 0),
                "supported_content_types": sorted(
                    ct.value for ct in (cap.supports_content_types or frozenset())
                ) if cap else [],
            })
        return out
