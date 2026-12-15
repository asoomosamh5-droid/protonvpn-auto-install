"""Part 35 Phase D Batch 3 — SatelliteProviderRegistry.

Registration and discovery for satellite providers. Providers register
themselves via explicit calls to ``register()``. The registry is
intentionally simple: a dict of {name: provider_class}.

Discovery: ``list_available()`` returns metadata about all registered
providers; ``get_provider(name)`` returns the class to instantiate.
Instantiation and configuration checks are performed by the caller —
the registry itself does not touch the network or env.
"""

from typing import Dict, List, Optional, Type

from app.services.satellites.models import SatelliteSourceStatus
from app.services.satellites.provider import (
    SatelliteProvider,
    SatelliteProviderType,
)


class SatelliteProviderRegistry:
    """Holds satellite provider classes by name. No side effects on register()."""

    def __init__(self) -> None:
        self._providers: Dict[str, Type[SatelliteProvider]] = {}

    def register(self, name: str, provider_class: Type[SatelliteProvider]) -> None:
        """Register a provider class under a lookup name."""
        if not name:
            raise ValueError("provider name must be non-empty")
        if not (isinstance(provider_class, type)
                and issubclass(provider_class, SatelliteProvider)):
            raise TypeError("provider_class must subclass SatelliteProvider")
        self._providers[name] = provider_class

    def get(self, name: str) -> Optional[Type[SatelliteProvider]]:
        """Return the class registered under ``name``, or None."""
        return self._providers.get(name)

    def list_available(self) -> List[str]:
        """Return registered provider names."""
        return list(self._providers.keys())

    def list_by_type(self, provider_type: SatelliteProviderType) -> List[str]:
        names = []
        for name, cls in self._providers.items():
            if getattr(cls, "provider_type", None) == provider_type:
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
                "supports_search": bool(getattr(cap, "supports_search", False)) if cap else False,
                "rate_limit_per_minute": (cap.rate_limit_per_minute if cap else 0),
            })
        return out
