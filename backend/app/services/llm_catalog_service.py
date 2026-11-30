"""Provider-specific BYOK LLM model discovery, metadata normalization, caching, and validation."""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Optional

import httpx
from pydantic import BaseModel, Field

from app.harness.telemetry import redact_sensitive

logger = logging.getLogger(__name__)

# Cache TTL in seconds for official provider model catalogs
CATALOG_CACHE_TTL_SECONDS = 300.0
DEFAULT_HTTP_TIMEOUT_SECONDS = 12.0

SUPPORTED_PROVIDERS = frozenset({
    "openrouter",
    "groq",
    "openai",
    "anthropic",
    "google",
    "ollama",
})

PROVIDER_ALIASES = {
    "gemini": "google",
    "google-gemini": "google",
    "google_gemini": "google",
}

PROVIDER_DISPLAY_NAMES = {
    "openrouter": "OpenRouter",
    "groq": "Groq",
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "google": "Google (Gemini)",
    "ollama": "Ollama",
}

# Optional curated recommended IDs — only applied to highlight/prioritize models
# that are ACTUALLY returned by the official provider catalog API.
CURATED_RECOMMENDED_MODELS: dict[str, set[str]] = {
    "openrouter": {
        "openrouter/free",
        "deepseek/deepseek-r1:free",
        "meta-llama/llama-3.3-70b-instruct:free",
        "google/gemini-2.5-flash",
        "anthropic/claude-sonnet-4",
        "openai/gpt-4o",
        "openai/gpt-4o-mini",
    },
    "groq": {
        "llama-3.3-70b-versatile",
        "llama-3.1-8b-instant",
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
        "qwen/qwen3-32b",
    },
    "openai": {
        "gpt-4o",
        "gpt-4o-mini",
        "gpt-4.1",
        "gpt-4.1-mini",
        "o3",
        "o4-mini",
        "gpt-5",
        "gpt-5-mini",
    },
    "anthropic": {
        "claude-sonnet-4-20250514",
        "claude-3-7-sonnet-20250219",
        "claude-3-5-sonnet-20241022",
        "claude-3-5-haiku-20241022",
    },
    "google": {
        "gemini-2.5-pro",
        "gemini-2.5-flash",
        "gemini-2.0-flash",
    },
    "ollama": set(),
}

_SECRET_PATTERN = re.compile(
    r"(sk-(?:ant-|or-|proj-)?[A-Za-z0-9_-]{8,}|gsk_[A-Za-z0-9_-]{8,}|AIza[A-Za-z0-9_-]{8,})",
    re.IGNORECASE,
)


class LLMModelPricing(BaseModel):
    prompt_per_1m: Optional[float] = None
    completion_per_1m: Optional[float] = None
    currency: str = "USD"
    display: Optional[str] = None


class LLMModelMetadata(BaseModel):
    id: str
    name: str
    provider: str
    category: str = "other"  # recommended | free | paid | production | preview | other
    categories: list[str] = Field(default_factory=list)
    is_free: bool = False
    is_preview: bool = False
    is_deprecated: bool = False
    is_recommended: bool = False
    pricing: Optional[LLMModelPricing] = None
    context_length: Optional[int] = None
    modalities: list[str] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)
    description: Optional[str] = None
    owned_by: Optional[str] = None


class LLMModelCatalogResponse(BaseModel):
    provider: str
    models: list[str] = Field(default_factory=list)
    catalog: list[LLMModelMetadata] = Field(default_factory=list)
    cached: bool = False
    source: str = "live"  # live | baseline
    fetched_at: str
    warnings: list[str] = Field(default_factory=list)


class CatalogFetchError(Exception):
    """Structured non-leaking error raised when fetching or validating provider catalogs."""

    def __init__(self, status_code: int, detail: str, retryable: bool = False):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail
        self.retryable = retryable


_CACHE_LOCK = threading.Lock()
_CATALOG_CACHE: dict[tuple[str, str, str], tuple[float, LLMModelCatalogResponse]] = {}


def clear_catalog_cache() -> None:
    """Clear in-memory provider catalog cache (used in tests and cache invalidation)."""
    with _CACHE_LOCK:
        _CATALOG_CACHE.clear()


def normalize_provider(provider: str) -> str:
    raw = (provider or "").strip().lower()
    normalized = PROVIDER_ALIASES.get(raw, raw)
    if normalized not in SUPPORTED_PROVIDERS:
        supported = ", ".join(sorted(SUPPORTED_PROVIDERS))
        raise CatalogFetchError(400, f"Unsupported LLM provider '{provider}'. Supported providers: {supported}.")
    return normalized


def sanitize_error_text(text: str, extra_secrets: Iterable[Optional[str]] = ()) -> str:
    """Remove any API keys or secret tokens from exception/error strings."""
    cleaned = redact_sensitive(text or "")
    for secret in extra_secrets:
        if secret and len(secret) >= 4:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    cleaned = _SECRET_PATTERN.sub("[REDACTED]", cleaned)
    return cleaned


