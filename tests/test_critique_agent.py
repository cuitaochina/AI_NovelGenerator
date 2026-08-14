# -*- coding: utf-8 -*-
import unittest

from novel_generator.critique_agent import PoisonousReaderAgent


class _MockAdapter:
    def __init__(self, response):
        self._response = response

    def invoke(self, _prompt):
        return self._response


class TestCritiqueAgent(unittest.TestCase):
    def test_parse_json_from_markdown_block(self):
        agent = PoisonousReaderAgent(llm_config={})
        text = """```json
{"rating":"Pass","score":8.2,"toxic_comment":"ok","improvement_demand":"none"}
```"""
        parsed = agent._parse_json(text)
        self.assertIsInstance(parsed, dict)
        self.assertEqual(parsed.get("rating"), "Pass")

    def test_parse_failure_is_blocking(self):
        """FIX-74: parse failure must be fail-closed (Error / score 0)."""
        agent = PoisonousReaderAgent(llm_config={})
        agent.llm_adapter = _MockAdapter("这不是json")
        result = agent.critique_chapter("test content")
        self.assertTrue(result.get("parse_failed"))
        self.assertNotEqual(result.get("rating"), "Pass")

    def test_normalize_unrecognized_rating_is_reject(self):
        """FIX-74: unrecognized rating must default to Reject (fail-closed)."""
        agent = PoisonousReaderAgent(llm_config={})
        normalized = agent._normalize_result({"rating": "maybe", "score": 999})
        self.assertEqual(normalized["rating"], "Reject")
        self.assertEqual(normalized["score"], 10.0)

    def test_chinese_pass_terms(self):
        agent = PoisonousReaderAgent(llm_config={})
        for term in ("收货", "通过", "接受", "合格", "追更", "Pass", "pass"):
            self.assertEqual(agent._normalize_rating(term), "Pass", msg=f"term={term}")

    def test_chinese_reject_terms(self):
        agent = PoisonousReaderAgent(llm_config={})
        for term in ("拒收", "拒绝", "不合格", "垃圾", "退钱", "退稿", "弃书", "不通过", "Reject", "reject"):
            self.assertEqual(agent._normalize_rating(term), "Reject", msg=f"term={term}")

    def test_empty_rating_is_reject(self):
        agent = PoisonousReaderAgent(llm_config={})
        self.assertEqual(agent._normalize_rating(""), "Reject")
        self.assertEqual(agent._normalize_rating(None), "Reject")


if __name__ == "__main__":
    unittest.main()
