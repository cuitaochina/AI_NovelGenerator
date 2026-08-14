"""Tests for content-filter trigger-term sanitization stage.

The sanitize_terms stage is the first recovery stage: it replaces
politically-loaded vocabulary (史官 -> 记事官, etc.) that trips provider
safety filters on term *density*. When the prompt contains trigger terms,
this stage runs before endpoint_swap / trim stages.
"""
from unittest.mock import MagicMock

from llm_adapters import LLMContentFilterError
from novel_generator.chapter import _recover_from_content_filter, _sanitize_trigger_terms


class _StubAdapter:
    def __init__(self, invoke_result=None, invoke_exc=None):
        self._invoke_result = invoke_result
        self._invoke_exc = invoke_exc
        self.invoke_calls = []

    def invoke(self, prompt):
        self.invoke_calls.append(prompt)
        if self._invoke_exc is not None:
            raise self._invoke_exc
        return self._invoke_result or "ok"


def _invoke_fn(adapter, prompt):
    return adapter.invoke(prompt)


class TestSanitizeTriggerTerms:
    def test_sanitizes_when_trigger_terms_present(self):
        original = _StubAdapter(invoke_result="chapter content")
        prompt = "史官说正朔是独裁者" + "X" * 200
        prompt_out, content = _recover_from_content_filter(
            prompt_text=prompt,
            invoke_fn=_invoke_fn,
            llm_adapter=original,
            chapter_num=27,
            emit=None,
        )
        assert content == "chapter content"
        assert len(original.invoke_calls) == 1
        sent = original.invoke_calls[0]
        assert "史官" not in sent
        assert "正朔" not in sent
        assert "独裁者" not in sent
        assert "记事官" in sent
        assert prompt_out != prompt

    def test_sanitize_stage_not_activated_when_no_trigger_terms(self):
        """When the prompt has no trigger terms, _sanitize_trigger_terms
        returns the original unchanged, so the stage is skipped (the
        `stage_prompt == prompt_text` guard continues to the next stage)."""
        original = _StubAdapter(invoke_result="chapter content")
        prompt = "普通文本没有触发词" + "Y" * 200
        # Verify the sanitize function itself is a no-op on clean text
        sanitized = _sanitize_trigger_terms(prompt)
        assert sanitized is prompt  # identity check: unchanged

    def test_sanitize_preserves_non_trigger_text(self):
        text = "秦昭野穿过走廊，史官递上竹简，正朔之年"
        result = _sanitize_trigger_terms(text)
        assert "秦昭野穿过走廊" in result
        assert "史官" not in result
        assert "正朔" not in result
        assert len(result) >= len(text)

    def test_sanitize_returns_original_when_unchanged(self):
        text = "没有任何触发词的普通文本"
        result = _sanitize_trigger_terms(text)
        assert result is text
