"""AI provider abstraction: OpenAI-compatible chat APIs and local Ollama.

Providers never leak credentials: keys are read from settings server-side and
are never included in status/health payloads. When no provider is configured,
callers get ProviderNotConfiguredError (reported as NOT CONFIGURED) instead
of any fabricated response.
"""

import asyncio
import json
import re
from abc import ABC, abstractmethod
from typing import Optional

import httpx

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

MAX_ATTEMPTS = 3
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class ProviderNotConfiguredError(RuntimeError):
    """Raised when no usable AI provider is configured."""


class ProviderError(RuntimeError):
    """Raised when a configured provider fails (after bounded retries)."""


class AIProvider(ABC):
    name: str = "base"
    model: str = ""

    @property
    @abstractmethod
    def configured(self) -> bool: ...

    @abstractmethod
    async def health_check(self) -> bool: ...

    @abstractmethod
    async def chat(self, messages: list[dict], temperature: float = 0.2) -> str: ...

    async def chat_json(self, system: str, user: str) -> dict:
        """Chat expecting a JSON object; tolerates code fences / preamble."""
        raw = await self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.1,
        )
        return parse_json_object(raw)


def parse_json_object(raw: str) -> dict:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = text.strip("`").strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        return {"items": data}
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                data = json.loads(text[start:end + 1])
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass
    raise ProviderError(f"provider returned non-JSON output: {text[:200]!r}")


async def _request_json(method: str, url: str, provider_name: str,
                        json_body: Optional[dict] = None,
                        headers: Optional[dict] = None) -> dict:
    """Bounded-retry JSON request. Retries only 429/5xx and transport errors."""
    timeout = httpx.Timeout(max(settings.ai_timeout_seconds, 1.0))
    last_exc: Exception | None = None
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.request(method, url, json=json_body, headers=headers)
            if resp.status_code in RETRYABLE_STATUS and attempt < MAX_ATTEMPTS:
                last_exc = ProviderError(f"{provider_name} HTTP {resp.status_code}")
                await asyncio.sleep(0.5 * attempt)
                continue
            if resp.status_code >= 400:
                raise ProviderError(f"{provider_name} HTTP {resp.status_code}: {resp.text[:300]}")
            try:
                return resp.json()
            except ValueError as exc:
                raise ProviderError(f"{provider_name} returned non-JSON body") from exc
        except (httpx.TimeoutException, httpx.ConnectError) as exc:
            last_exc = exc
            if attempt < MAX_ATTEMPTS:
                await asyncio.sleep(0.5 * attempt)
                continue
            raise ProviderError(f"{provider_name} unreachable: {exc}") from exc
    raise ProviderError(str(last_exc) if last_exc else f"{provider_name} request failed")


class OpenAICompatibleProvider(AIProvider):
    """Any OpenAI-compatible /chat/completions endpoint (OpenAI, LM Studio, …)."""

    name = "openai"

    def __init__(self) -> None:
        self.model = settings.openai_model or "gpt-4o-mini"
        self.base_url = (settings.openai_base_url or "https://api.openai.com/v1").rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(settings.openai_api_key)

    def _headers(self) -> dict:
        headers = {"Content-Type": "application/json"}
        if settings.openai_api_key:
            headers["Authorization"] = f"Bearer {settings.openai_api_key}"
        return headers

    async def health_check(self) -> bool:
        if not self.configured:
            return False
        try:
            await _request_json("GET", f"{self.base_url}/models", self.name, headers=self._headers())
            return True
        except ProviderError:
            return False

    async def chat(self, messages: list[dict], temperature: float = 0.2) -> str:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "OpenAI-compatible provider is NOT CONFIGURED (OPENAI_API_KEY is empty)")
        body = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": settings.ai_max_tokens,
        }
        data = await _request_json("POST", f"{self.base_url}/chat/completions", self.name,
                                   json_body=body, headers=self._headers())
        try:
            return data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError("openai-compatible response missing choices[0].message.content") from exc

    async def chat_json(self, system: str, user: str) -> dict:
        raw = await self.chat(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0.1,
        )
        return parse_json_object(raw)


