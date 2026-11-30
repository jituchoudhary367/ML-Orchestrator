"""Tests for BYOK provider-specific model catalogs, validation, caching, and security."""

from __future__ import annotations

import json
import uuid
from unittest.mock import patch

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.database.models  # noqa: F401
from app.api.auth import (
    ListLLMModelsRequest,
    UpdateLLMSettingsRequest,
    fetch_llm_models_catalog,
    get_llm_settings,
    list_llm_models,
    update_llm_settings,
)
from app.database.base import Base
from app.database.models.user import Team, User, UserRole
from app.observability.pricing import infer_provider_from_base_url
from app.services.llm_catalog_service import (
    CatalogFetchError,
    clear_catalog_cache,
    get_provider_models,
    normalize_provider,
    validate_llm_selection,
)
from app.services.security import decrypt_api_key


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _reset_catalog_cache():
    clear_catalog_cache()
    yield
    clear_catalog_cache()


def _create_user(db, email: str, team_name: str = "Alpha") -> User:
    team = Team(id=str(uuid.uuid4()), name=f"{team_name}-{uuid.uuid4().hex[:6]}")
    db.add(team)
    db.flush()
    user = User(
        id=str(uuid.uuid4()),
        email=email,
        name="Tester",
        role=UserRole.data_scientist,
        team_id=team.id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


# ── 1. OpenRouter Catalog Tests ──────────────────────────────────────────────

def test_openrouter_pricing_based_free_detection_and_metadata():
    payload = {
        "data": [
            {
                "id": "openrouter/free",
                "name": "Free Models Router",
                "description": "Auto-routes among verified free models.",
                "context_length": 200000,
                "pricing": {"prompt": "0", "completion": "0"},
                "architecture": {"input_modalities": ["text"], "output_modalities": ["text"]},
                "supported_parameters": ["tools"],
            },
            {
                "id": "vendor/zero-cost-no-suffix",
                "name": "Vendor Zero Cost",
                "context_length": 64000,
                "pricing": {"prompt": "0.0", "completion": "0"},
                "architecture": {"input_modalities": ["text", "image"], "output_modalities": ["text"]},
            },
            {
                "id": "vendor/paid-not-free:free",
                "name": "Deceptive Suffix Paid",
                "context_length": 32768,
                "pricing": {"prompt": "0.0000015", "completion": "0.000006"},
                "architecture": {"modality": "text->text"},
            },
            {
                "id": "openrouter/free",
                "name": "Duplicate Router",
                "context_length": 200000,
                "pricing": {"prompt": "0", "completion": "0"},
            },
        ]
    }

    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))
    res = get_provider_models("openrouter", transport=transport)

    assert res.provider == "openrouter"
    assert res.models.count("openrouter/free") == 1  # deduplicated
    by_id = {m.id: m for m in res.catalog}

    router_model = by_id["openrouter/free"]
    assert router_model.is_free is True
    assert router_model.is_recommended is True
    assert router_model.category == "free"
    assert router_model.context_length == 200000
    assert router_model.pricing and router_model.pricing.display == "Free"

    zero_no_suffix = by_id["vendor/zero-cost-no-suffix"]
    assert zero_no_suffix.is_free is True
    assert "image" in zero_no_suffix.modalities
    assert "vision" in zero_no_suffix.capabilities

    deceptive_paid = by_id["vendor/paid-not-free:free"]
    assert deceptive_paid.is_free is False
    assert deceptive_paid.category == "paid"
    assert deceptive_paid.pricing is not None
    assert deceptive_paid.pricing.prompt_per_1m == pytest.approx(1.5)
    assert deceptive_paid.pricing.completion_per_1m == pytest.approx(6.0)


# ── 2. Groq Catalog Tests ────────────────────────────────────────────────────

