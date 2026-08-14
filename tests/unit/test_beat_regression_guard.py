# -*- coding: utf-8 -*-
"""Regression: quality-loop Full Rewrite can DROP narrative beats the best-of-N
draft (scene-split + BeatGuard) had landed. Evidence (ch14): best-of-N landed
放射状物证 + 独裁执笔者台词; Full Rewrite lost them. The beat_regression_guard
in execute_quality_loop compares landed beats and reverts to the best-of-N
initial draft when final regresses. This tests the comparison logic the guard
relies on (detect_missing_beats set-difference)."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


_BP = (
    "## 6. 剧情精要\n"
    "高潮：顾砚秋用考据学击穿主角假说，质问其是否为\"独裁执笔者\"。\n"
    "收尾：守阁老吏来报\"某重臣\"起草\"需封库祭山\"奏折，迫使合作。\n"
    "## 4. 伏笔与信息差\n"
    "本章植入伏笔：守阁老吏提到\"先帝初年\"后噤声。\n"
)


class BeatRegressionGuardLogic(unittest.TestCase):
    def _missing(self, text):
        from novel_generator.blueprint_beat_guard import (
            extract_narrative_beats, detect_missing_beats,
        )
        beats = extract_narrative_beats(_BP)
        return detect_missing_beats(text, beats), beats

    def test_full_rewrite_losing_climax_beat_triggers_regression(self):
        """best-of-N landed 独裁执笔者 + 需封库祭山; Full Rewrite lost the
        climax beat (独裁执笔者) -> regression must be detected so the guard
        reverts to the best-of-N draft."""
        initial = (
            "顾砚秋指着档案上的痕迹：你是新的独裁执笔者。"
            "守阁老吏跑来，某重臣起草了需封库祭山的奏折，两人被迫合作。"
        )
        final = (
            "顾砚秋质问主角，两人对峙。"
            "守阁老吏跑来，某重臣起草了需封库祭山的奏折，两人被迫合作。"
        )  # lost 独裁执笔者 (climax anchor)
        init_missing, beats = self._missing(initial)
        fin_missing, _ = self._missing(final)
        # guard logic: regressed = fin_missing - init_missing
        init_ids = {id(b) for b in init_missing}
        fin_ids = {id(b) for b in fin_missing}
        regressed = fin_ids - init_ids
        self.assertTrue(regressed, "final dropping a landed beat must be detected")
        self.assertGreater(len(fin_missing), len(init_missing),
                           "net missing must increase for the guard to revert")

    def test_no_regression_when_final_keeps_all_landed_beats(self):
        """If final keeps everything initial had (even adds more), no regression
        -> guard must NOT revert (lets genuine improvements through)."""
        initial = (
            "顾砚秋指着档案：你是新的独裁执笔者。"
            "某重臣起草需封库祭山奏折。"
        )
        final = (
            "顾砚秋指着档案：你是新的独裁执笔者。"
            "某重臣起草需封库祭山奏折。守阁老吏提到先帝初年后噤声。"
        )  # kept all, ADDED 先帝初年
        init_missing, _ = self._missing(initial)
        fin_missing, _ = self._missing(final)
        init_ids = {id(b) for b in init_missing}
        fin_ids = {id(b) for b in fin_missing}
        regressed = fin_ids - init_ids
        self.assertFalse(regressed, "no regression when final keeps all landed beats")
        self.assertFalse(len(fin_missing) > len(init_missing),
                         "net missing must not increase")

    def test_guard_present_in_execute_quality_loop(self):
        """Static guard: the beat_regression_guard must exist in the source so
        the quality loop cannot ship a beat-regressed draft."""
        path = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "novel_generator", "quality_loop_controller.py",
        )
        src = open(path, encoding="utf-8").read()
        self.assertIn("beat_regression_guard", src)
        self.assertIn("normalized_initial_content", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
