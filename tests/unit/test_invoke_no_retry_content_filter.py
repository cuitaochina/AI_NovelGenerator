"""Regression test: invoke_with_cleaning must not retry content-filter errors.

FIX-D: LLMContentFilterError is deterministic — the same prompt always
triggers the same rejection. invoke_with_cleaning previously caught it as a
generic Exception and retried 3 times, wasting API calls before re-raising.
Now it re-raises immediately so callers can react (trim context, skip, etc).
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from novel_generator.common import invoke_with_cleaning

pytestmark = pytest.mark.unit


def _make_filter_error():
    from llm_adapters import LLMContentFilterError
    return LLMContentFilterError("[TestAdapter] content filter triggered")


def _make_auth_error():
    from llm_adapters import LLMAuthError
    return LLMAuthError("[TestAdapter] auth failed")


def test_content_filter_error_not_retried():
    """ContentFilterError must propagate immediately, not after 3 retries."""
    adapter = MagicMock()
    adapter.invoke.side_effect = _make_filter_error()

    with pytest.raises(Exception):
        invoke_with_cleaning(adapter, "test prompt", max_retries=3)

    # Must have been called exactly ONCE (no retries)
    assert adapter.invoke.call_count == 1, (
        f"expected 1 call, got {adapter.invoke.call_count} (content filter should not be retried)"
    )


def test_auth_error_not_retried():
    """AuthError must propagate immediately (same reasoning)."""
    adapter = MagicMock()
    adapter.invoke.side_effect = _make_auth_error()

    with pytest.raises(Exception):
        invoke_with_cleaning(adapter, "test prompt", max_retries=3)

    assert adapter.invoke.call_count == 1


def test_transient_error_still_retried():
    """Non-deterministic errors (e.g. RuntimeError) must still retry."""
    adapter = MagicMock()
    adapter.invoke.side_effect = RuntimeError("transient network blip")

    with pytest.raises(RuntimeError):
        invoke_with_cleaning(adapter, "test prompt", max_retries=3)

    # Should retry up to max_retries times
    assert adapter.invoke.call_count == 3


def test_empty_response_still_retried():
    """Empty responses (not exceptions) must still retry."""
    adapter = MagicMock()
    adapter.invoke.return_value = ""

    invoke_with_cleaning(adapter, "test prompt", max_retries=2)

    assert adapter.invoke.call_count == 2
