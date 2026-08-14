# -*- coding: utf-8 -*-
"""FIX-74b: multi_critic_agents rating normalization must be fail-closed."""
import unittest
from unittest.mock import MagicMock
from novel_generator.multi_critic_agents import _normalize_rating, _run_single_agent


class TestMultiCriticRating(unittest.TestCase):
    def test_chinese_pass_terms(self):
        for term in ("收货", "通过", "接受", "合格", "追更", "Pass", "pass"):
            self.assertEqual(_normalize_rating(term), "Pass", msg=f"term={term}")

    def test_chinese_reject_terms(self):
        for term in ("拒收", "拒绝", "不合格", "垃圾", "退钱", "退稿", "弃书", "不通过", "Reject", "reject"):
            self.assertEqual(_normalize_rating(term), "Reject", msg=f"term={term}")

    def test_empty_is_reject(self):
        self.assertEqual(_normalize_rating(""), "Reject")
        self.assertEqual(_normalize_rating(None), "Reject")

    def test_unrecognized_is_reject(self):
        self.assertEqual(_normalize_rating("maybe"), "Reject")
        self.assertEqual(_normalize_rating("42"), "Reject")

    def test_run_single_agent_normalizes_lowercase_reject(self):
        adapter = MagicMock()
        adapter.invoke.return_value = '{"rating": "reject", "score": 3.0, "issues": [], "suggestion": ""}'
        role, result = _run_single_agent("plot", "{content}", "test chapter", adapter)
        self.assertEqual(result["rating"], "Reject")

    def test_run_single_agent_normalizes_chinese_reject(self):
        adapter = MagicMock()
        adapter.invoke.return_value = '{"rating": "拒收", "score": 2.0, "issues": ["bad"], "suggestion": ""}'
        role, result = _run_single_agent("plot", "{content}", "test chapter", adapter)
        self.assertEqual(result["rating"], "Reject")


if __name__ == "__main__":
    unittest.main()
