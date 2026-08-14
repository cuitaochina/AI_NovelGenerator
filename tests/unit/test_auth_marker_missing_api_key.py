"""Regression: missing api_key must classify as LLMAuthError (FIX-129).

The user hit this repeatedly during batch generation:
    "The api_key client option must be set either by passing api_key to the
     client or by setting the OPENAI_API_KEY environment variable"

Before the fix, this message matched none of _AUTH_MARKERS, so it fell through
to LLMParseError (retryable). That made the retry layer burn 3 retries per
chapter and the batch loop burn N chapters on a config error that can never
succeed on retry.
"""
from __future__ import annotations

import sys
import types

import pytest

pytestmark = pytest.mark.unit


# conftest stubs openai/langchain_openai but not google.generativeai.
def _install_google_stubs() -> None:
    try:
        import google.generativeai  # type: ignore[import-not-found]
        return
    except ModuleNotFoundError:
        pass
    google = sys.modules.setdefault("google", types.ModuleType("google"))
    genai = types.ModuleType("google.generativeai")
    genai.configure = lambda **_: None  # type: ignore[attr-defined]
    genai.GenerativeModel = lambda **_: None  # type: ignore[attr-defined]
    types_mod = types.ModuleType("google.generativeai.types")
    types_mod.GenerationConfig = lambda **_: None  # type: ignore[attr-defined]
    genai.types = types_mod  # type: ignore[attr-defined]
    sys.modules["google.generativeai"] = genai
    sys.modules["google.generativeai.types"] = types_mod
    google.generativeai = genai  # type: ignore[attr-defined]


_install_google_stubs()

from llm_adapters import (  # noqa: E402
    LLMAuthError,
    LLMParseError,
    _classify_exception,
)


def test_missing_api_key_full_sdk_message_is_auth() -> None:
    """Exact openai SDK message the user saw -> LLMAuthError, not LLMParseError."""
    exc = RuntimeError(
        "The api_key client option must be set either by passing api_key to "
        "the client or by setting the OPENAI_API_KEY environment variable"
    )
    result = _classify_exception("OpenAIAdapter", exc)
    assert isinstance(result, LLMAuthError), (
        f"expected LLMAuthError, got {type(result).__name__}: {result}"
    )
    assert not isinstance(result, LLMParseError)


def test_missing_api_key_lowercase_message_is_auth() -> None:
    """Lowercase variant of the same SDK message -> LLMAuthError."""
    exc = RuntimeError("the api_key client option must be set")
    assert isinstance(_classify_exception("X", exc), LLMAuthError)


def test_no_api_key_provided_short_is_auth() -> None:
    """Short 'No api_key provided.' message -> LLMAuthError."""
    exc = ValueError("No api_key provided.")
    assert isinstance(_classify_exception("X", exc), LLMAuthError)


def test_unknown_error_still_parse() -> None:
    """Sanity: an unrelated error is NOT misclassified as auth."""
    exc = RuntimeError("unexpected token at line 5")
    assert isinstance(_classify_exception("X", exc), LLMParseError)
    assert not isinstance(_classify_exception("X", exc), LLMAuthError)
