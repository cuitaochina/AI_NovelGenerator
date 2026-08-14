# -*- coding: utf-8 -*-
"""Deterministic tests for LLMSemanticScorer ensemble averaging.

The scorer now runs the LLM audit K times and averages numeric dimensions,
unioning textual findings, to suppress single-call variance (measured
~1.0+ same-chapter swings that corrupted best-of-N + threshold decisions).
These tests use a fake adapter so the averaging/merge logic is verified
without any LLM calls.
"""
import json

import pytest

from chapter_quality_analyzer import LLMSemanticScorer


class _FakeAdapter:
    """Returns canned responses in order; "" once exhausted."""

    def __init__(self, responses):
        self._responses = list(responses)
        self.calls = 0

    def invoke(self, prompt: str) -> str:  # noqa: D401
        idx = self.calls
        self.calls += 1
        if idx < len(self._responses):
            return self._responses[idx]
        return ""


def _resp(writing: float, issue: str, suggestion: str = "微调") -> str:
    base = {
        "剧情连贯性": 8.0,
        "角色一致性": 8.0,
        "写作质量": writing,
        "架构遵循度": 8.0,
        "设定遵循度": 8.0,
        "字数达标率": 8.0,
        "情感张力": 8.0,
        "系统机制": 8.0,
        "问题描述": issue,
        "修改建议": suggestion,
    }
    return json.dumps(base, ensure_ascii=False)


def _scorer_with(responses, ensemble_size=3):
    scorer = LLMSemanticScorer({})  # ensemble_size defaults to 3 via config
    scorer.llm_adapter = _FakeAdapter(responses)
    scorer.ensemble_size = ensemble_size
    return scorer


CONTENT = "主角推开门，寒风灌入，他看清了来人的脸，瞳孔骤缩。"


def test_ensemble_averages_numeric_dimensions():
    scorer = _scorer_with([_resp(7.0, "A"), _resp(8.0, "B"), _resp(9.0, "A")])
    res = scorer.score_content(CONTENT)
    assert res is not None
    assert res["写作质量"] == pytest.approx(8.0)  # (7+8+9)/3
    assert res["剧情连贯性"] == pytest.approx(8.0)


def test_ensemble_unions_text_findings_and_dedups():
    scorer = _scorer_with(
        [_resp(7.0, "问题甲"), _resp(7.0, "问题乙"), _resp(7.0, "问题甲")]
    )
    res = scorer.score_content(CONTENT)
    assert res is not None
    assert "问题甲" in res["问题描述"]
    assert "问题乙" in res["问题描述"]
    # deduped: the repeated issue appears exactly once
    assert res["问题描述"].count("问题甲") == 1


def test_ensemble_all_parse_failures_returns_none():
    scorer = _scorer_with(["not json", "also not", "still nope"])
    res = scorer.score_content(CONTENT)
    assert res is None
    assert scorer.last_parse_failure is not None


def test_ensemble_partial_success_averages_successful_only():
    # first response unparseable, next two parse -> average of 7 and 9 = 8
    scorer = _scorer_with(["garbage", _resp(7.0, "X"), _resp(9.0, "Y")])
    res = scorer.score_content(CONTENT)
    assert res is not None
    assert res["写作质量"] == pytest.approx(8.0)


def test_ensemble_size_one_degrades_to_single_call():
    scorer = _scorer_with([_resp(7.5, "Z")], ensemble_size=1)
    res = scorer.score_content(CONTENT)
    assert res is not None
    assert res["写作质量"] == pytest.approx(7.5)
