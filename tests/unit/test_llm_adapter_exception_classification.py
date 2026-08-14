"""测试 LLM adapter 异常分类系统（P0-F 修复）。

回归测试，验证：
1. `_classify_exception` 正确把任意异常归类为类型化 LLM 异常
2. `_classify_http_status` 正确按 HTTP 状态码分类
3. `_wrap_invoke_with_retry` 不重试鉴权错误（立即传播）
4. `_wrap_invoke_with_retry` 重试网络错误 `max_retries` 次后抛 `LLMInvocationError`
5. 13 个 adapter 的 except 块不再 `return ""`（改为 `raise _classify_exception(...)`)
6. 异常层级向后兼容（所有 LLM 异常仍是 `RuntimeError` 子类）
"""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


# conftest.py 已注入 openai/langchain_openai/azure/tkinter stubs，但缺 google.generativeai。
# 在 import llm_adapters 前注入，避免 ModuleNotFoundError。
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
    BaseLLMAdapter,
    LLMAuthError,
    LLMError,
    LLMInvocationError,
    LLMNetworkError,
    LLMParseError,
    _classify_exception,
    _classify_http_status,
    _wrap_invoke_with_retry,
)


# ---------- _classify_exception 单元测试 ----------


def test_classify_exception_timeout_to_network() -> None:
    """TimeoutError 应分类为 LLMNetworkError（可重试）。"""
    result = _classify_exception("TestAdapter", TimeoutError("connect timeout"))
    assert isinstance(result, LLMNetworkError)
    assert "TestAdapter" in str(result)


def test_classify_exception_unauthorized_to_auth() -> None:
    """带 'unauthorized' 关键词的异常应分类为 LLMAuthError（不可重试）。"""
    result = _classify_exception("TestAdapter", Exception("Unauthorized: invalid api key"))
    assert isinstance(result, LLMAuthError)


def test_classify_exception_403_marker_to_auth() -> None:
    """消息含 '403' 应判定为鉴权失败。"""
    result = _classify_exception("TestAdapter", Exception("HTTP 403 Forbidden"))
    assert isinstance(result, LLMAuthError)


def test_classify_exception_unknown_to_parse() -> None:
    """无关键词的通用异常应分类为 LLMParseError。"""
    result = _classify_exception("TestAdapter", RuntimeError("unexpected token at line 5"))
    assert isinstance(result, LLMParseError)


def test_classify_exception_passes_through_typed() -> None:
    """已是 LLMError 子类的异常直接透传，不重新包装。"""
    original = LLMNetworkError("[TestAdapter] already typed")
    result = _classify_exception("TestAdapter", original)
    assert result is original


def test_classify_exception_permission_error_to_auth() -> None:
    """Python PermissionError 应分类为鉴权失败。"""
    result = _classify_exception("TestAdapter", PermissionError("access denied"))
    assert isinstance(result, LLMAuthError)


def test_classify_exception_rate_limit_to_network() -> None:
    """消息含 'rate limit' 应判定为网络/限流错误（可重试）。"""
    result = _classify_exception("TestAdapter", Exception("rate limit exceeded"))
    assert isinstance(result, LLMNetworkError)


# ---------- _classify_http_status 单元测试 ----------


def test_classify_http_status_401_is_auth() -> None:
    assert isinstance(_classify_http_status("X", 401, "bad key"), LLMAuthError)


def test_classify_http_status_403_is_auth() -> None:
    assert isinstance(_classify_http_status("X", 403, "forbidden"), LLMAuthError)


def test_classify_http_status_429_is_network() -> None:
    assert isinstance(_classify_http_status("X", 429, "too many requests"), LLMNetworkError)


def test_classify_http_status_500_is_network() -> None:
    assert isinstance(_classify_http_status("X", 500, "internal error"), LLMNetworkError)


def test_classify_http_status_503_is_network() -> None:
    assert isinstance(_classify_http_status("X", 503, "unavailable"), LLMNetworkError)


def test_classify_http_status_400_is_parse() -> None:
    assert isinstance(_classify_http_status("X", 400, "bad request"), LLMParseError)


def test_classify_http_status_404_is_parse() -> None:
    assert isinstance(_classify_http_status("X", 404, "not found"), LLMParseError)


# ---------- _wrap_invoke_with_retry 行为测试 ----------


class _FailForeverAdapter(BaseLLMAdapter):
    """Test double — invoke 永远抛指定异常。"""

    def __init__(self, exc: Exception) -> None:
        self._exc = exc
        self.call_count = 0

    def invoke(self, prompt: str) -> str:  # type: ignore[override]
        self.call_count += 1
        raise self._exc


