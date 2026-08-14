# FIX-67: Content filter (Error 1301 from GLM/Zhipu/Baidu etc.) must be classified
# as LLMContentFilterError and fast-fail WITHOUT retry. Previously it was classified
# as LLMParseError, wasting 3 deterministic retries on identical blocked content.
import pytest

from llm_adapters import (
    LLMContentFilterError,
    LLMAuthError,
    LLMNetworkError,
    LLMParseError,
    LLMError,
    _classify_exception,
    _classify_http_status,
    _wrap_invoke_with_retry,
    BaseLLMAdapter,
)


# --- _classify_exception: content filter detection -------------------------

def test_classify_content_filter_1301():
    err = _classify_exception("OpenAIAdapter", Exception("Error code: 1301 - content filtered"))
    assert isinstance(err, LLMContentFilterError), "1301 must map to LLMContentFilterError"


def test_classify_content_filter_chinese_markers():
    err = _classify_exception("ZhipuAdapter", Exception("ContentFilter: sensitive content blocked"))
    assert isinstance(err, LLMContentFilterError)


def test_classify_content_filter_is_llm_error():
    err = _classify_exception("X", Exception("content_policy violation 1301"))
    assert isinstance(err, LLMError)
    assert isinstance(err, LLMContentFilterError)


def test_classify_auth_still_auth():
    err = _classify_exception("OpenAIAdapter", Exception("invalid_api_key provided"))
    assert isinstance(err, LLMAuthError)
    assert not isinstance(err, LLMContentFilterError)


def test_classify_network_still_network():
    err = _classify_exception("OpenAIAdapter", Exception("connection reset by peer"))
    assert isinstance(err, LLMNetworkError)
    assert not isinstance(err, LLMContentFilterError)


def test_classify_other_still_parse():
    err = _classify_exception("OpenAIAdapter", Exception("unexpected JSON shape"))
    assert isinstance(err, LLMParseError)
    assert not isinstance(err, LLMContentFilterError)


def test_classify_llm_error_pass_through():
    src = LLMContentFilterError("already classified")
    out = _classify_exception("X", src)
    assert out is src


# --- _classify_http_status: body inspection --------------------------------

def test_http_status_content_filter_from_body():
    err = _classify_http_status("ZhipuAdapter", 400, '{"error":{"code":"1301","msg":"sensitive content"}}')
    assert isinstance(err, LLMContentFilterError)


def test_http_status_auth_401():
    err = _classify_http_status("OpenAIAdapter", 401, '{"error":{"message":"invalid key"}}')
    assert isinstance(err, LLMAuthError)


def test_http_status_rate_limit_429():
    err = _classify_http_status("OpenAIAdapter", 429, '{"error":{"message":"too many requests"}}')
    assert isinstance(err, LLMNetworkError)


def test_http_status_server_error_500():
    err = _classify_http_status("OpenAIAdapter", 500, "internal server error")
    assert isinstance(err, LLMNetworkError)


def test_http_status_plain_400_parse():
    err = _classify_http_status("OpenAIAdapter", 400, "malformed request body")
    assert isinstance(err, LLMParseError)


# --- retry fast-fail: content filter must NOT retry ------------------------

@pytest.fixture
def _no_delay(monkeypatch):
    # Avoid real 2s+4s sleeps during network-retry assertions.
    monkeypatch.setattr(BaseLLMAdapter, "INVOKE_RETRY_BASE_DELAY", 0, raising=False)


def test_content_filter_raises_immediately(_no_delay):
    # _wrap_invoke_with_retry should propagate LLMContentFilterError on attempt 1
    # without retrying. We simulate an adapter that raises on every call and
    # count invocations to prove it was called exactly once.
    class _BoomAdapter:
        def __init__(self):
            self.calls = 0
        def invoke(self, prompt):
            self.calls += 1
            raise LLMContentFilterError("[FakeAdapter] content filter blocked")

    boom = _BoomAdapter()
    wrapped = _wrap_invoke_with_retry(boom)
    with pytest.raises(LLMContentFilterError):
        wrapped.invoke("hi")
    assert boom.calls == 1, f"Expected exactly 1 call (no retry), got {boom.calls}"


def test_network_error_does_retry(_no_delay):
    # Sanity check: network errors still retry, proving we did not accidentally
    # short-circuit the whole retry path. 3 retries -> LLMInvocationError.
    from llm_adapters import LLMInvocationError

    class _NetAdapter:
        def __init__(self):
            self.calls = 0
        def invoke(self, prompt):
            self.calls += 1
            raise LLMNetworkError("[FakeAdapter] timeout")

    net = _NetAdapter()
    wrapped = _wrap_invoke_with_retry(net)
    with pytest.raises(LLMInvocationError):
        wrapped.invoke("hi")
    assert net.calls == 3, f"Expected 3 retries for network error, got {net.calls}"
