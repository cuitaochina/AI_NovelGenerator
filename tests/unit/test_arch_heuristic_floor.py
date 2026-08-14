# -*- coding: utf-8 -*-
"""Tests for Round-29 architecture_adherence heuristic floor in analyze_content.

The LLM semantic scorer is noisy on the 0.05-weight, circuit-breaker-gated
architecture_adherence dimension, producing false-negative 2-3 scores on
chapters that follow the architecture. calculate_weighted_score treats it as
a critical dimension, so a false negative triggers the catastrophic veto and
tanks good chapters to ~3.0. This floor raises the LLM score to the heuristic
baseline (concept/character keyword hits) so the veto no longer mis-fires.
"""
import pytest

from chapter_quality_analyzer import ChapterQualityAnalyzer


class _FakeScorer:
    """Minimal stand-in for LLMSemanticScorer returning a fixed dimension dict."""

    def __init__(self, arch_score: float, others: float = 7.0):
        self._arch = arch_score
        self._others = others
        self.last_parse_failure = None

    def score_content(self, content, architecture_context, blueprint_context):
        return {
            "剧情连贯性": self._others,
            "角色一致性": self._others,
            "写作质量": self._others,
            "架构遵循度": self._arch,
            "设定遵循度": self._others,
            "字数达标率": self._others,
            "情感张力": self._others,
            "系统机制": self._others,
            "问题描述": "test",
            "修改建议": "test",
        }


def _make_analyzer(tmp_path):
    a = ChapterQualityAnalyzer(str(tmp_path), llm_config=None)
    # give the heuristic something to chew on: content mentions a concept + char
    a.architecture_content = "fake architecture"
    a.core_concepts = ["命轨"]
    a.main_characters = ["秦昭野"]
    return a


def test_arch_floor_raises_false_negative(tmp_path):
    """LLM architecture 3.0 with hits in content => floored up to heuristic."""
    a = _make_analyzer(tmp_path)
    a.llm_scorer = _FakeScorer(arch_score=3.0)
    content = "秦昭野凝视着命轨，引炁入体。"
    scores = a.analyze_content(content, use_llm=True)
    heur = a.analyze_architecture_adherence(content)  # 5.0 + 0.2 + 0.5 = 5.7
    assert scores["架构遵循度"] == pytest.approx(heur, abs=0.01)
    assert scores["架构遵循度"] > 3.0


def test_arch_floor_skipped_when_llm_already_high(tmp_path):
    """LLM architecture 8.0 (>= heuristic) => unchanged."""
    a = _make_analyzer(tmp_path)
    a.llm_scorer = _FakeScorer(arch_score=8.0)
    content = "秦昭野凝视着命轨。"
    scores = a.analyze_content(content, use_llm=True)
    assert scores["架构遵循度"] == 8.0


def test_no_catastrophic_veto_after_floor(tmp_path):
    """Floored architecture (>=4.5) must not trigger catastrophic veto,
    so 综合评分 reflects the real weighted sum instead of min(score, 5.0)=3.0."""
    a = _make_analyzer(tmp_path)
    a.llm_scorer = _FakeScorer(arch_score=3.0, others=8.0)
    content = "秦昭野凝视着命轨。"
    scores = a.analyze_content(content, use_llm=True)
    # without the floor, arch=3.0 < 4.5 catastrophic => 综合评分 would be 3.0
    assert scores["综合评分"] > 4.5


def test_arch_floor_when_no_concept_hits(tmp_path):
    """Even with zero concept hits the heuristic baseline is 5.0 (>=4.5),
    so a false-negative 2.0 is still lifted above the catastrophic gate."""
    a = _make_analyzer(tmp_path)
    a.core_concepts = []
    a.main_characters = []
    a.llm_scorer = _FakeScorer(arch_score=2.0)
    content = "一片寂静。"
    scores = a.analyze_content(content, use_llm=True)
    assert scores["架构遵循度"] == pytest.approx(5.0, abs=0.01)
    assert scores["综合评分"] > 4.5