def build_tenant_cache_scope(user_id: Optional[str], team_id: Optional[str]) -> str:
    """Build a strict tenant/user isolation key for authenticated catalog caches."""
    if team_id and user_id:
        return f"team:{team_id}:user:{user_id}"
    if user_id:
        return f"user:{user_id}"
    return "anonymous"


def _key_digest(api_key: Optional[str]) -> str:
    if not api_key:
        return "none"
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def _humanize_model_id(model_id: str) -> str:
    base = model_id.split("/")[-1]
    base = base.removesuffix(":free")
    tokens = base.replace("_", "-").split("-")
    formatted: list[str] = []
    for tok in tokens:
        low = tok.lower()
        if low in {"gpt", "oss", "ai", "vl", "r1", "v3", "v2"}:
            formatted.append(low.upper())
        elif re.match(r"^\d+(\.\d+)?[bm]?$", low):
            formatted.append(low.upper() if low.endswith("b") else low)
        else:
            formatted.append(tok.capitalize())
    return " ".join(formatted) if formatted else model_id


def _parse_float(value: Any) -> Optional[float]:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
        if parsed < 0:
            return None
        return parsed
    except (TypeError, ValueError):
        return None


def _parse_int(value: Any) -> Optional[int]:
    if value is None or value == "":
        return None
    try:
        parsed = int(value)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError):
        return None


def _format_price_per_1m(val: float) -> str:
    if val == 0:
        return "$0"
    if val < 0.01:
        return f"${val:.4f}"
    if val < 1:
        return f"${val:.3f}"
    return f"${val:.2f}"


def _build_pricing(prompt_per_token: Any, completion_per_token: Any) -> tuple[bool, Optional[LLMModelPricing]]:
    prompt_f = _parse_float(prompt_per_token)
    completion_f = _parse_float(completion_per_token)
    if prompt_f is None and completion_f is None:
        return False, None

    p_1m = round((prompt_f or 0.0) * 1_000_000, 6)
    c_1m = round((completion_f or 0.0) * 1_000_000, 6)
    is_free = (prompt_f == 0.0) and (completion_f is None or completion_f == 0.0)
    if is_free:
        display = "Free"
    else:
        display = f"{_format_price_per_1m(p_1m)} / {_format_price_per_1m(c_1m)} per 1M"

    return is_free, LLMModelPricing(
        prompt_per_1m=p_1m,
        completion_per_1m=c_1m,
        currency="USD",
        display=display,
    )


def _dedupe_models(items: list[LLMModelMetadata]) -> list[LLMModelMetadata]:
    seen: set[str] = set()
    deduped: list[LLMModelMetadata] = []
    for item in items:
        if not item.id or item.id in seen:
            continue
        seen.add(item.id)
        deduped.append(item)
    return deduped


def _category_sort_rank(item: LLMModelMetadata) -> tuple[int, int, str]:
    rec_rank = 0 if item.is_recommended else 1
    if item.category == "free":
        cat_rank = 0
    elif item.category == "production":
        cat_rank = 1
    elif item.category == "paid":
        cat_rank = 2
    elif item.category == "preview":
        cat_rank = 3
    else:
        cat_rank = 4
    return (rec_rank, cat_rank, item.name.lower())


def _create_http_client(
    transport: Optional[httpx.BaseTransport] = None,
    timeout: float = DEFAULT_HTTP_TIMEOUT_SECONDS,
) -> httpx.Client:
    if transport is not None:
        return httpx.Client(timeout=timeout, transport=transport)
    return httpx.Client(timeout=timeout)


def _handle_http_error(
    provider: str,
    response: httpx.Response,
    secrets: Iterable[Optional[str]],
) -> CatalogFetchError:
    display = PROVIDER_DISPLAY_NAMES.get(provider, provider)
    status = response.status_code
    if status in (401, 403):
        return CatalogFetchError(400, f"Invalid or unauthorized API key for {display}.")
    if status == 429:
        return CatalogFetchError(429, f"{display} rate limit exceeded while fetching models. Please try again shortly.", retryable=True)
    if status >= 500:
        return CatalogFetchError(502, f"{display} API returned temporary server error ({status}).", retryable=True)
    raw_msg = sanitize_error_text(response.text[:200], secrets)
    return CatalogFetchError(502, f"Unable to fetch models from {display} (HTTP {status}): {raw_msg}".rstrip(": "))


# ── Provider-Specific Fetchers ───────────────────────────────────────────────