class OllamaProvider(AIProvider):
    """Local Ollama server (/api/chat). Runs out-of-process; never blocks the API
    event handlers beyond awaiting the (bounded, timed-out) HTTP call."""

    name = "ollama"

    def __init__(self) -> None:
        self.model = settings.ollama_model or "llama3"
        self.base_url = (settings.ollama_base_url or "http://localhost:11434").rstrip("/")

    @property
    def configured(self) -> bool:
        return bool(settings.ollama_enabled)

    async def health_check(self) -> bool:
        if not self.configured:
            return False
        try:
            data = await _request_json("GET", f"{self.base_url}/api/tags", self.name)
            models = [m.get("name", "") for m in data.get("models", [])]
            base = self.model.split(":")[0]
            return any(m == self.model or m.split(":")[0] == base for m in models)
        except ProviderError:
            return False

    async def chat(self, messages: list[dict], temperature: float = 0.2) -> str:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "Ollama provider is NOT CONFIGURED (OLLAMA_ENABLED is false)")
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature, "num_predict": settings.ai_max_tokens},
        }
        data = await _request_json("POST", f"{self.base_url}/api/chat", self.name, json_body=body)
        content = (data.get("message") or {}).get("content")
        if not content:
            raise ProviderError("ollama response missing message.content")
        return content

    async def chat_json(self, system: str, user: str) -> dict:
        if not self.configured:
            raise ProviderNotConfiguredError(
                "Ollama provider is NOT CONFIGURED (OLLAMA_ENABLED is false)")
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "stream": False,
            "format": "json",
            "options": {"temperature": 0.1, "num_predict": settings.ai_max_tokens},
        }
        data = await _request_json("POST", f"{self.base_url}/api/chat", self.name, json_body=body)
        content = (data.get("message") or {}).get("content") or ""
        return parse_json_object(content)


def _chunk_for_mt(text: str, limit: int = 450) -> list[str]:
    """Split text into <=limit-char chunks at word boundaries."""
    chunks: list[str] = []
    cur = ""
    for word in (text or "").split():
        if cur and len(cur) + 1 + len(word) > limit:
            chunks.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    if cur:
        chunks.append(cur)
    return chunks


def _detect_mt_source(text: str) -> str:
    """Best-effort source-language guess for keyless MT when the
    article language is missing (script first, then word scoring)."""
    sample = (text or "")[:600]
    for code, pattern in (
        ("ru", r"[\u0400-\u04FF]"),
        ("zh", r"[\u4E00-\u9FFF]"),
        ("ja", r"[\u3040-\u30FF]"),
        ("ko", r"[\uAC00-\uD7AF]"),
        ("he", r"[\u0590-\u05FF]"),
        ("el", r"[\u0370-\u03FF]"),
        ("ar", r"[\u0600-\u06FF]"),
    ):
        if re.search(pattern, sample):
            return code
    lexicons = {
        "en": {"the", "and", "of", "to", "after", "over", "amid", "says"},
        "fr": {"le", "la", "les", "des", "une", "dans", "pour", "avec", "sur"},
        "es": {"el", "la", "los", "las", "una", "para", "con", "del"},
        "de": {"der", "die", "das", "und", "ist", "für", "eine", "mit"},
        "pt": {"o", "a", "os", "as", "uma", "para", "com", "não"},
        "it": {"il", "lo", "gli", "che", "una", "per", "con"},
        "tr": {"bir", "ve", "bu", "için", "ile", "sonra"},
        "id": {"yang", "dan", "di", "untuk", "dengan", "adalah"},
    }
    scores = {code: 0 for code in lexicons}
    for word in re.findall(r"[^\W\d_]+", sample.lower()):
        for code, words in lexicons.items():
            if word in words:
                scores[code] += 1
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "en"