def test_groq_production_vs_preview_and_filtering():
    captured_auth = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_auth.append(request.headers.get("authorization"))
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "llama-3.3-70b-versatile",
                        "owned_by": "Meta",
                        "active": True,
                        "context_window": 131072,
                    },
                    {
                        "id": "meta-llama/llama-4-scout-17b-16e-instruct",
                        "owned_by": "Meta",
                        "active": True,
                        "context_window": 131072,
                    },
                    {
                        "id": "deepseek-r1-distill-llama-70b-preview",
                        "owned_by": "DeepSeek",
                        "active": True,
                        "context_window": 128000,
                    },
                    {
                        "id": "old-deprecated-model",
                        "owned_by": "Other",
                        "active": False,
                        "context_window": 8192,
                    },
                    {
                        "id": "whisper-large-v3",
                        "owned_by": "OpenAI",
                        "active": True,
                        "context_window": 448,
                    },
                ]
            },
        )

    res = get_provider_models("groq", "gsk_test_key_123", transport=httpx.MockTransport(handler))
    assert captured_auth == ["Bearer gsk_test_key_123"]
    assert "whisper-large-v3" not in res.models

    by_id = {m.id: m for m in res.catalog}
    assert by_id["llama-3.3-70b-versatile"].category == "production"
    assert by_id["llama-3.3-70b-versatile"].is_recommended is True
    assert by_id["llama-3.3-70b-versatile"].context_length == 131072

    assert by_id["deepseek-r1-distill-llama-70b-preview"].is_preview is True
    assert by_id["deepseek-r1-distill-llama-70b-preview"].category == "preview"

    assert by_id["old-deprecated-model"].is_deprecated is True
    assert by_id["old-deprecated-model"].category == "other"


# ── 3. OpenAI, Anthropic, and Google Gemini Catalog Tests ────────────────────

def test_openai_filters_chat_models_only():
    payload = {
        "data": [
            {"id": "gpt-4o", "owned_by": "system"},
            {"id": "o4-mini", "owned_by": "openai"},
            {"id": "gpt-4o-realtime-preview", "owned_by": "openai"},
            {"id": "text-embedding-3-large", "owned_by": "openai"},
            {"id": "whisper-1", "owned_by": "openai"},
            {"id": "tts-1-hd", "owned_by": "openai"},
        ]
    }
    res = get_provider_models(
        "openai",
        "sk-openai-test-999",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json=payload)),
    )
    assert set(res.models) == {"gpt-4o", "o4-mini"}
    by_id = {m.id: m for m in res.catalog}
    assert "reasoning" in by_id["o4-mini"].capabilities
    assert by_id["gpt-4o"].is_recommended is True


def test_anthropic_headers_and_catalog():
    captured_headers = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured_headers["x-api-key"] = request.headers.get("x-api-key")
        captured_headers["anthropic-version"] = request.headers.get("anthropic-version")
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "type": "model",
                        "id": "claude-sonnet-4-20250514",
                        "display_name": "Claude Sonnet 4",
                    },
                    {
                        "type": "model",
                        "id": "claude-3-5-haiku-20241022",
                        "display_name": "Claude 3.5 Haiku",
                    },
                ]
            },
        )

    res = get_provider_models(
        "anthropic",
        "sk-ant-test-secret-001",
        transport=httpx.MockTransport(handler),
    )
    assert captured_headers == {
        "x-api-key": "sk-ant-test-secret-001",
        "anthropic-version": "2023-06-01",
    }
    assert res.models == ["claude-3-5-haiku-20241022", "claude-sonnet-4-20250514"]
    by_id = {m.id: m for m in res.catalog}
    assert by_id["claude-sonnet-4-20250514"].name == "Claude Sonnet 4"
    assert by_id["claude-sonnet-4-20250514"].is_recommended is True


def test_google_gemini_uses_header_not_query_param_and_filters_generate_content():
    captured_url = []
    captured_header = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured_url.append(str(request.url))
        captured_header.append(request.headers.get("x-goog-api-key"))
        return httpx.Response(
            200,
            json={
                "models": [
                    {
                        "name": "models/gemini-2.5-flash",
                        "displayName": "Gemini 2.5 Flash",
                        "inputTokenLimit": 1048576,
                        "supportedGenerationMethods": ["generateContent", "countTokens"],
                    },
                    {
                        "name": "models/gemini-2.5-pro-preview-06-05",
                        "displayName": "Gemini 2.5 Pro Preview",
                        "inputTokenLimit": 1048576,
                        "supportedGenerationMethods": ["generateContent"],
                    },
                    {
                        "name": "models/text-embedding-004",
                        "displayName": "Text Embedding 004",
                        "inputTokenLimit": 2048,
                        "supportedGenerationMethods": ["embedContent"],
                    },
                ]
            },
        )

    secret = "AIzaSecretGeminiKey12345"
    res = get_provider_models("gemini", secret, transport=httpx.MockTransport(handler))
    assert normalize_provider("gemini") == "google"
    assert secret not in captured_url[0]
    assert captured_header == [secret]
    assert set(res.models) == {"gemini-2.5-flash", "gemini-2.5-pro-preview-06-05"}

    by_id = {m.id: m for m in res.catalog}
    assert by_id["gemini-2.5-flash"].context_length == 1048576
    assert by_id["gemini-2.5-flash"].category == "production"
    assert by_id["gemini-2.5-pro-preview-06-05"].is_preview is True
    assert by_id["gemini-2.5-pro-preview-06-05"].category == "preview"