def _fetch_openrouter_models(
    client: httpx.Client,
    api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    headers: dict[str, str] = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    resp = client.get("https://openrouter.ai/api/v1/models", headers=headers)
    if resp.status_code >= 400:
        raise _handle_http_error("openrouter", resp, (api_key,))

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise CatalogFetchError(502, "Malformed response from OpenRouter model catalog.")

    recommended_ids = CURATED_RECOMMENDED_MODELS["openrouter"]
    results: list[LLMModelMetadata] = []
    warnings: list[str] = []

    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("id") or "").strip()
        if not mid:
            continue

        name = str(row.get("name") or "").strip() or _humanize_model_id(mid)
        pricing_raw = row.get("pricing") if isinstance(row.get("pricing"), dict) else {}
        is_free_by_pricing, pricing = _build_pricing(
            pricing_raw.get("prompt"),
            pricing_raw.get("completion"),
        )

        # Prefer official pricing metadata when available; fall back to `:free` / router ID
        if pricing is not None:
            is_free = is_free_by_pricing or (mid == "openrouter/free")
        else:
            is_free = mid == "openrouter/free" or mid.endswith(":free")
            if is_free:
                pricing = LLMModelPricing(prompt_per_1m=0.0, completion_per_1m=0.0, display="Free")

        arch = row.get("architecture") if isinstance(row.get("architecture"), dict) else {}
        input_mods = arch.get("input_modalities") if isinstance(arch.get("input_modalities"), list) else []
        output_mods = arch.get("output_modalities") if isinstance(arch.get("output_modalities"), list) else []
        modality_str = str(arch.get("modality") or "")
        modalities: list[str] = []
        for m in [*input_mods, *output_mods]:
            ms = str(m).strip().lower()
            if ms and ms not in modalities:
                modalities.append(ms)
        if not modalities and modality_str:
            modalities = [modality_str]

        top_provider = row.get("top_provider") if isinstance(row.get("top_provider"), dict) else {}
        context_length = _parse_int(row.get("context_length")) or _parse_int(top_provider.get("context_length"))

        is_recommended = mid in recommended_ids
        is_preview = "preview" in mid.lower() or "experimental" in mid.lower()
        primary_category = "free" if is_free else "paid"
        categories = [primary_category]
        if is_recommended:
            categories.append("recommended")
        if is_preview:
            categories.append("preview")

        capabilities: list[str] = ["chat"]
        if mid == "openrouter/free":
            capabilities.append("free-router")
        if "image" in modalities:
            capabilities.append("vision")
        supported_params = row.get("supported_parameters")
        if isinstance(supported_params, list):
            for p in supported_params:
                if p in ("tools", "reasoning", "structured_outputs") and p not in capabilities:
                    capabilities.append(p)

        results.append(
            LLMModelMetadata(
                id=mid,
                name=name,
                provider="openrouter",
                category=primary_category,
                categories=categories,
                is_free=is_free,
                is_preview=is_preview,
                is_deprecated=False,
                is_recommended=is_recommended,
                pricing=pricing,
                context_length=context_length,
                modalities=modalities or ["text"],
                capabilities=capabilities,
                description=(str(row.get("description") or "").strip()[:240] or None),
            )
        )

    deduped = sorted(_dedupe_models(results), key=_category_sort_rank)
    if not deduped:
        warnings.append("OpenRouter returned an empty model list.")
    return deduped, warnings


