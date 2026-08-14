# -*- coding: utf-8 -*-
"""FIX-124: Tests for the LLMSemanticScorer inflation guardrail.

Evidence: a wxhyj production run gave all 24 chapters dimension scores of
8.5-9.8 (spread 0.65 on overall), while the independent critic flagged real
problems at 4.5. The guardrail detects this no-discrimination pattern and
recalibrates so the quality loop gets a usable prose-level signal.
"""

from __future__ import annotations

from chapter_quality_analyzer import LLMSemanticScorer, _apply_inflation_guardrail

DIMS = [
    "剧情连贯性",
    "角色一致性",
    "写作质量",
    "架构遵循度",
    "设定遵循度",
    "字数达标率",
    "情感张力",
    "系统机制",
]


def _make_scorer() -> LLMSemanticScorer:
    # No llm_config -> adapter stays None, but _validate_and_normalize_scores
    # still works as a pure function over its input dict.
    return LLMSemanticScorer(llm_config=None)


def _build_input(values: dict[str, float]) -> dict:
    scores = {dim: values[dim] for dim in DIMS}
    scores["问题描述"] = "test"
    scores["修改建议"] = "test"
    return scores


def test_inflated_cluster_gets_recalibrated_downward() -> None:
    scorer = _make_scorer()
    # Mirror the production pattern: all dims 8.6-9.6, tiny spread.
    inflated = _build_input(
        {
            "剧情连贯性": 9.5,
            "角色一致性": 9.8,
            "写作质量": 9.5,
            "架构遵循度": 9.5,
            "设定遵循度": 9.5,
            "字数达标率": 9.6,
            "情感张力": 9.4,
            "系统机制": 9.5,
        }
    )
    # Per-call normalization must NOT recalibrate anymore: FIX-124 moved to a
    # single post-merge pass because per-call recalibration contaminated the
    # ensemble average (recalibrated dims averaged with raw dims).
    raw = scorer._validate_and_normalize_scores(dict(inflated))
    assert raw is not None
    assert raw.get("_inflation_guard_applied") is None  # per-call path is clean
    assert raw["角色一致性"] == 9.8  # untouched

    # The single post-merge pass recalibrates the inflated cluster to [6,8].
    result = _apply_inflation_guardrail(dict(inflated))
    assert result.get("_inflation_guard_applied") is True
    for dim in DIMS:
        assert 6.0 <= result[dim] <= 8.0, f"{dim}={result[dim]} not in [6,8]"
    # ordering preserved: 9.8 (highest) must still be highest after recalibration
    assert result["角色一致性"] > result["情感张力"]


def test_genuinely_spread_high_scores_pass_through() -> None:
    scorer = _make_scorer()
    # One high score is fine, but if dims span 7.5-9.5 (spread 2.0 > 1.5),
    # the scorer IS discriminating between dimensions, so leave it alone.
    spread = _build_input(
        {
            "剧情连贯性": 7.5,
            "角色一致性": 9.5,
            "写作质量": 8.0,
            "架构遵循度": 9.0,
            "设定遵循度": 7.8,
            "字数达标率": 9.2,
            "情感张力": 8.5,
            "系统机制": 9.5,
        }
    )
    result = scorer._validate_and_normalize_scores(spread)

    assert result is not None
    assert result.get("_inflation_guard_applied") is None
    # values unchanged (within clamping)
    assert result["剧情连贯性"] == 7.5
    assert result["角色一致性"] == 9.5


def test_genuinely_moderate_scores_pass_through() -> None:
    scorer = _make_scorer()
    # A realistic good-but-not-great chapter at 6.5-7.5 must not be touched.
    moderate = _build_input(
        {
            "剧情连贯性": 7.0,
            "角色一致性": 7.5,
            "写作质量": 6.5,
            "架构遵循度": 7.0,
            "设定遵循度": 7.2,
            "字数达标率": 7.8,
            "情感张力": 6.8,
            "系统机制": 7.0,
        }
    )
    result = scorer._validate_and_normalize_scores(moderate)

    assert result is not None
    assert result.get("_inflation_guard_applied") is None
    for dim in DIMS:
        assert result[dim] == moderate[dim]


def test_low_scores_pass_through_untouched() -> None:
    scorer = _make_scorer()
    low = _build_input(
        {
            "剧情连贯性": 4.5,
            "角色一致性": 5.0,
            "写作质量": 4.0,
            "架构遵循度": 5.5,
            "设定遵循度": 4.8,
            "字数达标率": 5.0,
            "情感张力": 4.2,
            "系统机制": 4.5,
        }
    )
    result = scorer._validate_and_normalize_scores(low)

    assert result is not None
    assert result.get("_inflation_guard_applied") is None
    for dim in DIMS:
        assert result[dim] == low[dim]


def test_genuinely_excellent_chapter_not_suppressed() -> None:
    """FIX-124-RAISE regression: wxhyj ch19 had all dims in [8.67, 9.50]
    from a converged K-call ensemble (true weighted ~9.12, independent
    critic scored 8.5 Pass). The old _lo=8.5 threshold recalibrated
    this to 6.95 and killed the chapter score. The raised _lo=9.3 must
    let genuinely excellent chapters pass through."""
    scorer = _make_scorer()
    excellent = _build_input(
        {
            "剧情连贯性": 8.67,
            "角色一致性": 9.17,
            "写作质量": 9.10,
            "架构遵循度": 9.50,
            "设定遵循度": 8.67,
            "字数达标率": 8.83,
            "情感张力": 9.17,
            "系统机制": 9.17,
        }
    )
    result = _apply_inflation_guardrail(dict(excellent))
    assert result.get("_inflation_guard_applied") is None
    assert result["架构遵循度"] == 9.50
    assert result["剧情连贯性"] == 8.67

def test_cluster_at_9_9_ceiling_does_not_trigger() -> None:
    """A scorer that gives 9.9-10.0 to everything is suspicious, but the
    guardrail ceiling is 9.8; anything above is left alone so we do not
    silently cap genuine 10/10 work. (If this pattern recurs in production,
    raise the ceiling rather than expanding the band.)"""
    scorer = _make_scorer()
    ceiling = _build_input(
        {
            "剧情连贯性": 9.9,
            "角色一致性": 10.0,
            "写作质量": 9.9,
            "架构遵循度": 10.0,
            "设定遵循度": 9.9,
            "字数达标率": 10.0,
            "情感张力": 9.9,
            "系统机制": 10.0,
        }
    )
    result = scorer._validate_and_normalize_scores(ceiling)

    assert result is not None
    assert result.get("_inflation_guard_applied") is None