# ── 4. Error Handling, Rate Limits, Timeouts & Secret Redaction ──────────────

@pytest.mark.parametrize(
    ("status_code", "expected_http", "expected_snippet"),
    [
        (401, 400, "Invalid or unauthorized API key"),
        (403, 400, "Invalid or unauthorized API key"),
        (429, 429, "rate limit"),
    ],
)
def test_provider_http_errors_do_not_leak_secrets(status_code, expected_http, expected_snippet):
    secret = "gsk_super_secret_token_987654"

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, text=f"Rejected token {secret}")

    with pytest.raises(CatalogFetchError) as exc_info:
        get_provider_models("groq", secret, transport=httpx.MockTransport(handler))

    assert exc_info.value.status_code == expected_http
    assert expected_snippet.lower() in exc_info.value.detail.lower()
    assert secret not in exc_info.value.detail


def test_timeout_and_malformed_json_handled_gracefully():
    def timeout_handler(_request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("Request timed out with sk-or-v1-leakedkey123")

    with pytest.raises(CatalogFetchError) as timeout_exc:
        get_provider_models("openrouter", "sk-or-v1-leakedkey123", transport=httpx.MockTransport(timeout_handler))
    assert timeout_exc.value.status_code == 504
    assert "Timed out" in timeout_exc.value.detail
    assert "sk-or-v1-leakedkey123" not in timeout_exc.value.detail

    def bad_json_handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-valid-json")

    with pytest.raises(CatalogFetchError) as bad_json_exc:
        get_provider_models("openai", "sk-badjson-1234", transport=httpx.MockTransport(bad_json_handler))
    assert bad_json_exc.value.status_code == 502


# ── 5. Cache Hit, Refresh Bypass & Tenant Isolation ──────────────────────────

def test_catalog_cache_ttl_refresh_and_tenant_isolation():
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={"data": [{"id": f"gpt-4o-{calls}", "owned_by": "openai"}]},
        )

    transport = httpx.MockTransport(handler)
    first = get_provider_models("openai", "sk-shared", user_id="u1", team_id="t1", transport=transport)
    second = get_provider_models("openai", "sk-shared", user_id="u1", team_id="t1", transport=transport)
    assert first.cached is False
    assert second.cached is True
    assert first.models == second.models
    assert calls == 1

    # Different tenant MUST NOT read Tenant 1's cached authenticated response
    other_tenant = get_provider_models("openai", "sk-shared", user_id="u2", team_id="t2", transport=transport)
    assert other_tenant.cached is False
    assert calls == 2

    # Explicit refresh bypasses cache
    refreshed = get_provider_models(
        "openai", "sk-shared", user_id="u1", team_id="t1", force_refresh=True, transport=transport
    )
    assert refreshed.cached is False
    assert refreshed.models != first.models
    assert calls == 3


# ── 6. API Endpoint Persistence, Validation & Security Integration ───────────

