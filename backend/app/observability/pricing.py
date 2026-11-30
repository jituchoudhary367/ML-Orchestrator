"""Versioned LLM Provider Pricing Catalog & Cost Calculator.

Computes estimated LLM call cost ONLY when an explicit configured pricing rule
exists for the (provider, model). Never fabricates costs for unpriced models.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

PRICING_CATALOG_VERSION = "2026-11-01"


@dataclass(frozen=True)
class ModelPricing:
    provider: str
    model_pattern: str
    input_per_1m_usd: float
    output_per_1m_usd: float
    tier: Literal["paid", "free", "local"] = "paid"


# Configured pricing per 1M tokens (USD)
MODEL_PRICING_TABLE: tuple[ModelPricing, ...] = (
    # OpenAI
    ModelPricing("openai", "gpt-4o-mini", 0.15, 0.60, "paid"),
    ModelPricing("openai", "gpt-4o", 2.50, 10.00, "paid"),
    ModelPricing("openai", "gpt-4-turbo", 10.00, 30.00, "paid"),
    ModelPricing("openai", "gpt-3.5-turbo", 0.50, 1.50, "paid"),
    # Groq (configured published API tiers)
    ModelPricing("groq", "llama3-70b-8192", 0.59, 0.79, "paid"),
    ModelPricing("groq", "llama-3.1-70b-versatile", 0.59, 0.79, "paid"),
    ModelPricing("groq", "llama-3.3-70b-versatile", 0.59, 0.79, "paid"),
    ModelPricing("groq", "llama-3.1-8b-instant", 0.05, 0.08, "paid"),
    ModelPricing("groq", "mixtral-8x7b-32768", 0.24, 0.24, "paid"),
    # OpenRouter free endpoints
    ModelPricing("openrouter", ":free", 0.0, 0.0, "free"),
    # Local Ollama
    ModelPricing("ollama", "*", 0.0, 0.0, "local"),
)


def infer_provider_from_base_url(base_url: str | None) -> str:
    if not base_url:
        return "unknown"
    url = base_url.lower()
    if "openai.com" in url:
        return "openai"
    if "groq.com" in url:
        return "groq"
    if "openrouter.ai" in url:
        return "openrouter"
    if "anthropic.com" in url:
        return "anthropic"
    if "generativelanguage.googleapis.com" in url:
        return "google"
    if "localhost" in url or "127.0.0.1" in url or "ollama" in url:
        return "ollama"
    return "custom"


def calculate_llm_cost(
    provider: str | None,
    model: str | None,
    prompt_tokens: int,
    completion_tokens: int,
) -> tuple[float | None, str]:
    """
    Calculate estimated USD cost for an LLM invocation.

    Returns:
        (cost_usd | None, cost_source)
        cost_source in {"estimated_pricing_table", "free_tier", "local_inference", "unavailable"}
    """
    prov = (provider or "").strip().lower()
    mod = (model or "").strip().lower()

    if prov == "ollama":
        return 0.0, "local_inference"

    if ":free" in mod:
        return 0.0, "free_tier"

    for rule in MODEL_PRICING_TABLE:
        if prov and rule.provider != prov:
            continue
        if rule.model_pattern == "*" or rule.model_pattern in mod:
            if rule.tier == "free":
                return 0.0, "free_tier"
            if rule.tier == "local":
                return 0.0, "local_inference"
            in_cost = (max(0, prompt_tokens) / 1_000_000.0) * rule.input_per_1m_usd
            out_cost = (max(0, completion_tokens) / 1_000_000.0) * rule.output_per_1m_usd
            return round(in_cost + out_cost, 8), "estimated_pricing_table"

    # Also allow match by known model name even if provider string was generic/custom
    if mod:
        for rule in MODEL_PRICING_TABLE:
            if rule.model_pattern != "*" and rule.model_pattern in mod:
                if rule.tier == "free":
                    return 0.0, "free_tier"
                in_cost = (max(0, prompt_tokens) / 1_000_000.0) * rule.input_per_1m_usd
                out_cost = (max(0, completion_tokens) / 1_000_000.0) * rule.output_per_1m_usd
                return round(in_cost + out_cost, 8), "estimated_pricing_table"

    return None, "unavailable"


def list_pricing_catalog() -> dict:
    return {
        "version": PRICING_CATALOG_VERSION,
        "currency": "USD",
        "models": [
            {
                "provider": r.provider,
                "model_pattern": r.model_pattern,
                "input_per_1m_usd": r.input_per_1m_usd,
                "output_per_1m_usd": r.output_per_1m_usd,
                "tier": r.tier,
            }
            for r in MODEL_PRICING_TABLE
        ],
    }
