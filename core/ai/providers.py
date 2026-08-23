"""Provider registry, client cache, quota tracking, and model discovery."""
from datetime import UTC, datetime, timedelta

import httpx
from openai import AsyncOpenAI, AuthenticationError, PermissionDeniedError, RateLimitError

from core.config import (
    GEMINI_API_KEY,
    GROQ_API_KEY,
    OPENROUTER_API_KEY,
    OPENROUTER_APP_NAME,
    OPENROUTER_MODEL,
    OPENROUTER_SITE_URL,
    # SAMBANOVA_API_KEY,
)

MODELS_URL = "https://openrouter.ai/api/v1/models"

EXHAUSTIVE_ERRORS = (RateLimitError, AuthenticationError, PermissionDeniedError)

_client_cache: dict[str, AsyncOpenAI] = {}
_exhausted_until: dict[str, datetime] = {}


def providers() -> list[dict]:
    result = []
    if OPENROUTER_API_KEY:
        result.append({
            "name": "openrouter",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key": OPENROUTER_API_KEY,
            "models": "auto",
        })
    if GROQ_API_KEY:
        result.append({
            "name": "groq",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key": GROQ_API_KEY,
            "models": [
                "llama-3.3-70b-versatile",
                "openai/gpt-oss-120b",
                "qwen/qwen3.6-27b",
                "llama-3.1-8b-instant",
            ],
        })
    if GEMINI_API_KEY:
        result.append({
            "name": "gemini",
            "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
            "api_key": GEMINI_API_KEY,
            "models": ["gemini-2.5-flash"],
        })
    # if SAMBANOVA_API_KEY:
    #     result.append({
    #         "name": "sambanova",
    #         "base_url": "https://api.sambanova.ai/v1",
    #         "api_key": SAMBANOVA_API_KEY,
    #         "models": [
    #             "Meta-Llama-3.3-70B-Instruct",
    #             "DeepSeek-V3.1",
    #             "gpt-oss-120b",
    #         ],
    #     })
    return result


def get_client(provider: dict) -> AsyncOpenAI:
    cached = _client_cache.get(provider["name"])
    if cached is not None:
        return cached
    headers = {}
    if provider["name"] == "openrouter":
        if OPENROUTER_APP_NAME:
            headers["X-Title"] = OPENROUTER_APP_NAME
        if OPENROUTER_SITE_URL:
            headers["HTTP-Referer"] = OPENROUTER_SITE_URL
    client = AsyncOpenAI(
        base_url=provider["base_url"],
        api_key=provider["api_key"],
        default_headers=headers or None,
    )
    _client_cache[provider["name"]] = client
    return client


# ---------- daily quota exhaustion ----------

def _next_midnight_utc() -> datetime:
    return (datetime.now(UTC) + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )


def is_exhausted(key: str) -> bool:
    until = _exhausted_until.get(key)
    return until is not None and datetime.now(UTC) < until


def mark_exhausted(key: str) -> None:
    _exhausted_until[key] = _next_midnight_utc()


# ---------- model discovery ----------

_FREE_PRIORITY = [
    "gemma", "gpt-oss", "nemotron", "qwen", "glm", "laguna", "kimi", "owl", "trinity", "minimax",
]
_DISCOVERY_CACHE_TTL = 6 * 3600
_discovery_cache: dict = {"models": [], "fetched": None}


async def discover_free_models(limit: int = 6) -> list[str]:
    now = datetime.now()
    fetched = _discovery_cache["fetched"]
    if fetched and (now - fetched).total_seconds() < _DISCOVERY_CACHE_TTL:
        return _discovery_cache["models"]
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            res = await client.get(MODELS_URL)
            res.raise_for_status()
            data = res.json().get("data", [])
    except Exception:
        _discovery_cache["models"] = []
        _discovery_cache["fetched"] = now
        return []

    free = []
    for m in data:
        pricing = m.get("pricing") or {}
        prompt, completion = pricing.get("prompt"), pricing.get("completion")
        if prompt not in (0, "0") or completion not in (0, "0"):
            continue
        params = m.get("supported_parameters") or []
        if "tools" not in params and "tool_choice" not in params:
            continue
        free.append(m)

    def rank(m: dict) -> tuple:
        mid = (m.get("id") or "").lower()
        for i, key in enumerate(_FREE_PRIORITY):
            if key in mid:
                return (i, -int(m.get("context_length") or 0))
        return (len(_FREE_PRIORITY), -int(m.get("context_length") or 0))

    free.sort(key=rank)
    models = [m["id"] for m in free[:limit]]
    _discovery_cache["models"] = models
    _discovery_cache["fetched"] = now
    return models


async def model_chain() -> list[str]:
    chain = [OPENROUTER_MODEL] + await discover_free_models() + ["openrouter/free"]
    seen, out = set(), []
    for m in chain:
        m = (m or "").strip()
        if m and m not in seen:
            seen.add(m)
            out.append(m)
    return out


async def provider_model_chain() -> list[tuple[dict, str]]:
    chain = []
    auto_chain = None
    for provider in providers():
        if provider["models"] == "auto":
            if auto_chain is None:
                auto_chain = await model_chain()
            models = auto_chain
        else:
            models = provider["models"]
        for model in models:
            chain.append((provider, model))
    return chain
