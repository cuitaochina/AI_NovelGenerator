"""Tests for blueprint continuity fix (FIX-BP-CONTINUITY).

Verifies the blueprint generator now reads global_summary.txt and injects
already-finalized facts into the context guide, so later chapters cannot
re-narrate events established in earlier finalized chapters.
"""
from __future__ import annotations

import os
import tempfile
import unittest

from novel_generator.blueprint import StrictChapterGenerator


class TestBlueprintPriorProgressBrief(unittest.TestCase):
    def _make_generator(self) -> StrictChapterGenerator:
        return StrictChapterGenerator.__new__(StrictChapterGenerator)

    def test_empty_filepath_returns_empty(self) -> None:
        gen = self._make_generator()
        self.assertEqual(gen._load_prior_progress_brief("", 4), "")

    def test_no_summary_file_returns_empty(self) -> None:
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            bp_dir = os.path.join(novel_dir, "chapter_blueprints")
            os.makedirs(bp_dir)
            filepath = os.path.join(bp_dir, "chapter_4.txt")
            self.assertEqual(gen._load_prior_progress_brief(filepath, 4), "")

    def test_blank_summary_file_returns_empty(self) -> None:
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            bp_dir = os.path.join(novel_dir, "chapter_blueprints")
            os.makedirs(bp_dir)
            filepath = os.path.join(bp_dir, "chapter_4.txt")
            with open(os.path.join(novel_dir, "global_summary.txt"), "w", encoding="utf-8") as f:
                f.write("   \n  \n")
            # filepath is the novel dir at runtime (see blueprint.py generate());
            # a blueprint file path is only used when that file exists.
            self.assertEqual(gen._load_prior_progress_brief(novel_dir, 4), "")

    def test_summary_injects_finalized_facts(self) -> None:
        """The regression case: ch3 finalized 葛彪's death; ch4 blueprint
        must receive that fact and be told not to rewrite it."""
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            bp_dir = os.path.join(novel_dir, "chapter_blueprints")
            os.makedirs(bp_dir)
            with open(os.path.join(novel_dir, "global_summary.txt"), "w", encoding="utf-8") as f:
                f.write("长期记忆账本（第3章后更新）\n\n")
                f.write("【本章事实增量】\n\n")
                f.write("- 葛彪被秦昭野以短铁锥贯穿下颌致死。\n")
                f.write("- 秦昭野脱出至矿场东缘乱石坡。\n\n")
                f.write("【当前全局状态】\n\n")
                f.write("- 断碑七天期限已废弃。\n")
                f.write("- 孟獠全面追杀即将启动。\n\n")
                f.write("【冲突记录】\n- 无冲突。\n")

            # At runtime, filepath is the novel directory (e.g. "wxhyj").
            brief = gen._load_prior_progress_brief(novel_dir, 4)

            self.assertTrue(brief, "brief must not be empty when summary exists")
            self.assertIn("葛彪", brief)
            self.assertIn("乱石坡", brief)
            self.assertIn("已发生事件", brief)
            self.assertIn("第4章之前", brief)
            # The non-essential 冲突记录 section must be filtered out.
            self.assertNotIn("冲突记录", brief)

    def test_summary_truncated_when_too_long(self) -> None:
        gen = self._make_generator()
        with tempfile.TemporaryDirectory() as novel_dir:
            bp_dir = os.path.join(novel_dir, "chapter_blueprints")
            os.makedirs(bp_dir)
            with open(os.path.join(novel_dir, "global_summary.txt"), "w", encoding="utf-8") as f:
                f.write("【本章事实增量】\n\n")
                f.write("- " + "事" * 6000 + "\n")
            brief = gen._load_prior_progress_brief(novel_dir, 4)
            # Header + body; body capped at 4500 + truncation marker.
            self.assertLess(len(brief), 5500)
            self.assertIn("已截断", brief)


if __name__ == "__main__":
    unittest.main()

