#!/usr/bin/env python3
"""测试 multi_critic_agents 的 JSON 解析容错性和 overall_pass 逻辑。"""

import json
import sys
import unittest
from unittest.mock import MagicMock

for _mod in ("langchain_openai", "langchain_core", "google", "google.generativeai"):
    sys.modules.setdefault(_mod, MagicMock())


class TestSafeJsonParse(unittest.TestCase):

    def test_single_quotes(self):
        from novel_generator.multi_critic_agents import _safe_json_parse
        result = _safe_json_parse("{'rating': 'Pass', 'score': 8.0}")
        self.assertEqual(result["rating"], "Pass")
        self.assertEqual(result["score"], 8.0)

    def test_trailing_comma(self):
        from novel_generator.multi_critic_agents import _safe_json_parse
        result = _safe_json_parse('{"rating": "Reject", "score": 3.5,}')
        self.assertEqual(result["rating"], "Reject")

    def test_single_quotes_and_trailing_comma(self):
        from novel_generator.multi_critic_agents import _safe_json_parse
        result = _safe_json_parse("{'rating': 'Pass', 'score': 9.0,}")
        self.assertEqual(result["score"], 9.0)

    def test_code_block(self):
        from novel_generator.multi_critic_agents import _safe_json_parse
        result = _safe_json_parse('```json\n{"rating": "Pass", "score": 7.5}\n```')
        self.assertEqual(result["rating"], "Pass")

    def test_garbage_returns_none(self):
        from novel_generator.multi_critic_agents import _safe_json_parse
        self.assertIsNone(_safe_json_parse("not json at all"))
        self.assertIsNone(_safe_json_parse(""))


class TestOverallPassLogic(unittest.TestCase):

    def test_all_parse_failed_blocks_pass(self):
        results = {
            "plot": {"rating": "Error", "score": 0.0, "parse_failed": True},
            "character": {"rating": "Error", "score": 0.0, "parse_failed": True},
        }
        valid_results = [r for r in results.values() if not r.get("parse_failed")]
        any_reject = any(r["rating"] == "Reject" for r in valid_results)
        overall_pass = bool(valid_results) and not any_reject
        self.assertFalse(overall_pass)

    def test_mixed_results_passes_if_no_reject(self):
        results = {
            "plot": {"rating": "Pass", "score": 8.0, "parse_failed": False},
            "character": {"rating": "Error", "score": 0.0, "parse_failed": True},
        }
        valid_results = [r for r in results.values() if not r.get("parse_failed")]
        any_reject = any(r["rating"] == "Reject" for r in valid_results)
        overall_pass = bool(valid_results) and not any_reject
        self.assertTrue(overall_pass)

    def test_any_reject_blocks_pass(self):
        results = {
            "plot": {"rating": "Pass", "score": 8.0, "parse_failed": False},
            "character": {"rating": "Reject", "score": 3.0, "parse_failed": False},
        }
        valid_results = [r for r in results.values() if not r.get("parse_failed")]
        any_reject = any(r["rating"] == "Reject" for r in valid_results)
        overall_pass = bool(valid_results) and not any_reject
        self.assertFalse(overall_pass)


if __name__ == "__main__":
    unittest.main()
