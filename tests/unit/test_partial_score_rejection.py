# -*- coding: utf-8 -*-
"""FIX-76: partial score parsing must not inflate average via 7.0 defaults."""
import unittest
from chapter_quality_analyzer import LLMSemanticScorer


class TestPartialScoreRejection(unittest.TestCase):
    def setUp(self):
        # Empty config => adapter stays None, but _validate_and_normalize_scores
        # is a pure function that does not need the adapter.
        self.scorer = LLMSemanticScorer(llm_config={})

    def test_all_dims_present_passes(self):
        scores = {
            "剧情连贯性": 8.0,
            "角色一致性": 7.5,
            "写作质量": 7.0,
            "架构遵循度": 8.0,
            "设定遵循度": 7.5,
            "字数达标率": 8.0,
            "情感张力": 7.5,
            "系统机制": 7.0,
        }
        result = self.scorer._validate_and_normalize_scores(scores)
        self.assertIsNotNone(result)

    def test_two_missing_dims_ok(self):
        scores = {
            "剧情连贯性": 8.0,
            "角色一致性": 7.5,
            "写作质量": 7.0,
            "架构遵循度": 8.0,
            "设定遵循度": 7.5,
            "字数达标率": 8.0,
        }
        result = self.scorer._validate_and_normalize_scores(scores)
        self.assertIsNotNone(result)
        self.assertEqual(result["情感张力"], 7.0)
        self.assertEqual(result["系统机制"], 7.0)

    def test_three_missing_dims_rejected(self):
        """FIX-76: 3+ missing dims must return None."""
        scores = {
            "剧情连贯性": 9.0,
            "角色一致性": 9.0,
            "写作质量": 9.0,
            "架构遵循度": 9.0,
            "设定遵循度": 9.0,
        }
        result = self.scorer._validate_and_normalize_scores(scores)
        self.assertIsNone(result)

    def test_all_missing_rejected(self):
        result = self.scorer._validate_and_normalize_scores({})
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