def test_save_retrieve_validate_custom_and_backward_compat(db_session):
    user = _create_user(db_session, "byok@example.com")

    mock_catalog = {
        "data": [
            {"id": "llama-3.3-70b-versatile", "owned_by": "Meta", "active": True, "context_window": 131072},
            {"id": "llama-3.1-8b-instant", "owned_by": "Meta", "active": True, "context_window": 131072},
        ]
    }
    mock_transport = httpx.MockTransport(lambda req: httpx.Response(200, json=mock_catalog))

    with patch(
        "app.services.llm_catalog_service._create_http_client",
        side_effect=lambda transport=None, timeout=12.0: httpx.Client(timeout=timeout, transport=mock_transport),
    ):
        # Reject mismatched model ID for Groq when allow_custom_model=False
        with pytest.raises(HTTPException) as bad_model:
            update_llm_settings(
                UpdateLLMSettingsRequest(
                    llm_provider="groq",
                    llm_model="gpt-4o",
                    llm_api_key="gsk_valid_user_key_111",
                    allow_custom_model=False,
                ),
                current_user=user,
                db=db_session,
            )
        assert bad_model.value.status_code == 400
        assert "not found" in bad_model.value.detail.lower()

        # Save valid Groq model + API key
        saved = update_llm_settings(
            UpdateLLMSettingsRequest(
                llm_provider="groq",
                llm_model="llama-3.3-70b-versatile",
                llm_api_key="gsk_valid_user_key_111",
            ),
            current_user=user,
            db=db_session,
        )
        assert saved["status"] == "ok"
        assert saved["llm_provider"] == "groq"
        assert saved["llm_model"] == "llama-3.3-70b-versatile"
        assert saved["has_key"] is True

        # Ensure GET never returns raw/decrypted API key
        settings_resp = get_llm_settings(current_user=user)
        assert settings_resp == {
            "llm_provider": "groq",
            "llm_model": "llama-3.3-70b-versatile",
            "has_key": True,
        }
        assert "gsk_valid_user_key_111" not in json.dumps(settings_resp)
        assert decrypt_api_key(user.encrypted_llm_api_key) == "gsk_valid_user_key_111"

        # POST /me/llm-models works without sending key when user already has saved Groq key
        catalog_resp = fetch_llm_models_catalog(
            ListLLMModelsRequest(provider="groq"),
            current_user=user,
        )
        assert "llama-3.3-70b-versatile" in catalog_resp["models"]
        assert catalog_resp["cached"] is True

        # Legacy GET /me/llm-models backward compatibility
        legacy_resp = list_llm_models(provider="groq", current_user=user)
        assert legacy_resp["models"] == catalog_resp["models"]

        # Accept explicit custom model when allow_custom_model=True
        custom_saved = update_llm_settings(
            UpdateLLMSettingsRequest(
                llm_provider="groq",
                llm_model="my-org/custom-fine-tuned-model",
                allow_custom_model=True,
            ),
            current_user=user,
            db=db_session,
        )
        assert custom_saved["llm_model"] == "my-org/custom-fine-tuned-model"

        # Backward compatibility: re-saving same saved model without re-passing key succeeds
        resaved = update_llm_settings(
            UpdateLLMSettingsRequest(
                llm_provider="groq",
                llm_model="my-org/custom-fine-tuned-model",
                allow_custom_model=False,
            ),
            current_user=user,
            db=db_session,
        )
        assert resaved["status"] == "ok"


def test_pricing_provider_inference_supports_new_providers():
    assert infer_provider_from_base_url("https://api.anthropic.com/v1") == "anthropic"
    assert infer_provider_from_base_url("https://generativelanguage.googleapis.com/v1beta/openai/") == "google"
    assert infer_provider_from_base_url("https://openrouter.ai/api/v1") == "openrouter"
    assert infer_provider_from_base_url("https://api.groq.com/openai/v1") == "groq"


@pytest.mark.parametrize("provider", ["groq", "openai", "anthropic", "google", "ollama"])
def test_baseline_models_always_returned_without_api_key_or_auth(provider):
    # Even unauthenticated / keyless calls must return baseline models instead of failing with 401/400
    resp = fetch_llm_models_catalog(ListLLMModelsRequest(provider=provider), current_user=None)
    assert resp["provider"] == provider
    assert len(resp["models"]) > 0
    assert len(resp["catalog"]) == len(resp["models"])


@pytest.mark.parametrize("provider", ["openrouter", "groq", "openai", "anthropic", "google", "ollama"])
def test_http_endpoint_llm_models_never_returns_401_and_always_populates_models(provider, db_session):
    from app.api.auth import router as auth_router
    from app.api.rbac import get_optional_user

    # Verify both GET & POST /me/llm-models routes depend on get_optional_user (never mandatory 401)
    llm_model_routes = [
        r for r in auth_router.routes if getattr(r, "path", "") == "/me/llm-models"
    ]
    assert len(llm_model_routes) == 2
    for route in llm_model_routes:
        dep_calls = [d.call for d in route.dependant.dependencies]
        assert get_optional_user in dep_calls

    def handler(request: httpx.Request) -> httpx.Response:
        if "ollama" in str(request.url) or "11434" in str(request.url):
            return httpx.Response(200, json={"models": [{"name": "llama3.3:latest"}]})
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "openrouter/free",
                        "name": "Free Models Router",
                        "context_length": 200000,
                        "pricing": {"prompt": "0", "completion": "0"},
                    }
                ]
            },
        )

    mock_transport = httpx.MockTransport(handler)
    with patch(
        "app.services.llm_catalog_service._create_http_client",
        side_effect=lambda transport=None, timeout=12.0: httpx.Client(timeout=timeout, transport=mock_transport),
    ):
        post_body = fetch_llm_models_catalog(ListLLMModelsRequest(provider=provider), current_user=None)
        get_body = list_llm_models(provider=provider, current_user=None)
        assert post_body["provider"] == provider
        assert get_body["provider"] == provider
        assert len(post_body["models"]) > 0
        assert len(post_body["catalog"]) > 0
        assert get_body["models"] == post_body["models"]
