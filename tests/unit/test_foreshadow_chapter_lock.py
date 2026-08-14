# -*- coding: utf-8 -*-
"""Regression tests for FIX-8/9/10: foreshadow-chapter mechanism lock + term cleaning.

FIX-8: _FORESHADOW_MECHANISM_MARKERS detects "前置伏笔章" mechanism lines
       (不正式开启 / 建立伏笔 / 埋下伏笔 / 不做任何说明 / 前置概念).
FIX-9: foreshadow chapters emit a specialized lock that bans disguised
       system panels (【碑文共鸣：X分】), modern UI words (光幕/提示音), and
       system-term definitions (结契/锁钥/宿主), while the no-mechanism lock
       still fires for pure "无新增机制" chapters.
FIX-10: _sanitize_external_track_terms replaces 光幕→光影, 提示音→鸣响.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from novel_generator.quality_loop_controller import (  # noqa: E402
    QualityLoopController,
    FORESHADOW_LOCK_TEMPLATE,
)
from novel_generator.text_optimizer import (  # noqa: E402
    ChapterTextOptimizer,
    FORESHADOW_LOCK_TEMPLATE as TO_TEMPLATE,
)


def _write_bp(novel_dir, chapter_num, mechanism_line):
    bp_dir = os.path.join(novel_dir, "chapter_blueprints")
    os.makedirs(bp_dir, exist_ok=True)
    with open(os.path.join(bp_dir, f"chapter_{chapter_num}.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(f"第{chapter_num}章 测试\n## 1. 基础\n")
        fh.write(mechanism_line + "\n")
        fh.write("## 7. 衔接\n其他内容\n")


# The real ch1 blueprint mechanism line (verbatim from the project).
CH1_MECH = (
    "系统机制变化：天书命轨系统——本章不正式开启，仅通过残片异常反应"
    "（血液浸润微光）和章末“初鸣”前兆（意识深处的远端鸣响）建立伏笔。"
    "系统将在后续章节通过特定条件触发正式激活。"
)


class TestForeshadowMarkers(unittest.TestCase):
    """FIX-8: foreshadow phrasings trigger detection."""

    def _load(self, novel_dir, ch):
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl.novel_path = novel_dir
        ctrl._canonical_system_term = None
        return ctrl._load_no_mechanism_lock(ch)

    def test_ch1_foreshadow_lock_nonempty(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_bp(tmp, 1, CH1_MECH)
            lock = self._load(tmp, 1)
            self.assertGreater(len(lock), 100, "foreshadow lock must be non-trivial")

    def test_foreshadow_markers_each_trigger(self):
        cases = [
            "系统机制变化：本章不正式开启系统",
            "系统机制变化：建立伏笔，后续展开",
            "系统机制变化：埋下伏笔",
            "系统机制变化：不做任何说明性叙述",
            "系统机制变化：前置概念，仅暗示",
        ]
        for mech in cases:
            with tempfile.TemporaryDirectory() as tmp:
                _write_bp(tmp, 9, mech)
                lock = self._load(tmp, 9)
                self.assertGreater(len(lock), 100, f"failed for: {mech}")

    def test_real_mechanism_still_empty(self):
        """A chapter that actually activates a system must NOT be locked."""
        with tempfile.TemporaryDirectory() as tmp:
            _write_bp(tmp, 2, "系统机制变化：【天书·初鸣】——主角可窥探目标命轨裂痕。")
            lock = self._load(tmp, 2)
            self.assertEqual(lock, "")

    def test_no_mechanism_still_locked(self):
        """Pure 无新增机制 chapters keep the original no-mechanism lock."""
        with tempfile.TemporaryDirectory() as tmp:
            _write_bp(tmp, 3, "系统机制变化：无新增机制")
            lock = self._load(tmp, 3)
            self.assertGreater(len(lock), 100)
            self.assertIn("系统面板", lock)
            self.assertNotIn("前置伏笔章", lock)


class TestForeshadowLockContent(unittest.TestCase):
    """FIX-9: the foreshadow lock text bans the right things."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        _write_bp(self.tmp.name, 1, CH1_MECH)
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl.novel_path = self.tmp.name
        ctrl._canonical_system_term = None
        self.lock = ctrl._load_no_mechanism_lock(1)

    def tearDown(self):
        self.tmp.cleanup()

    def test_bans_disguised_panel_examples(self):
        self.assertIn("碑文共鸣", self.lock)
        self.assertIn("残篇感应", self.lock)

    def test_bans_modern_ui_words(self):
        for w in ("光幕", "提示音", "载入进度", "关联度", "兼容度"):
            self.assertIn(w, self.lock, f"lock missing ban on {w}")

    def test_bans_system_term_definitions(self):
        for w in ("结契", "锁钥", "宿主"):
            self.assertIn(w, self.lock, f"lock missing ban on {w}")

    def test_preserves_mystery_directive(self):
        self.assertIn("悬念", self.lock)

    def test_template_identical_across_modules(self):
        self.assertEqual(FORESHADOW_LOCK_TEMPLATE, TO_TEMPLATE)


class TestTermCleaningFix10(unittest.TestCase):
    """FIX-10: 光幕/提示音 replaced by classical equivalents."""

    def test_guangmu_replaced(self):
        cleaned, n = QualityLoopController._sanitize_external_track_terms("光幕亮了一下")
        self.assertNotIn("光幕", cleaned)
        self.assertIn("光影", cleaned)
        self.assertGreaterEqual(n, 1)

    def test_tishiyin_replaced(self):
        cleaned, n = QualityLoopController._sanitize_external_track_terms("像是提示音一样")
        self.assertNotIn("提示音", cleaned)
        self.assertIn("鸣响", cleaned)

    def test_ch1_leak_line_cleaned(self):
        line = "光幕在他闭眼时亮了一下，几乎像提示音一样的古篆铭文。"
        cleaned, n = QualityLoopController._sanitize_external_track_terms(line)
        self.assertNotIn("光幕", cleaned)
        self.assertNotIn("提示音", cleaned)
        self.assertGreaterEqual(n, 2)

    def test_clean_prose_untouched(self):
        cleaned, _ = QualityLoopController._sanitize_external_track_terms("残片泛起微光，温热如玉。")
        self.assertIn("残片泛起微光", cleaned)


if __name__ == "__main__":
    unittest.main(verbosity=2)