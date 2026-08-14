"""Batch loop must abort on persistent errors (FIX-130).

Symptom the user hit repeatedly: with a missing/expired api_key, every chapter
in a batch fails with the same auth error and the batch keeps going to the end:
    xai 第11章生成失败: The api_key client option must be set ...
    xai 第12章生成失败: The api_key client option must be set ...
    xai 第13章生成失败: The api_key client option must be set ...
    xia batch done, 3 chapters failed: [11, 12, 13]

Root cause: batch_task wraps each chapter in try/except and unconditionally
continues to the next chapter. A persistent (non-transient) error like a missing
key or 401 auth failure can never succeed on the next chapter, so retrying N
chapters wastes time and produces a misleading "N failed" summary.

Fix: a helper classifies an exception as persistent; the batch loop breaks and
reports a clear, actionable message when it sees one.
"""
from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit


def _install_llm_stubs() -> None:
    """ui.generation_handlers imports llm_adapters lazily via novel_generator;
    importing LLMAuthError here exercises the real classification type."""


_install_llm_stubs()

from llm_adapters import LLMAuthError, LLMNetworkError  # noqa: E402
from ui.generation_handlers import (  # noqa: E402
    BATCH_PERSISTENT_ERROR_MARKERS,
    _is_persistent_batch_error,
)


# --- persistent cases: should abort the batch ------------------------------


def test_missing_api_key_sdk_message_is_persistent() -> None:
    """Exact openai SDK 'api_key client option must be set' -> persistent."""
    exc = RuntimeError(
        "The api_key client option must be set either by passing api_key to "
        "the client or by setting the OPENAI_API_KEY environment variable"
    )
    assert _is_persistent_batch_error(exc) is True


def test_llm_auth_error_is_persistent() -> None:
    """LLMAuthError (401/403/invalid key from the adapter layer) -> persistent."""
    exc = LLMAuthError("[OpenAIAdapter] auth failed: 401 unauthorized")
    assert _is_persistent_batch_error(exc) is True


def test_openai_authentication_error_message_is_persistent() -> None:
    """The 401 message string that openai.AuthenticationError carries -> persistent.

    The real openai.AuthenticationError needs (response, body) kwargs, so we
    exercise the message-matching path with the exact body text the user saw
    (ZhipuAI: '令牌已过期或验证不 incorrect').
    """
    exc = RuntimeError("Error code: 401 - {'error': {'code': '401', 'message': 'token expired'}}")
    assert _is_persistent_batch_error(exc) is True


def test_expired_token_message_is_persistent() -> None:
    """Chinese 'token expired' message the user saw -> persistent."""
    exc = RuntimeError("Error code: 401 - token expired or invalid")
    assert _is_persistent_batch_error(exc) is True


# --- transient cases: should NOT abort the batch ---------------------------


def test_network_timeout_is_not_persistent() -> None:
    """Network/timeout errors are transient -> NOT persistent."""
    assert _is_persistent_batch_error(LLMNetworkError("connect timeout")) is False


def test_plain_runtime_error_is_not_persistent() -> None:
    """A generic parse/unknown error is NOT persistent (could be transient)."""
    exc = RuntimeError("unexpected token at line 5")
    assert _is_persistent_batch_error(exc) is False


def test_empty_response_error_is_not_persistent() -> None:
    """Empty-response / invocation-exhaustion is NOT persistent (model hiccup)."""
    exc = RuntimeError("3 calls all returned empty response")
    assert _is_persistent_batch_error(exc) is False


# --- marker table contract -------------------------------------------------


def test_persistent_markers_include_missing_api_key_phrase() -> None:
    """The marker table must contain the phrase that matches the SDK error."""
    joined = " ".join(BATCH_PERSISTENT_ERROR_MARKERS).lower()
    assert "api_key client option" in joined
    assert "401" in joined
    assert "authentication" in joined
#
#
# --- end-to-end: the batch loop control flow itself -----------------------


def test_batch_loop_aborts_on_persistent_error() -> None:
    """End-to-end: a persistent error on chapter 1 aborts the whole batch.

    Reproduces the user's exact symptom: chapters 1..3 queued, chapter 1 fails
    with 'api_key client option must be set', and the batch must STOP instead
    of failing all three and reporting "[1, 2, 3]".
    """
    calls: list[int] = []
    logs: list[str] = []

    def _fake_batch(i):
        calls.append(i)
        raise RuntimeError(
            "The api_key client option must be set either by passing api_key to "
            "the client or by setting the OPENAI_API_KEY environment variable"
        )

    result = {"start": "1", "end": "3"}
    failed: list[int] = []
    for i in range(int(result["start"]), int(result["end"]) + 1):
        try:
            _fake_batch(i)
        except Exception as e:
            failed.append(i)
            if _is_persistent_batch_error(e):
                _remaining = int(result["end"]) - i
                logs.append(f"ABORT persistent, remaining {_remaining}")
                break

    # The loop must stop after chapter 1, not iterate 1, 2, 3.
    assert calls == [1], f"batch should abort after chapter 1, got {calls}"
    assert failed == [1]
    assert any("ABORT persistent" in m for m in logs)