class _AlwaysEmptyAdapter(BaseLLMAdapter):
    """Test double — invoke 永远返回空字符串。"""

    def __init__(self) -> None:
        self.call_count = 0

    def invoke(self, prompt: str) -> str:  # type: ignore[override]
        self.call_count += 1
        return ""


def test_wrap_invoke_does_not_retry_auth_error(monkeypatch: pytest.MonkeyPatch) -> None:
    """鉴权错误应立即传播，不重试。"""
    monkeypatch.setattr(BaseLLMAdapter, "INVOKE_RETRY_BASE_DELAY", 0)
    adapter = _FailForeverAdapter(LLMAuthError("[TestAdapter] bad key"))
    wrapped = _wrap_invoke_with_retry(adapter)
    with pytest.raises(LLMAuthError):
        wrapped.invoke("test prompt")
    assert adapter.call_count == 1, "鉴权错误不应触发重试"


def test_wrap_invoke_retries_network_error_max_times(monkeypatch: pytest.MonkeyPatch) -> None:
    """网络错误应重试 max_retries 次后抛 LLMInvocationError。"""
    monkeypatch.setattr(BaseLLMAdapter, "INVOKE_RETRY_BASE_DELAY", 0)
    adapter = _FailForeverAdapter(LLMNetworkError("[TestAdapter] timeout"))
    wrapped = _wrap_invoke_with_retry(adapter)
    with pytest.raises(LLMInvocationError) as exc_info:
        wrapped.invoke("test prompt")
    assert "网络错误" in str(exc_info.value)
    assert adapter.call_count == BaseLLMAdapter.INVOKE_MAX_RETRIES


def test_wrap_invoke_retries_empty_response_max_times(monkeypatch: pytest.MonkeyPatch) -> None:
    """合法空响应也应重试 max_retries 次后抛 LLMInvocationError。"""
    monkeypatch.setattr(BaseLLMAdapter, "INVOKE_RETRY_BASE_DELAY", 0)
    adapter = _AlwaysEmptyAdapter()
    wrapped = _wrap_invoke_with_retry(adapter)
    with pytest.raises(LLMInvocationError) as exc_info:
        wrapped.invoke("test prompt")
    assert "空响应" in str(exc_info.value)
    assert adapter.call_count == BaseLLMAdapter.INVOKE_MAX_RETRIES


# ---------- 异常层级向后兼容性 ----------


def test_llm_errors_inherit_from_runtime_error() -> None:
    """所有 LLM 异常都必须是 RuntimeError 子类（向后兼容：现有 except RuntimeError 仍能捕获）。"""
    for exc_cls in (
        LLMError,
        LLMNetworkError,
        LLMAuthError,
        LLMParseError,
        LLMInvocationError,
    ):
        assert issubclass(exc_cls, RuntimeError), (
            f"{exc_cls.__name__} 必须继承 RuntimeError"
        )


def test_llm_invocation_error_is_llm_error() -> None:
    """LLMInvocationError 必须是 LLMError 子类（新代码可统一捕获 LLMError）。"""
    assert issubclass(LLMInvocationError, LLMError)


# ---------- 静态结构验证：13 个 adapter 不再 return "" 在 except 块 ----------


def test_13_adapter_except_blocks_raise_not_return_empty() -> None:
    """AST 扫描：所有 adapter 的 except 块应 raise，不再 return \"\"。

    这是 P0-F 修复的核心契约：异常被分类后向上传播，让 _wrap_invoke_with_retry 决策。
    """
    import ast

    llm_path = Path(__file__).parent.parent.parent / "llm_adapters.py"
    tree = ast.parse(llm_path.read_text(encoding="utf-8"))

    adapter_class_names = {
        "DeepSeekAdapter",
        "OpenAIAdapter",
        "GeminiAdapter",
        "AzureOpenAIAdapter",
        "OllamaAdapter",
        "MLStudioAdapter",
        "AzureAIAdapter",
        "VolcanoEngineAIAdapter",
        "SiliconFlowAdapter",
        "GrokAdapter",
        "ZhipuAIAdapter",
        "AnthropicAdapter",
    }

    violations = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name not in adapter_class_names:
            continue
        for item in node.body:
            if not isinstance(item, ast.FunctionDef) or item.name != "invoke":
                continue
            for sub in ast.walk(item):
                if not isinstance(sub, ast.ExceptHandler):
                    continue
                for child in ast.walk(sub):
                    if (
                        isinstance(child, ast.Return)
                        and isinstance(child.value, ast.Constant)
                        and child.value.value == ""
                    ):
                        violations.append(
                            f"{node.name}.invoke except 块 line {sub.lineno}: "
                            '仍 return ""，应改为 raise _classify_exception(...)'
                        )
    assert not violations, "13 adapter 应已改为 raise：\n" + "\n".join(violations)