def _fetch_groq_models(
    client: httpx.Client,
    api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    if not api_key:
        raise CatalogFetchError(400, "Enter your Groq API key to load available models from Groq.")

    resp = client.get(
        "https://api.groq.com/openai/v1/models",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    if resp.status_code >= 400:
        raise _handle_http_error("groq", resp, (api_key,))

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise CatalogFetchError(502, "Malformed response from Groq model catalog.")

    recommended_ids = CURATED_RECOMMENDED_MODELS["groq"]
    results: list[LLMModelMetadata] = []
    warnings: list[str] = []

    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("id") or "").strip()
        if not mid:
            continue
        low = mid.lower()
        # Exclude speech-to-text / pure TTS audio models from chat LLM selector
        if "whisper" in low or "playai-tts" in low or low.startswith("distil-whisper"):
            continue

        is_deprecated = (row.get("active") is False) or ("deprecated" in low)
        raw_status = str(row.get("status") or "").strip().lower()
        is_preview = (
            raw_status == "preview"
            or "preview" in low
            or "-exp" in low
            or low.startswith("meta-llama/llama-4-")
            or low.startswith("moonshotai/")
        )

        if is_deprecated:
            primary_category = "other"
        elif is_preview:
            primary_category = "preview"
        else:
            primary_category = "production"

        is_recommended = (mid in recommended_ids) and not is_deprecated
        categories = [primary_category]
        if is_recommended:
            categories.append("recommended")

        display_name = str(row.get("display_name") or row.get("name") or "").strip() or _humanize_model_id(mid)
        context_length = _parse_int(row.get("context_window")) or _parse_int(row.get("context_length"))
        owned_by = str(row.get("owned_by") or "").strip() or None

        modalities = ["text"]
        capabilities = ["chat"]
        if "vision" in low or "llama-4" in low:
            modalities.append("image")
            capabilities.append("vision")
        if "guard" in low:
            capabilities.append("safety")

        results.append(
            LLMModelMetadata(
                id=mid,
                name=display_name,
                provider="groq",
                category=primary_category,
                categories=categories,
                is_free=False,
                is_preview=is_preview,
                is_deprecated=is_deprecated,
                is_recommended=is_recommended,
                context_length=context_length,
                modalities=modalities,
                capabilities=capabilities,
                owned_by=owned_by,
            )
        )

    deduped = sorted(_dedupe_models(results), key=_category_sort_rank)
    if not deduped:
        warnings.append("No compatible chat models were returned by Groq.")
    return deduped, warnings


def _is_openai_chat_compatible(model_id: str) -> bool:
    low = model_id.lower()
    excluded_substrings = (
        "embedding",
        "whisper",
        "dall-e",
        "tts",
        "transcribe",
        "moderation",
        "realtime",
        "audio",
        "instruct",
        "babbage",
        "davinci",
        "sora",
        "search-preview",
        "image-",
    )
    if any(tok in low for tok in excluded_substrings):
        return False
    return low.startswith(("gpt-", "o1", "o3", "o4", "chatgpt-"))


def _fetch_openai_models(
    client: httpx.Client,
    api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    if not api_key:
        raise CatalogFetchError(400, "Enter your OpenAI API key to load available models from OpenAI.")

    resp = client.get(
        "https://api.openai.com/v1/models",
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
    )
    if resp.status_code >= 400:
        raise _handle_http_error("openai", resp, (api_key,))

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise CatalogFetchError(502, "Malformed response from OpenAI model catalog.")

    recommended_ids = CURATED_RECOMMENDED_MODELS["openai"]
    results: list[LLMModelMetadata] = []
    warnings: list[str] = []

    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("id") or "").strip()
        if not mid or not _is_openai_chat_compatible(mid):
            continue

        low = mid.lower()
        is_preview = "preview" in low
        is_recommended = mid in recommended_ids
        primary_category = "preview" if is_preview else "production"
        categories = [primary_category]
        if is_recommended:
            categories.append("recommended")

        capabilities = ["chat"]
        if low.startswith(("o1", "o3", "o4")):
            capabilities.append("reasoning")

        results.append(
            LLMModelMetadata(
                id=mid,
                name=_humanize_model_id(mid),
                provider="openai",
                category=primary_category,
                categories=categories,
                is_free=False,
                is_preview=is_preview,
                is_recommended=is_recommended,
                modalities=["text"],
                capabilities=capabilities,
                owned_by=str(row.get("owned_by") or "openai"),
            )
        )

    deduped = sorted(_dedupe_models(results), key=_category_sort_rank)
    if not deduped:
        warnings.append("No compatible OpenAI chat models found for this API key.")
    return deduped, warnings


def _fetch_anthropic_models(
    client: httpx.Client,
    api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    if not api_key:
        raise CatalogFetchError(400, "Enter your Anthropic API key to load available models from Anthropic.")

    resp = client.get(
        "https://api.anthropic.com/v1/models",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "Accept": "application/json",
        },
    )
    if resp.status_code >= 400:
        raise _handle_http_error("anthropic", resp, (api_key,))

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise CatalogFetchError(502, "Malformed response from Anthropic model catalog.")

    recommended_ids = CURATED_RECOMMENDED_MODELS["anthropic"]
    results: list[LLMModelMetadata] = []
    warnings: list[str] = []

    for row in payload["data"]:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("id") or "").strip()
        if not mid:
            continue
        display_name = str(row.get("display_name") or "").strip() or _humanize_model_id(mid)
        low = mid.lower()
        is_preview = "preview" in low or "experimental" in low
        is_recommended = (mid in recommended_ids) or ("sonnet-4" in low) or ("3-7-sonnet" in low)
        primary_category = "preview" if is_preview else "production"
        categories = [primary_category]
        if is_recommended:
            categories.append("recommended")

        context_length = _parse_int(row.get("max_input_tokens")) or _parse_int(row.get("context_length"))

        results.append(
            LLMModelMetadata(
                id=mid,
                name=display_name,
                provider="anthropic",
                category=primary_category,
                categories=categories,
                is_free=False,
                is_preview=is_preview,
                is_recommended=is_recommended,
                context_length=context_length,
                modalities=["text", "image"],
                capabilities=["chat", "vision", "tools"],
                owned_by="Anthropic",
            )
        )

    deduped = sorted(_dedupe_models(results), key=_category_sort_rank)
    if not deduped:
        warnings.append("Anthropic returned an empty model list.")
    return deduped, warnings


