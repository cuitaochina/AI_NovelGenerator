# -*- coding: utf-8 -*-
"""Regression: _resolve_overall_score preferred the LLM's holistic 综合评分
(internally inconsistent: dims 8+ but holistic 6.0 on the same call), which
made the quality loop mislabel ceiling-level drafts as 6.0, trigger spurious
full rewrites, and fail final score floors. Now uses weighted dimension scores
as primary (same caliber as best-of-N), 综合评分 as fallback only."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


class ResolveOverallScoreRegression(unittest.TestCase):
    def _resolve(self, scores):
        from novel_generator.quality_loop_controller import _resolve_overall_score
        return _resolve_overall_score(scores)

    def test_weighted_primary_over_inconsistent_holistic(self):
        """THE bug: dims all 8+ but holistic 综合评分=6.0. Old impl returned
        6.0; new impl must return the weighted ~8.x so the loop recognizes the
        ceiling-level draft."""
        scores = {
            "剧情连贯性": 8.3, "角色一致性": 8.5, "写作质量": 8.4,
            "架构遵循度": 9.0, "设定遵循度": 8.7, "字数达标率": 8.0,
            "情感张力": 8.6, "系统机制": 7.8,
            "综合评分": 6.0,  # the internally-inconsistent holistic field
        }
        result = self._resolve(scores)
        self.assertGreater(result, 7.5, f"weighted dims 8+ must score >7.5, got {result}")
        self.assertNotEqual(result, 6.0, "must NOT return the inconsistent holistic 6.0")

    def test_catastrophic_critical_dim_clamps_to_five(self):
        """A catastrophic critical dim (架构遵循度 < 4.5) must still clamp via
        calculate_weighted_score — the gate is appropriate for shipping
        decisions (a broken consistency dim should block)."""
        scores = {
            "剧情连贯性": 8.0, "角色一致性": 8.0, "写作质量": 9.0,
            "架构遵循度": 3.0,  # catastrophic
            "设定遵循度": 8.0, "字数达标率": 8.0, "情感张力": 8.0, "系统机制": 8.0,
            "综合评分": 9.0,  # holistic disagrees; clamp must win for gating
        }
        result = self._resolve(scores)
        self.assertLessEqual(result, 5.0, f"catastrophic critical dim must clamp <=5.0, got {result}")

    def test_fallback_to_holistic_when_no_dimensions(self):
        """When dimensions are absent (heuristic fallback scoring), the holistic
        综合评分 must still be used as fallback."""
        scores = {"综合评分": 5.5, "评分模式": "关键词"}
        result = self._resolve(scores)
        self.assertEqual(result, 5.5)

    def test_zero_when_nothing_present(self):
        self.assertEqual(self._resolve({}), 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
