# -*- coding: utf-8 -*-
"""Regression tests for FIX-A1/A2: no-mechanism chapter scoring fairness.

FIX-A1: LLMSemanticScorer injects a dimension-8 scoring exemption when the
        blueprint declares 无新增机制, so a mystery/scholarly chapter that
        correctly omits the system is not penalized for "lacking mechanics".
FIX-A2: analyze_system_mechanism (keyword fallback) inverts its criterion for
        no-mechanism chapters — clean (no panels) = 8.5, panels = penalized.
FIX-A1b: _load_blueprint_for_scoring reads the authoritative blueprint file
         (chapter_blueprints/chapter_N.txt) instead of the 34-char-truncating
         Novel_directory.txt regex, so the exemption actually triggers.
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from chapter_quality_analyzer import (  # noqa: E402
    ChapterQualityAnalyzer,
    LLMSemanticScorer,
    _blueprint_is_no_mechanism,
    _NO_MECHANISM_SCORING_EXEMPTION,
)
from pathlib import Path  # noqa: E402


NO_MECH_BP = "系统机制变化：无新增机制。本章作为谜案开篇，不引入新系统功能。\n"
REAL_MECH_BP = "系统机制变化：【天书·初鸣】——主角可窥探目标命轨裂痕。\n"
FORESHADOW_BP = "系统机制变化：天书命轨系统——本章不正式开启，仅建立伏笔。\n"


def _make_analyzer(novel_path):
    a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
    a.novel_path = Path(novel_path)
    a.directory_content = ""
    a.architecture_content = ""
    a.core_concepts = []
    a.cultivation_ranks = []
    return a


def _write_blueprint(novel_path, chapter_num, mechanism_line):
    bp_dir = os.path.join(novel_path, "chapter_blueprints")
    os.makedirs(bp_dir, exist_ok=True)
    with open(os.path.join(bp_dir, f"chapter_{chapter_num}.txt"), "w",
              encoding="utf-8", newline="\n") as fh:
        fh.write(f"第{chapter_num}章 测试\n## 1. 基础\n")
        fh.write(mechanism_line + "\n")


class TestBlueprintDetection(unittest.TestCase):
    """_blueprint_is_no_mechanism correctly classifies the three chapter kinds."""

    def test_no_mechanism_detected(self):
        self.assertTrue(_blueprint_is_no_mechanism(NO_MECH_BP))

    def test_real_mechanism_not_detected(self):
        self.assertFalse(_blueprint_is_no_mechanism(REAL_MECH_BP))

    def test_foreshadow_not_detected_as_no_mechanism(self):
        """Foreshadow chapters have their own lock (FIX-8/9); they must NOT
        trigger the no-mechanism scoring exemption."""
        self.assertFalse(_blueprint_is_no_mechanism(FORESHADOW_BP))

    def test_empty_blueprint(self):
        self.assertFalse(_blueprint_is_no_mechanism(""))
        self.assertFalse(_blueprint_is_no_mechanism(None))


class TestExemptionBlock(unittest.TestCase):
    """The exemption block tells the critic the right criterion."""

    def test_exemption_mentions_compliance_score(self):
        self.assertIn("8.5-9.5", _NO_MECHANISM_SCORING_EXEMPTION)

    def test_exemption_forbids_penalizing_absence(self):
        self.assertIn("不得因为", _NO_MECHANISM_SCORING_EXEMPTION)
        self.assertIn("没有系统机制内容", _NO_MECHANISM_SCORING_EXEMPTION)


class TestLoadBlueprintForScoring(unittest.TestCase):
    """FIX-A1b: file-first loading so detection actually triggers."""

    def test_reads_blueprint_file_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            _write_blueprint(tmp, 25, NO_MECH_BP)
            a = _make_analyzer(tmp)
            bp = a._load_blueprint_for_scoring(25)
            self.assertIn("无新增机制", bp)
            self.assertTrue(_blueprint_is_no_mechanism(bp))

    def test_falls_back_to_directory_when_file_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = _make_analyzer(tmp)
            # No blueprint file, no directory → empty
            self.assertEqual(a._load_blueprint_for_scoring(25), "")

    def test_returns_empty_for_none(self):
        a = _make_analyzer(tempfile.gettempdir())
        self.assertEqual(a._load_blueprint_for_scoring(None), "")


class TestSystemMechanismScoringInversion(unittest.TestCase):
    """FIX-A2: no-mechanism chapter scoring is inverted."""

    CLEAN = "顾砚秋校勘古籍，发现起居注存在系统性抽撤。她记下每一处异常。"
    PANELS = "鉴史系统·主动触发。\n经验值+30。\n校勘者经验池：260/400。"

    def _setup(self, mechanism_line):
        tmp = tempfile.TemporaryDirectory()
        _write_blueprint(tmp.name, 25, mechanism_line)
        a = _make_analyzer(tmp.name)
        return tmp, a

    def test_no_mechanism_clean_scores_high(self):
        tmp, a = self._setup(NO_MECH_BP)
        with tmp:
            score = a.analyze_system_mechanism(self.CLEAN, chapter_num=25)
            self.assertGreaterEqual(score, 8.0,
                                    "clean no-mechanism chapter must score high")

    def test_no_mechanism_panels_score_lower_than_clean(self):
        tmp, a = self._setup(NO_MECH_BP)
        with tmp:
            clean_score = a.analyze_system_mechanism(self.CLEAN, chapter_num=25)
            panel_score = a.analyze_system_mechanism(self.PANELS, chapter_num=25)
            self.assertGreater(clean_score, panel_score,
                               "panels must be penalized even on no-mech chapters")

    def test_real_mechanism_no_inversion(self):
        """A real-mechanism chapter must NOT get the inverted high baseline."""
        tmp, a = self._setup(REAL_MECH_BP)
        with tmp:
            score = a.analyze_system_mechanism(self.CLEAN, chapter_num=25)
            self.assertLess(score, 8.0,
                            "real-mechanism chapter must not get no-mech exemption")

    def test_no_chapter_num_backward_compatible(self):
        """Calling without chapter_num must behave as before (no inversion)."""
        a = _make_analyzer(tempfile.gettempdir())
        score = a.analyze_system_mechanism(self.CLEAN)
        self.assertLess(score, 8.0, "no chapter_num → no inversion")

    def test_foreshadow_not_inverted(self):
        """Foreshadow chapters (FIX-8/9) must not trigger the no-mech inversion."""
        tmp, a = self._setup(FORESHADOW_BP)
        with tmp:
            score = a.analyze_system_mechanism(self.CLEAN, chapter_num=25)
            self.assertLess(score, 8.0, "foreshadow chapter must not get no-mech exemption")


class TestLLMCriticPromptInjection(unittest.TestCase):
    """FIX-A1: the exemption reaches the LLM critic prompt."""

    def test_exemption_appended_for_no_mechanism_blueprint(self):
        bp = NO_MECH_BP
        prompt = (
            LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT.format(
                architecture_context="架构",
                blueprint_context=bp,
                content="正文",
            )
            + (_NO_MECHANISM_SCORING_EXEMPTION
               if _blueprint_is_no_mechanism(bp) else "")
        )
        self.assertIn("无机制章评判豁免", prompt)

    def test_no_exemption_for_real_mechanism(self):
        bp = REAL_MECH_BP
        exempt = _NO_MECHANISM_SCORING_EXEMPTION if _blueprint_is_no_mechanism(bp) else ""
        self.assertEqual(exempt, "")



class TestSettingAdherenceInversion(unittest.TestCase):
    """FIX-A3: analyze_setting_adherence inverts for no-mechanism chapters."""

    CLEAN = "顾砚秋校勘古籍，发现起居注存在系统性抽撤。她记下每一处异常。"
    PANELS = "鉴史系统·主动触发。\n经验值+30。"

    def _setup(self, mechanism_line):
        tmp = tempfile.TemporaryDirectory()
        _write_blueprint(tmp.name, 25, mechanism_line)
        a = _make_analyzer(tmp.name)
        return tmp, a

    def test_no_mechanism_clean_scores_high(self):
        tmp, a = self._setup(NO_MECH_BP)
        with tmp:
            score = a.analyze_setting_adherence(self.CLEAN, chapter_num=25)
            self.assertGreaterEqual(score, 7.5)

    def test_real_mechanism_no_inversion(self):
        tmp, a = self._setup(REAL_MECH_BP)
        with tmp:
            score = a.analyze_setting_adherence(self.CLEAN, chapter_num=25)
            self.assertLess(score, 7.5)

    def test_no_chapter_num_backward_compatible(self):
        a = _make_analyzer(tempfile.gettempdir())
        score = a.analyze_setting_adherence(self.CLEAN)
        self.assertLess(score, 7.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