def _fetch_google_models(
    client: httpx.Client,
    api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    if not api_key:
        raise CatalogFetchError(400, "Enter your Google Gemini API key to load available models from Google AI.")

    # Use header authentication (`x-goog-api-key`) instead of `?key=` URL query params so secrets never reach URL logs.
    resp = client.get(
        "https://generativelanguage.googleapis.com/v1beta/models",
        headers={"x-goog-api-key": api_key, "Accept": "application/json"},
    )
    if resp.status_code >= 400:
        raise _handle_http_error("google", resp, (api_key,))

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise CatalogFetchError(502, "Malformed response from Google Gemini model catalog.")

    recommended_ids = CURATED_RECOMMENDED_MODELS["google"]
    results: list[LLMModelMetadata] = []
    warnings: list[str] = []

    for row in payload["models"]:
        if not isinstance(row, dict):
            continue
        raw_name = str(row.get("name") or "").strip()
        methods = row.get("supportedGenerationMethods")
        if not raw_name or not isinstance(methods, list) or "generateContent" not in methods:
            continue

        mid = raw_name.removeprefix("models/")
        low = mid.lower()
        if any(skip in low for skip in ("embedding", "aqa", "imagen", "veo")):
            continue

        display_name = str(row.get("displayName") or "").strip() or _humanize_model_id(mid)
        description = str(row.get("description") or "").strip()[:240] or None
        is_preview = ("preview" in low) or ("-exp" in low) or ("experimental" in display_name.lower())
        is_deprecated = "deprecated" in (description or "").lower()
        is_recommended = (mid in recommended_ids) and not is_deprecated

        if is_deprecated:
            primary_category = "other"
        elif is_preview:
            primary_category = "preview"
        else:
            primary_category = "production"

        categories = [primary_category]
        if is_recommended:
            categories.append("recommended")

        context_length = _parse_int(row.get("inputTokenLimit"))

        results.append(
            LLMModelMetadata(
                id=mid,
                name=display_name,
                provider="google",
                category=primary_category,
                categories=categories,
                is_free=False,
                is_preview=is_preview,
                is_deprecated=is_deprecated,
                is_recommended=is_recommended,
                context_length=context_length,
                modalities=["text", "image"],
                capabilities=["chat", "vision", "tools"],
                description=description,
                owned_by="Google",
            )
        )

    deduped = sorted(_dedupe_models(results), key=_category_sort_rank)
    if not deduped:
        warnings.append("No compatible Gemini generateContent models found for this API key.")
    return deduped, warnings


def _fetch_ollama_models(
    client: httpx.Client,
    _api_key: Optional[str],
) -> tuple[list[LLMModelMetadata], list[str]]:
    resp = client.get("http://localhost:11434/api/tags")
    if resp.status_code >= 400:
        raise _handle_http_error("ollama", resp, ())

    payload = resp.json()
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise CatalogFetchError(502, "Malformed response from local Ollama service.")

    results: list[LLMModelMetadata] = []
    warnings: list[str] = []
    for row in payload["models"]:
        if not isinstance(row, dict):
            continue
        mid = str(row.get("name") or "").strip()
        if not mid:
            continue
        results.append(
            LLMModelMetadata(
                id=mid,
                name=mid,
                provider="ollama",
                category="production",
                categories=["production"],
                is_free=True,
                modalities=["text"],
                capabilities=["chat", "local"],
                owned_by="Ollama",
            )
        )

    deduped = _dedupe_models(results)
    if not deduped:
        warnings.append("No local Ollama models detected.")
    return deduped, warnings


_FETCHERS: dict[
    str,
    Callable[[httpx.Client, Optional[str]], tuple[list[LLMModelMetadata], list[str]]],
] = {
    "openrouter": _fetch_openrouter_models,
    "groq": _fetch_groq_models,
    "openai": _fetch_openai_models,
    "anthropic": _fetch_anthropic_models,
    "google": _fetch_google_models,
    "ollama": _fetch_ollama_models,
}


# ── Baseline Catalogs (used before an API key is entered or when local Ollama is offline) ──

def _build_baseline_catalog(provider: str) -> list[LLMModelMetadata]:
    """Return known official catalog entries for a provider so the selector is never empty."""
    specs: dict[str, list[dict[str, Any]]] = {
        "openrouter": [
            {"id": "openrouter/free", "name": "OpenRouter: Free Models Router", "category": "free", "is_free": True, "is_recommended": True, "ctx": 200000, "pricing": LLMModelPricing(prompt_per_1m=0.0, completion_per_1m=0.0, display="Free"), "caps": ["chat", "free-router"]},
            {"id": "deepseek/deepseek-r1:free", "name": "DeepSeek: R1 (free)", "category": "free", "is_free": True, "is_recommended": True, "ctx": 163840, "pricing": LLMModelPricing(prompt_per_1m=0.0, completion_per_1m=0.0, display="Free"), "caps": ["chat", "reasoning"]},
            {"id": "meta-llama/llama-3.3-70b-instruct:free", "name": "Meta: Llama 3.3 70B Instruct (free)", "category": "free", "is_free": True, "is_recommended": True, "ctx": 131072, "pricing": LLMModelPricing(prompt_per_1m=0.0, completion_per_1m=0.0, display="Free"), "caps": ["chat"]},
            {"id": "google/gemini-2.5-flash", "name": "Google: Gemini 2.5 Flash", "category": "paid", "is_free": False, "is_recommended": True, "ctx": 1048576, "caps": ["chat", "vision"]},
            {"id": "anthropic/claude-sonnet-4", "name": "Anthropic: Claude Sonnet 4", "category": "paid", "is_free": False, "is_recommended": True, "ctx": 200000, "caps": ["chat", "vision", "tools"]},
            {"id": "openai/gpt-4o-mini", "name": "OpenAI: GPT-4o Mini", "category": "paid", "is_free": False, "is_recommended": True, "ctx": 128000, "caps": ["chat", "vision"]},
        ],
        "groq": [
            {"id": "llama-3.3-70b-versatile", "name": "Llama 3.3 70B Versatile", "category": "production", "is_recommended": True, "ctx": 131072, "owned_by": "Meta", "caps": ["chat"]},
            {"id": "llama-3.1-8b-instant", "name": "Llama 3.1 8B Instant", "category": "production", "is_recommended": True, "ctx": 131072, "owned_by": "Meta", "caps": ["chat"]},
            {"id": "openai/gpt-oss-120b", "name": "OpenAI GPT-OSS 120B", "category": "production", "is_recommended": True, "ctx": 131072, "owned_by": "OpenAI", "caps": ["chat", "reasoning"]},
            {"id": "openai/gpt-oss-20b", "name": "OpenAI GPT-OSS 20B", "category": "production", "is_recommended": True, "ctx": 131072, "owned_by": "OpenAI", "caps": ["chat"]},
            {"id": "qwen/qwen3-32b", "name": "Qwen 3 32B", "category": "production", "is_recommended": True, "ctx": 131072, "owned_by": "Alibaba Cloud", "caps": ["chat"]},
            {"id": "meta-llama/llama-4-scout-17b-16e-instruct", "name": "Llama 4 Scout 17B 16E Instruct", "category": "preview", "is_preview": True, "ctx": 131072, "owned_by": "Meta", "mods": ["text", "image"], "caps": ["chat", "vision"]},
            {"id": "meta-llama/llama-4-maverick-17b-128e-instruct", "name": "Llama 4 Maverick 17B 128E Instruct", "category": "preview", "is_preview": True, "ctx": 131072, "owned_by": "Meta", "mods": ["text", "image"], "caps": ["chat", "vision"]},
            {"id": "gemma2-9b-it", "name": "Gemma 2 9B IT", "category": "production", "ctx": 8192, "owned_by": "Google", "caps": ["chat"]},
        ],
        "openai": [
            {"id": "gpt-4o", "name": "GPT-4o", "category": "production", "is_recommended": True, "ctx": 128000, "owned_by": "OpenAI", "mods": ["text", "image"], "caps": ["chat", "vision"]},
            {"id": "gpt-4o-mini", "name": "GPT-4o Mini", "category": "production", "is_recommended": True, "ctx": 128000, "owned_by": "OpenAI", "mods": ["text", "image"], "caps": ["chat", "vision"]},
            {"id": "gpt-4.1", "name": "GPT-4.1", "category": "production", "is_recommended": True, "ctx": 1047576, "owned_by": "OpenAI", "caps": ["chat"]},
            {"id": "gpt-4.1-mini", "name": "GPT-4.1 Mini", "category": "production", "is_recommended": True, "ctx": 1047576, "owned_by": "OpenAI", "caps": ["chat"]},
            {"id": "o3", "name": "o3", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "OpenAI", "caps": ["chat", "reasoning"]},
            {"id": "o4-mini", "name": "o4-mini", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "OpenAI", "caps": ["chat", "reasoning"]},
            {"id": "gpt-5", "name": "GPT-5", "category": "production", "is_recommended": True, "ctx": 400000, "owned_by": "OpenAI", "caps": ["chat", "reasoning"]},
            {"id": "gpt-5-mini", "name": "GPT-5 Mini", "category": "production", "is_recommended": True, "ctx": 400000, "owned_by": "OpenAI", "caps": ["chat", "reasoning"]},
            {"id": "gpt-4.1-nano", "name": "GPT-4.1 Nano", "category": "production", "ctx": 1047576, "owned_by": "OpenAI", "caps": ["chat"]},
        ],
        "anthropic": [
            {"id": "claude-sonnet-4-20250514", "name": "Claude Sonnet 4", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "Anthropic", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "claude-3-7-sonnet-20250219", "name": "Claude 3.7 Sonnet", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "Anthropic", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "claude-3-5-sonnet-20241022", "name": "Claude 3.5 Sonnet", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "Anthropic", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "claude-3-5-haiku-20241022", "name": "Claude 3.5 Haiku", "category": "production", "is_recommended": True, "ctx": 200000, "owned_by": "Anthropic", "caps": ["chat", "tools"]},
            {"id": "claude-opus-4-20250514", "name": "Claude Opus 4", "category": "production", "ctx": 200000, "owned_by": "Anthropic", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
        ],
        "google": [
            {"id": "gemini-2.5-pro", "name": "Gemini 2.5 Pro", "category": "production", "is_recommended": True, "ctx": 1048576, "owned_by": "Google", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "gemini-2.5-flash", "name": "Gemini 2.5 Flash", "category": "production", "is_recommended": True, "ctx": 1048576, "owned_by": "Google", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "gemini-2.0-flash", "name": "Gemini 2.0 Flash", "category": "production", "is_recommended": True, "ctx": 1048576, "owned_by": "Google", "mods": ["text", "image"], "caps": ["chat", "vision", "tools"]},
            {"id": "gemini-2.5-flash-lite", "name": "Gemini 2.5 Flash-Lite", "category": "production", "ctx": 1048576, "owned_by": "Google", "caps": ["chat", "tools"]},
            {"id": "gemini-1.5-pro", "name": "Gemini 1.5 Pro", "category": "production", "ctx": 2097152, "owned_by": "Google", "mods": ["text", "image"], "caps": ["chat", "vision"]},
        ],
        "ollama": [
            {"id": "llama3.3:latest", "name": "llama3.3:latest", "category": "production", "is_free": True, "owned_by": "Ollama", "caps": ["chat", "local"]},
            {"id": "llama3.1:8b", "name": "llama3.1:8b", "category": "production", "is_free": True, "owned_by": "Ollama", "caps": ["chat", "local"]},
            {"id": "qwen2.5:14b", "name": "qwen2.5:14b", "category": "production", "is_free": True, "owned_by": "Ollama", "caps": ["chat", "local"]},
            {"id": "mistral:latest", "name": "mistral:latest", "category": "production", "is_free": True, "owned_by": "Ollama", "caps": ["chat", "local"]},
            {"id": "deepseek-r1:8b", "name": "deepseek-r1:8b", "category": "production", "is_free": True, "owned_by": "Ollama", "caps": ["chat", "local"]},
        ],
    }

    rows = specs.get(provider, [])
    catalog: list[LLMModelMetadata] = []
    for row in rows:
        cat = row.get("category", "production")
        cats = [cat]
        if row.get("is_recommended"):
            cats.append("recommended")
        catalog.append(
            LLMModelMetadata(
                id=row["id"],
                name=row["name"],
                provider=provider,
                category=cat,
                categories=cats,
                is_free=bool(row.get("is_free", False)),
                is_preview=bool(row.get("is_preview", False)),
                is_recommended=bool(row.get("is_recommended", False)),
                pricing=row.get("pricing"),
                context_length=row.get("ctx"),
                modalities=list(row.get("mods", ["text"])),
                capabilities=list(row.get("caps", ["chat"])),
                owned_by=row.get("owned_by"),
            )
        )
    return sorted(_dedupe_models(catalog), key=_category_sort_rank)


# ── Public Service API ───────────────────────────────────────────────────────

def get_provider_models(
    provider: str,
    api_key: Optional[str] = None,
    *,
    user_id: Optional[str] = None,
    team_id: Optional[str] = None,
    force_refresh: bool = False,
    transport: Optional[httpx.BaseTransport] = None,
) -> LLMModelCatalogResponse:
    """Fetch and normalize official models for the specified provider with tenant-isolated caching."""
    normalized = normalize_provider(provider)
    tenant_scope = build_tenant_cache_scope(user_id, team_id)

    # For providers whose `/models` endpoint requires an API key, serve the known baseline catalog
    # immediately when no key is provided yet so the selector always stays populated.
    if normalized in ("groq", "openai", "anthropic", "google") and not api_key:
        baseline = _build_baseline_catalog(normalized)
        display = PROVIDER_DISPLAY_NAMES.get(normalized, normalized)
        return LLMModelCatalogResponse(
            provider=normalized,
            models=[m.id for m in baseline],
            catalog=baseline,
            cached=False,
            source="baseline",
            fetched_at=datetime.now(timezone.utc).isoformat(),
            warnings=[
                f"Showing standard {display} models. Enter your {display} API key to load your account's live model list."
            ],
        )

    # OpenRouter's public `/models` endpoint returns the full catalog even without a key;
    # share public cache cleanly ONLY when no API key is attached.
    if normalized == "openrouter" and not api_key:
        cache_key = ("__public__", normalized, "public")
    else:
        cache_key = (tenant_scope, normalized, _key_digest(api_key))

    now = time.monotonic()
    if not force_refresh:
        with _CACHE_LOCK:
            cached_entry = _CATALOG_CACHE.get(cache_key)
            if cached_entry is not None:
                expires_at, cached_payload = cached_entry
                if now < expires_at:
                    return cached_payload.model_copy(update={"cached": True})

    fetcher = _FETCHERS[normalized]
    display = PROVIDER_DISPLAY_NAMES.get(normalized, normalized)
    try:
        with _create_http_client(transport=transport) as client:
            catalog, warnings = fetcher(client, api_key)
            source = "live"
    except CatalogFetchError:
        raise
    except httpx.TimeoutException:
        if normalized == "ollama":
            baseline = _build_baseline_catalog("ollama")
            return LLMModelCatalogResponse(
                provider="ollama",
                models=[m.id for m in baseline],
                catalog=baseline,
                cached=False,
                source="baseline",
                fetched_at=datetime.now(timezone.utc).isoformat(),
                warnings=["Local Ollama daemon timed out; showing common Ollama model IDs."],
            )
        raise CatalogFetchError(504, f"Timed out while contacting {display} model catalog API.", retryable=True)
    except httpx.RequestError as exc:
        if normalized == "ollama":
            baseline = _build_baseline_catalog("ollama")
            return LLMModelCatalogResponse(
                provider="ollama",
                models=[m.id for m in baseline],
                catalog=baseline,
                cached=False,
                source="baseline",
                fetched_at=datetime.now(timezone.utc).isoformat(),
                warnings=["Local Ollama daemon is not reachable on localhost:11434; showing common Ollama model IDs."],
            )
        safe_msg = sanitize_error_text(str(exc), (api_key,))
        raise CatalogFetchError(502, f"Unable to reach {display} API: {safe_msg}", retryable=True)
    except ValueError:
        raise CatalogFetchError(502, f"Invalid JSON response received from {display} API.")
    except Exception as exc:
        safe_msg = sanitize_error_text(str(exc), (api_key,))
        logger.warning("Unexpected error fetching %s catalog: %s", normalized, safe_msg)
        raise CatalogFetchError(502, f"Unexpected error fetching models from {display}.")

    response = LLMModelCatalogResponse(
        provider=normalized,
        models=[m.id for m in catalog],
        catalog=catalog,
        cached=False,
        source=source,
        fetched_at=datetime.now(timezone.utc).isoformat(),
        warnings=warnings,
    )

    with _CACHE_LOCK:
        _CATALOG_CACHE[cache_key] = (time.monotonic() + CATALOG_CACHE_TTL_SECONDS, response)

    return response


def validate_provider_api_key(
    provider: str,
    api_key: str,
    *,
    user_id: Optional[str] = None,
    team_id: Optional[str] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> None:
    """Verify a newly supplied BYOK API key against the official provider endpoint."""
    normalized = normalize_provider(provider)
    if normalized == "ollama":
        return
    if not api_key or not api_key.strip():
        raise CatalogFetchError(400, f"API key for {PROVIDER_DISPLAY_NAMES[normalized]} cannot be empty.")

    if normalized == "openrouter":
        try:
            with _create_http_client(transport=transport) as client:
                resp = client.get(
                    "https://openrouter.ai/api/v1/key",
                    headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
                )
                if resp.status_code in (401, 403):
                    raise CatalogFetchError(400, "Invalid or unauthorized API key for OpenRouter.")
                if resp.status_code >= 500:
                    raise CatalogFetchError(502, f"OpenRouter key verification temporarily unavailable ({resp.status_code}).", retryable=True)
        except CatalogFetchError:
            raise
        except httpx.TimeoutException:
            raise CatalogFetchError(504, "Timed out while verifying OpenRouter API key.", retryable=True)
        except httpx.RequestError as exc:
            safe_msg = sanitize_error_text(str(exc), (api_key,))
            raise CatalogFetchError(502, f"Unable to verify OpenRouter API key: {safe_msg}", retryable=True)
        return

    # For Groq, OpenAI, Anthropic, and Google Gemini, `/models` validates the API key directly.
    get_provider_models(
        normalized,
        api_key,
        user_id=user_id,
        team_id=team_id,
        force_refresh=True,
        transport=transport,
    )


def validate_llm_selection(
    provider: str,
    model_id: Optional[str],
    api_key: Optional[str] = None,
    *,
    effective_api_key: Optional[str] = None,
    allow_custom_model: bool = False,
    existing_saved_provider: Optional[str] = None,
    existing_saved_model: Optional[str] = None,
    user_id: Optional[str] = None,
    team_id: Optional[str] = None,
    transport: Optional[httpx.BaseTransport] = None,
) -> str:
    """
    Validate provider + optional new key + model selection.
    Returns normalized provider name.
    """
    normalized = normalize_provider(provider)
    key_for_catalog = api_key or effective_api_key

    if model_id is not None:
        cleaned_model = model_id.strip()
        if not cleaned_model:
            raise CatalogFetchError(400, "Selected model cannot be empty.")
        if len(cleaned_model) > 100:
            raise CatalogFetchError(400, "Model ID exceeds maximum length of 100 characters.")

    if api_key and normalized != "ollama":
        validate_provider_api_key(
            normalized,
            api_key,
            user_id=user_id,
            team_id=team_id,
            transport=transport,
        )

    if model_id is None or allow_custom_model:
        return normalized

    cleaned_model = model_id.strip()
    # Preserve backward compatibility if keeping existing saved model for same provider without new key
    if (
        existing_saved_provider
        and normalize_provider(existing_saved_provider) == normalized
        and existing_saved_model == cleaned_model
        and not api_key
    ):
        return normalized

    if normalized == "openrouter" or key_for_catalog:
        catalog_resp = get_provider_models(
            normalized,
            key_for_catalog,
            user_id=user_id,
            team_id=team_id,
            force_refresh=False,
            transport=transport,
        )
        known_ids = set(catalog_resp.models)
        if known_ids and cleaned_model not in known_ids:
            display = PROVIDER_DISPLAY_NAMES.get(normalized, normalized)
            raise CatalogFetchError(
                400,
                f"Model '{cleaned_model}' was not found in the {display} catalog. Enable Custom Model if you want to use an unlisted model ID.",
            )

    return normalized