class KeylessMTProvider(AIProvider):
    """Batch 69: keyless machine translation via public MT endpoints
    (MyMemory primary, Google translate_a/gtx fallback). Wired ONLY
    into translation jobs as a fallback when no LLM provider is
    configured, so Arabic titles fill on the free tier with no API
    key. analysis.translate_article routes to translate_fields()."""

    name = "keyless-mt"
    model = "mymemory+google-gtx"

    @property
    def configured(self) -> bool:
        return bool(settings.auto_translate_keyless)

    async def health_check(self) -> bool:
        if not self.configured:
            return False
        try:
            await self._mymemory("test", "en", "ar")
            return True
        except Exception:
            return False

    async def chat(self, messages: list[dict], temperature: float = 0.2) -> str:
        raise ProviderError("keyless-mt serves translation jobs via translate_fields()")

    async def translate_fields(self, title, summary, content,
                               source_language, target_language) -> dict:
        src = (source_language or "").strip().lower()[:2]
        sample = " ".join(t for t in (title, summary) if t)
        if len(src) != 2 or src == "und":
            src = _detect_mt_source(sample)
        tgt = (target_language or "ar").strip().lower()[:2] or "ar"
        out = {"title": "", "summary": "", "content": ""}
        if title:
            out["title"] = await self._translate(str(title), src, tgt)
        if summary:
            out["summary"] = await self._translate(str(summary)[:1500], src, tgt)
        if content:
            out["content"] = await self._translate(str(content)[:1500], src, tgt)
        return out

    async def _translate(self, text: str, src: str, tgt: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        try:
            return await self._mymemory(text, src if src != tgt else "en", tgt)
        except Exception as mym_exc:
            try:
                return await self._gtx(text, src, tgt)
            except Exception as gtx_exc:
                raise ProviderError(
                    f"keyless-mt failed (mymemory: {mym_exc}; gtx: {gtx_exc})") from gtx_exc

    async def _mymemory(self, text: str, src: str, tgt: str) -> str:
        src = (src or "en").lower()[:2]
        if len(src) != 2 or src == tgt:
            src = "en"
        timeout = httpx.Timeout(max(settings.ai_timeout_seconds, 1.0))
        parts: list[str] = []
        async with httpx.AsyncClient(timeout=timeout) as client:
            for chunk in _chunk_for_mt(text, 450):
                resp = await client.get(
                    "https://api.mymemory.translated.net/get",
                    params={"q": chunk, "langpair": f"{src}|{tgt}"},
                    headers={"User-Agent": "ABBAD-Intel/1.0"})
                if resp.status_code != 200:
                    raise ProviderError(f"mymemory HTTP {resp.status_code}")
                try:
                    data = resp.json()
                except ValueError as exc:
                    raise ProviderError("mymemory returned non-JSON body") from exc
                if data.get("quotaFinished"):
                    raise ProviderError("mymemory quota finished")
                translated = ((data.get("responseData") or {}).get("translatedText") or "").strip()
                if not translated or translated.upper().startswith(
                        ("INVALID", "MYMEMORY WARNING", "QUERY LENGTH")):
                    raise ProviderError("mymemory returned no translation")
                parts.append(translated)
                await asyncio.sleep(0.1)
        return " ".join(parts)

    async def _gtx(self, text: str, src: str, tgt: str) -> str:
        timeout = httpx.Timeout(max(settings.ai_timeout_seconds, 1.0))
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(
                "https://translate.googleapis.com/translate_a/single",
                params={"client": "gtx", "sl": src or "auto", "tl": tgt,
                        "dt": "t", "q": text},
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126.0 Safari/537.36"})
        if resp.status_code != 200:
            raise ProviderError(f"gtx HTTP {resp.status_code}")
        try:
            data = resp.json()
            return "".join(seg[0] for seg in data[0] if seg and seg[0])
        except Exception as exc:
            raise ProviderError("gtx returned unexpected shape") from exc


def get_providers() -> list[AIProvider]:
    return [OpenAICompatibleProvider(), OllamaProvider()]


def get_provider() -> Optional[AIProvider]:
    """Resolve the active provider per AI_PROVIDER ('auto' prefers Ollama when
    enabled, then the OpenAI-compatible endpoint when a key exists)."""
    selection = (settings.ai_provider or "auto").lower()
    providers = {p.name: p for p in get_providers()}
    if selection in providers:
        provider = providers[selection]
        return provider if provider.configured else None
    if selection == "auto":
        if providers["ollama"].configured:
            return providers["ollama"]
        if providers["openai"].configured:
            return providers["openai"]
    return None


def require_provider() -> AIProvider:
    provider = get_provider()
    if provider is None:
        raise ProviderNotConfiguredError(
            "No AI provider is NOT CONFIGURED: set OPENAI_API_KEY (chat completions) "
            "or OLLAMA_ENABLED=true (local Ollama)")
    return provider
