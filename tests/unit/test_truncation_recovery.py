"""Regression tests for FIX-TRUNC: JSON-truncated response detection
and continuation recovery in the quality loop."""
import os
import sys
import types
import unittest

ROOT = r"D:\AI_NovelGenerator"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "novel_generator"))

for mod_name in [
    "chapter_quality_analyzer", "langchain_openai", "langchain_core",
    "langchain_core.documents", "langchain_core.embeddings",
    "langchain_core.language_models", "langchain_core.language_models.chat_models",
    "openai", "chromadb", "nltk", "pydantic",
    "google", "google.generativeai", "google.generativeai.types",
    "azure", "azure.ai", "azure.ai.inference", "azure.ai.inference.models",
    "azure.core", "azure.core.credentials",
]:
    if mod_name not in sys.modules:
        sys.modules[mod_name] = types.ModuleType(mod_name)

# Add necessary attributes to stubbed modules
_lco = sys.modules["langchain_openai"]
class _BaseLC:
    def __init__(self, *a, **k): pass
    def invoke(self, *a, **k): return type("R", (), {"content": ""})()
_lco.ChatOpenAI = _BaseLC
_lco.AzureChatOpenAI = _BaseLC
_lco.OpenAIEmbeddings = _BaseLC
_lco.AzureOpenAIEmbeddings = _BaseLC

_lcd = sys.modules["langchain_core.documents"]
from dataclasses import dataclass
@dataclass
class _Doc:
    page_content: str = ""
_lcd.Document = _Doc

_lce = sys.modules["langchain_core.embeddings"]
class _Emb:
    def embed_documents(self, t): return []
    def embed_query(self, t): return []
_lce.Embeddings = _Emb

# Stub llm_adapters
_la = types.ModuleType("llm_adapters")
class _BaseAdapter:
    pass
_la.BaseLLMAdapter = _BaseAdapter
_la.create_llm_adapter = lambda *a, **k: None
# Classification exceptions
for _exc_name in ["LLMError", "LLMAuthError", "LLMNetworkError", "LLMTimeoutError", "LLMParseError", "LLMContentFilterError", "LLMRateLimitError"]:
    setattr(_la, _exc_name, type(_exc_name, (Exception,), {}))
sys.modules["llm_adapters"] = _la

ca = sys.modules["chapter_quality_analyzer"]
ca.ChapterQualityAnalyzer = type("CQA", (), {"__init__": lambda self, *a, **k: None})

from novel_generator.quality_loop_controller import QualityLoopController


def _make_controller():
    ctrl = QualityLoopController.__new__(QualityLoopController)
    ctrl._current_chapter = 25
    ctrl._current_iteration = 1
    ctrl._retry_temperature_boost = 0.0
    return ctrl


class TestIsResponseTruncated(unittest.TestCase):
    def test_real_ch25_iter1_response_is_truncated(self):
        log_path = os.path.join(
            ROOT, "wxhyj", "llm_logs", "chapter_25",
            "iter1_rewrite_attempt_main_loop_191227.md"
        )
        if not os.path.exists(log_path):
            self.skipTest("ch25 iter1 log not found")
        text = open(log_path, encoding="utf-8").read()
        resp_idx = text.find("## Response")
        raw = text[resp_idx + len("## Response"):].strip()
        if raw.startswith("```"):
            raw = "\n".join(raw.split("\n")[1:])
        if raw.rstrip().endswith("```"):
            raw = raw.rstrip()[:-3]
        ctrl = _make_controller()
        self.assertTrue(ctrl._is_response_truncated(raw, 10000))

    def test_valid_json_not_truncated(self):
        ctrl = _make_controller()
        valid_json = '{"change_log": ["fix1"], "revised_text": "chapter content here that is long enough to pass the length check.............................."}'
        self.assertFalse(ctrl._is_response_truncated(valid_json, 10))

    def test_empty_response_not_truncated(self):
        ctrl = _make_controller()
        self.assertFalse(ctrl._is_response_truncated("", 1000))

    def test_non_json_response_not_truncated(self):
        ctrl = _make_controller()
        prose = "This is just a short prose response with no JSON."
        self.assertFalse(ctrl._is_response_truncated(prose, 10000))

    def test_truncated_json_with_revised_text_key_is_truncated(self):
        ctrl = _make_controller()
        truncated = '{"change_log": ["fix1"], "revised_text": "chapter text that goes on and on but never closes the quote because the model stopped...'
        self.assertTrue(ctrl._is_response_truncated(truncated, 10000))


class TestContinueTruncatedResponse(unittest.TestCase):
    def test_continuation_appended_to_truncated_content(self):
        ctrl = _make_controller()
        call_log = {"prompt": None}
        class _MockLLM:
            def invoke(self, prompt):
                call_log["prompt"] = prompt
                return (
                    "她将校勘锥搁回笔匣，烛火在锥尖留下一粒光点。\n"
                    "窗外的风停了，深库重归寂静。\n"
                    "顾砚秋合上岁寒卷，指尖的凉意尚未褪去。\n"
                    "案上的校勘笺被她折成三折，收入袖中。\n"
                    "她吹灭烛火，库阁陷入黑暗。\n"
                    "秦昭野的脚步声在走廊尽头渐渐远去，最终消失。\n"
                    "她独自站在黑暗中，听着自己的心跳。\n"
                    "承平七年冬十月庚申——这个日子像一根刺，扎在她心里。\n"
                    "她知道，从今夜起，她再也回不到从前那个只需校勘错字的编修了。\n"
                    "真相一旦被触碰，就再也无法假装看不见。\n"
                )
        ctrl.llm_adapter = _MockLLM()
        truncated = "content..." + "x" * 400
        original = "x" * 5000
        result = ctrl._continue_truncated_response(truncated, original)
        self.assertIsInstance(result, str)
        self.assertGreater(len(result), 50)
        self.assertIn("校勘锥", result)
        self.assertIsNotNone(call_log["prompt"])

    def test_empty_truncated_returns_empty(self):
        ctrl = _make_controller()
        ctrl.llm_adapter = type("M", (), {"invoke": lambda self, p: "anything"})()
        result = ctrl._continue_truncated_response("", "original")
        self.assertEqual(result, "")

    def test_short_continuation_rejected(self):
        ctrl = _make_controller()
        ctrl.llm_adapter = type("M", (), {"invoke": lambda self, p: "短"})()
        truncated = "x" * 400
        result = ctrl._continue_truncated_response(truncated, "x" * 5000)
        self.assertEqual(result, "")


if __name__ == "__main__":
    unittest.main(verbosity=2)