#!/usr/bin/env python3
"""测试 LLM adapter 的空响应重试机制 (_wrap_invoke_with_retry)。"""

import logging
import sys
import unittest
from unittest.mock import MagicMock, patch


for _mod in (
    "google",
    "google.generativeai",
    "google.generativeai.types",
    "langchain_openai",
    "langchain_core",
    "azure",
    "azure.ai",
    "azure.ai.inference",
    "azure.ai.inference.models",
    "azure.core",
    "azure.core.credentials",
    "openai",
):
    sys.modules.setdefault(_mod, MagicMock())

logging.disable(logging.CRITICAL)


class TestRetryWrapper(unittest.TestCase):

    def _make_adapter(self, return_values):
        adapter = MagicMock()
        adapter.__class__.__name__ = "MockAdapter"
        adapter.invoke = MagicMock(side_effect=return_values)
        return adapter

    def _wrap(self, adapter):
        from llm_adapters import BaseLLMAdapter, _wrap_invoke_with_retry
        BaseLLMAdapter.INVOKE_MAX_RETRIES = 3
        BaseLLMAdapter.INVOKE_RETRY_BASE_DELAY = 0
        return _wrap_invoke_with_retry(adapter)

    @patch("llm_adapters.time.sleep")
    def test_normal_response_no_retry(self, mock_sleep):
        adapter = self._make_adapter(["valid response"])
        original_mock = adapter.invoke
        wrapped = self._wrap(adapter)
        result = wrapped.invoke("test prompt")
        self.assertEqual(result, "valid response")
        self.assertEqual(original_mock.call_count, 1)
        mock_sleep.assert_not_called()

    @patch("llm_adapters.time.sleep")
    def test_empty_response_triggers_retry(self, mock_sleep):
        from llm_adapters import LLMInvocationError
        adapter = self._make_adapter(["", "", ""])
        original_mock = adapter.invoke
        wrapped = self._wrap(adapter)
        with self.assertRaises(LLMInvocationError):
            wrapped.invoke("test prompt")
        self.assertEqual(original_mock.call_count, 3)
        self.assertEqual(mock_sleep.call_count, 2)

    @patch("llm_adapters.time.sleep")
    def test_retry_succeeds_on_second_attempt(self, mock_sleep):
        adapter = self._make_adapter(["", "valid on retry"])
        original_mock = adapter.invoke
        wrapped = self._wrap(adapter)
        result = wrapped.invoke("test prompt")
        self.assertEqual(result, "valid on retry")
        self.assertEqual(original_mock.call_count, 2)
        mock_sleep.assert_called_once()

    @patch("llm_adapters.time.sleep")
    def test_whitespace_only_treated_as_empty(self, mock_sleep):
        adapter = self._make_adapter(["   \n  ", "", "real content"])
        original_mock = adapter.invoke
        wrapped = self._wrap(adapter)
        result = wrapped.invoke("test prompt")
        self.assertEqual(result, "real content")
        self.assertEqual(original_mock.call_count, 3)

    @patch("llm_adapters.time.sleep")
    def test_none_response_treated_as_empty(self, mock_sleep):
        adapter = self._make_adapter([None, "valid"])
        original_mock = adapter.invoke
        wrapped = self._wrap(adapter)
        result = wrapped.invoke("test prompt")
        self.assertEqual(result, "valid")
        self.assertEqual(original_mock.call_count, 2)


if __name__ == "__main__":
    unittest.main()
