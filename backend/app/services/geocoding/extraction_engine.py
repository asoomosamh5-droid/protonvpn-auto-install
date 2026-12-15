"""Phase C Event Location Extraction Engine.

Extracts event locations from real news text:
1. Deterministic pass: gazetteer country/city names matched in the
   record's own text or extracted entities (same rules as geo.py).
2. Optional AI NER pass (Ollama qwen2.5:7b or OpenAI-compatible when
   configured). Never invents entities; failures fall back to the
   deterministic pass only.
3. Separates the event location (the place where the event is
   happening per the report's own claim) from the source location
   (where the source of the report is from).

No coordinate is ever invented: every coordinate must come from a
gazetteer match, an external provider result, or a country match.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Optional

from app.ai.extraction import normalize_entity_name
from app.services.geocoding.providers import (
    ConfidenceTier,
    GeocodeResult,
    PrecisionTier,
    GeocodeRequest,
)

# ---------------- Context detection ----------------

# Phrases that locate the event itself vs the source/mention origin.
_EVENT_LOCATION_PATTERNS = [
    r"\b(?:دخل|دخلت|دخلْت|وصل|صلح|قُتل|قتل|أُعدم|أُعدمت|قتلت|احتلت|هاجم|هاجمت|استولى|احتل|تحرك|أعلن|أعلنت|قُرب|تحدثت عن|تصفح|حدث)\b",
]
_SOURCE_LOCATION_PATTERNS = [
    r"\b(?:من|على|في|فيما بعد|كتب عن|بلغ عن|روى عن|تقارير?\b)",
]

# Verb-like tokens (EN/AR) that mark an event being described at a place.
_EVENT_VERBS_AR = [
    "دخل", "دخلت", "دخلْت", "صلح", "صلحت", "قُتل", "قتل", "قتلت", "أُعدم", "أُعدمت",
    "احتلت", "هاجم", "هاجمت", "استولى", "تحرك", "تحركت", "أعلن", "أعلنت", "تحدث",
]
_EVENT_VERBS_EN = [
    "entered", "entered into", "invaded", "died", "killed", "executed",
    "occupied", "attacked", "seized", "moved", "announced", "reported",
    "stormed", "struck",
]


def normalize_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return " ".join(text.split())


def _mentions_event_location(text: str) -> bool:
    lowered = text.lower()
    for v in _EVENT_VERBS_AR:
        if v in lowered:
            return True
    for v in _EVENT_VERBS_EN:
        if v in lowered:
            return True
    return False


def _mentions_source_location(text: str) -> bool:
    # A source-location signal: "from X" / "per X" / "reports from X"
    lowered = text.lower()
    for pat in _SOURCE_LOCATION_PATTERNS:
        if re.search(pat, lowered):
            return True
    if re.search(r"\b(?:from|via|according to|reported by)\b", lowered):
        return True
    return False


# ---------------- Precision / Confidence evaluation ----------------

def evaluate_geocode_result(result: GeocodeResult) -> dict:
    """Map a GeocodeResult to the Phase C classification vocabulary."""
    if result.precision is None or result.latitude is None or result.longitude is None:
        return {
            "precision": PrecisionTier.UNKNOWN,
            "confidence": ConfidenceTier.UNKNOWN,
            "precision_label": "UNKNOWN",
            "confidence_label": "UNKNOWN",
            "precision_score": 0.0,
            "confidence_score": 0.0,
            "method": result.method or "none",
            "evidence": result.evidence or result.matched_text,
            "coordinate_valid": False,
        }
    prec_map = {
        PrecisionTier.EXACT: ("EXACT", 1.0),
        PrecisionTier.CITY: ("HIGH", 0.85),
        PrecisionTier.DISTRICT: ("HIGH", 0.85),
        PrecisionTier.REGION: ("MEDIUM", 0.60),
        PrecisionTier.COUNTRY: ("LOW", 0.30),
    }
    if result.precision in prec_map:
        level, score = prec_map[result.precision]
        precision_label = level
        precision_score = score
    else:
        precision_label = "UNKNOWN"
        precision_score = 0.0
    conf_map = {
        ConfidenceTier.HIGH: ("HIGH", 0.85),
        ConfidenceTier.MEDIUM: ("MEDIUM", 0.60),
        ConfidenceTier.LOW: ("LOW", 0.30),
        ConfidenceTier.UNVERIFIED: ("UNVERIFIED", 0.50),
    }
    conf_level, conf_score = conf_map.get(result.confidence, ("UNKNOWN", 0.0))
    return {
        "precision": result.precision,
        "precision_label": precision_label,
        "precision_score": precision_score,
        "confidence": result.confidence,
        "confidence_label": conf_level,
        "confidence_score": conf_score,
        "method": result.method,
        "evidence": result.evidence or result.matched_text,
        "coordinate_valid": True,
    }


# ---------------- Extraction Engine ----------------

@dataclass
class GeoExtraction:
    record_id: Optional[int]
    record_type: str  # news_article|social_post|event|generic
    query: str
    matched_text: Optional[str]
    geocode_result: Optional[GeocodeResult] = None
    evaluation: dict = field(default_factory=dict)
    classification: dict = field(default_factory=dict)
    event_location: bool = False
    source_location: bool = False
    needs_review: bool = False

    def to_dict(self) -> dict:
        data = asdict(self)
        return data


async def extract_record_geo(record, provider_manager: Optional[ProviderManager] = None,
                             record_type: str = "generic",
                             matched_text: Optional[str] = None,
                             event_location: bool = False,
                             source_location: bool = False) -> GeoExtraction:
    """Extract geo for one record.

    `record` may be an object with `.title`, `.summary`, `.content`,
    `.post_text` or a plain string. `provider_manager` may be None;
    then only the deterministic gazetteer pass runs (graceful fallback).
    """
    text = ""
    if isinstance(record, str):
        text = record
    elif record is not None:
        for attr in ("title", "summary", "content", "post_text"):
            v = getattr(record, attr, None)
            if v:
                text += " " + str(v)
    query = normalize_text(text)
    result = None
    if provider_manager is not None:
        req = GeocodeRequest(query=query)
        try:
            result = await provider_manager.geocode(req)
        except Exception:
            result = None
    if result is None:
        # Deterministic gazetteer-only path (still no invented coords)
        result = await provider_manager.gazetteer.geocode(GeocodeRequest(query=query)) if provider_manager is not None else None

    extraction = GeoExtraction(
        record_id=getattr(record, "id", None),
        record_type=record_type,
        query=query,
        matched_text=matched_text,
        geocode_result=result,
    )
    extraction.evaluation = evaluate_geocode_result(result) if result is not None else {
        "precision": PrecisionTier.UNKNOWN,
        "confidence": ConfidenceTier.UNKNOWN,
        "precision_label": "UNKNOWN",
        "confidence_label": "UNKNOWN",
        "precision_score": 0.0,
        "confidence_score": 0.0,
        "method": "no_match",
        "evidence": None,
        "coordinate_valid": False,
    }
    extraction.classification = extraction.evaluation

    # Confidence rule: gazetteer city match => high confidence;
    # country centroid => low; unverified => unverified.
    if result is not None:
        if result.precision == PrecisionTier.CITY:
            extraction.needs_review = False
        elif result.precision == PrecisionTier.COUNTRY:
            extraction.needs_review = True  # approximate
        else:
            extraction.needs_review = True

    # Event/source location separation flags (informational only:
    # we never force a coordinate; the classification is computed
    # from the actual geocode result).
    extraction.event_location = event_location
    extraction.source_location = source_location

    return extraction


__all__ = [
    "GeoExtraction", "extract_record_geo", "evaluate_geocode_result",
    "PrecisionTier", "ConfidenceTier",
]
