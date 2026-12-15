"""ABBAD INTEL AI intelligence package (Phase 5).

Structure mirrors the project conventions (services are plain modules):
- providers: OpenAI-compatible + Ollama abstraction (this module's core)
- extraction: multilingual NER (AI + DB gazetteer lexicon fallback markers)
- resolution: conservative entity resolution / profiles
- clustering: event detection & clustering from articles/social posts
- summarization / translation / claims: AI content pipelines
- chat: retrieval-augmented assistant over real DB records
- jobs: background AI job queue processed by the scheduler
"""

from app.ai.providers import (  # noqa: F401
    AIProvider,
    OllamaProvider,
    OpenAICompatibleProvider,
    ProviderError,
    ProviderNotConfiguredError,
    get_provider,
    get_providers,
    require_provider,
)

__all__ = [
    "AIProvider",
    "OllamaProvider",
    "OpenAICompatibleProvider",
    "ProviderError",
    "ProviderNotConfiguredError",
    "get_provider",
    "get_providers",
    "require_provider",
]
