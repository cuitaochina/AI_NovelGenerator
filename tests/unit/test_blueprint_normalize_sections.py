# -*- coding: utf-8 -*-
"""Tests for the blueprint section-detection fix (FIX-BP-NORMALIZE).

_normalize_missing_sections previously detected present sections by number
only, which produced false "present" matches on LLM-invented sections like
"3. 场景链" (counted as section 3 even though its name is not 匠心思维应用).
This masked genuinely-missing required sections and caused all strict
validation to fail, wasting every retry attempt.

The fix detects present sections by BOTH number and exact name, matching
what _strict_validation requires, so missing sections are correctly
identified and stubbed.
"""
from __future__ import annotations

import unittest

from novel_generator.blueprint import StrictChapterGenerator


# A chapter block whose section headers use valid but non-canonical names.
_MISALIGNED_BLOCK = (
    "第4章 - 测试章节\n\n"
    "1. 基础元信息\n章节序号：第4章\n\n"
    "2. 张力与冲突\n冲突类型：测试冲突\n\n"
    "3. 场景链\n非标准节\n\n"
    "4. 伏笔与信息差\n本章植入伏笔：无\n\n"
    "5. 人物与关系变化\n非标准节\n\n"
    "6. 暧昧与修罗场\n节名错位\n\n"
    "7. 衔接设计与结尾状态\n节名带后缀\n"
)


class TestNormalizeDetectsByName(unittest.TestCase):
    def _make_generator(self):
        return StrictChapterGenerator.__new__(StrictChapterGenerator)

    def test_misaligned_sections_detected_as_missing(self):
        gen = self._make_generator()
        _, fixes = gen._normalize_missing_sections(_MISALIGNED_BLOCK, 4, 4)
        self.assertGreaterEqual(fixes, 4)

    def test_stubs_make_required_names_present(self):
        gen = self._make_generator()
        fixed, _ = gen._normalize_missing_sections(_MISALIGNED_BLOCK, 4, 4)
        for name in ("匠心思维应用", "暧昧与修罗场", "剧情精要", "衔接设计"):
            self.assertIn(name, fixed)

    def test_stubs_do_not_trigger_placeholder_gate(self):
        """Auto-stubbed sections use a sentinel that the strict
        placeholder gate does not flag, so a partial-but-real blueprint
        can pass structural validation instead of deadlocking between
        the missing-section gate and the placeholder gate."""
        gen = self._make_generator()
        fixed, fixes = gen._normalize_missing_sections(_MISALIGNED_BLOCK, 4, 4)
        self.assertGreaterEqual(fixes, 4)
        validation = gen._strict_validation(fixed, 4, 4)
        missing_errs = [e for e in validation["errors"] if "缺失节" in e]
        placeholder_errs = [e for e in validation["errors"] if "占位符" in e]
        self.assertEqual(len(missing_errs), 0)
        self.assertEqual(len(placeholder_errs), 0)

    def test_canonical_block_not_over_stubbed(self):
        gen = self._make_generator()
        canonical = (
            "第1章 - 完整章节\n\n"
            "1. 基础元信息\n内容\n\n"
            "2. 张力与冲突\n内容\n\n"
            "3. 匠心思维应用\n内容\n\n"
            "4. 伏笔与信息差\n内容\n\n"
            "5. 暧昧与修罗场\n内容\n\n"
            "6. 剧情精要\n内容\n\n"
            "7. 衔接设计\n内容\n"
        )
        fixed, fixes = gen._normalize_missing_sections(canonical, 1, 1)
        self.assertEqual(fixes, 0)
        self.assertEqual(fixed.count("## 3. 匠心思维应用"), 0)
        self.assertEqual(fixed.count("## 6. 剧情精要"), 0)


if __name__ == "__main__":
    unittest.main()
