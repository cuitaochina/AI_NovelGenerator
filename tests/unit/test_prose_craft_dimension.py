# -*- coding: utf-8 -*-
"""Round 34 tests: the 写作质量 scoring dimension now measures prose
craftsmanship (not only anti-padding) and stops penalizing immersive sensory
description, plus a hard cliché-tic penalty in the 强制扣分 section.

These are contract tests on the prompt text — they lock the change in and
fail loudly if a future edit regresses the prose-craft signal.
"""
import re
import unittest

from chapter_quality_analyzer import (
    DIMENSION_WEIGHTS,
    LLMSemanticScorer,
    calculate_weighted_score,
)


class TestProseCraftDimension(unittest.TestCase):
    def _both_prompts(self):
        a = LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT
        b = LLMSemanticScorer.SCORING_PROMPT
        return [a, b]

    def test_dim3_measures_prose_craft_not_only_padding(self):
        for p in self._both_prompts():
            self.assertIn("语言成色", p, "写作质量维度必须包含'语言成色'层")
            self.assertIn("套话浓度", p, "必须检查网文套话浓度")

    def test_dim3_flags_specific_cliche_tics(self):
        # The exact tics observed in ch94 must be named so the scorer can flag them.
        for p in self._both_prompts():
            self.assertIn("瞳孔骤缩", p, "必须点名'瞳孔骤缩'套话")
            self.assertIn("压迫感如", p, "必须点名'压迫感如X'套话")

    def test_immersive_description_not_penalized_as_padding(self):
        # The old text actively penalized immersive description; the new text
        # must explicitly protect it.
        for p in self._both_prompts():
            self.assertIn("不得当水文扣分", p)
            self.assertNotIn(
                "大段伤情/环境/体感描写即使细腻，若不推进事件，仍属低密度，按水文处理",
                p,
                "旧的'沉浸描写按水文处理'反指令必须被移除",
            )

    def test_sentence_rhythm_and_show_dont_tell_criteria(self):
        for p in self._both_prompts():
            self.assertIn("句式呼吸", p, "必须检查句式节奏")
            self.assertIn("展示而非贴标签", p, "必须要求展示而非贴标签")

    def test_hard_penalty_for_cliche_tic_overuse(self):
        for p in self._both_prompts():
            self.assertIn("套话模板泛滥", p, "强制扣分项必须包含套话泛滥惩罚")

    def test_weights_unchanged_and_sum_to_one(self):
        # Surgical change: weights must be untouched.
        self.assertAlmostEqual(sum(DIMENSION_WEIGHTS.values()), 1.0, places=6)
        self.assertAlmostEqual(DIMENSION_WEIGHTS["写作质量"], 0.25)
        self.assertAlmostEqual(DIMENSION_WEIGHTS["情感张力"], 0.30)

    def test_json_keys_unchanged(self):
        # The JSON example the LLM returns must still carry all 8 dimension keys.
        for p in self._both_prompts():
            for key in (
                "剧情连贯性",
                "角色一致性",
                "写作质量",
                "架构遵循度",
                "设定遵循度",
                "字数达标率",
                "情感张力",
                "系统机制",
            ):
                self.assertIn(key, p, f"JSON 键 {key} 必须保留")

    def test_calculate_weighted_score_rewards_good_prose(self):
        # A chapter that scores well on prose craft should beat one that scores
        # poorly, all else equal — confirming the dimension now carries signal.
        good = {
            "情感张力": 8.0,
            "写作质量": 8.5,  # good prose craft
            "角色一致性": 8.0,
            "剧情连贯性": 8.0,
            "系统机制": 8.0,
            "设定遵循度": 8.0,
            "架构遵循度": 8.0,
            "字数达标率": 8.0,
        }
        bad_prose = dict(good, 写作质量=5.5)  # cliché-ridden prose
        self.assertGreater(calculate_weighted_score(good), calculate_weighted_score(bad_prose))


if __name__ == "__main__":
    unittest.main(verbosity=2)
