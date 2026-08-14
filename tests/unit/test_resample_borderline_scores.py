"""Tests for multi-sample borderline scoring (FIX-F) in the quality loop.

The LLM-based dimension scorer has +/-1.5 noise per call. A chapter that
deserves ~8.5 can score 6.7 on one call. When the quality loop rewrites
chasing that phantom weakness, the next call noise lands at 6.7 again -- the
loop never converges because the measurement IS the noise source (see ch25
plateau at 6.72 across 9 iterations while the critic gave 8.5 every time).

FIX-F: when the first score is borderline [hard_reject, threshold), re-score
2 more times and take the per-dimension median. This costs extra calls ONLY on
borderline chapters (where variance matters), not clean passes or failures.
"""
from __future__ import annotations

from novel_generator.quality_loop_controller import QualityLoopController


# ---- _median_merge_scores ----------------------------------------------

def test_median_merge_takes_per_dimension_median():
    samples = [
        {"剧情连贯性": 7.0, "角色一致性": 6.5, "综合评分": 6.72, "问题描述": "low sample"},
        {"剧情连贯性": 9.0, "角色一致性": 9.0, "综合评分": 8.8, "问题描述": "high sample"},
        {"剧情连贯性": 8.0, "角色一致性": 8.0, "综合评分": 8.0, "问题描述": "mid sample"},
    ]
    merged = QualityLoopController._median_merge_scores(samples, ["剧情连贯性", "角色一致性"])
    assert merged["剧情连贯性"] == 8.0
    assert merged["角色一致性"] == 8.0
    assert merged["综合评分"] == 8.0


def test_median_merge_preserves_non_numeric_metadata():
    """Non-numeric keys (problem descriptions, conflict items) survive from
    the first sample so downstream feedback wiring still works."""
    samples = [
        {"剧情连贯性": 7.0, "问题描述": "real feedback", "_critic": {"x": 1}},
        {"剧情连贯性": 9.0, "问题描述": "other"},
    ]
    merged = QualityLoopController._median_merge_scores(samples, ["剧情连贯性"])
    assert merged["剧情连贯性"] == 8.0
    assert merged["问题描述"] == "real feedback"
    assert merged["_critic"] == {"x": 1}


def test_median_merge_handles_missing_keys():
    samples = [
        {"剧情连贯性": 7.0},
        {"剧情连贯性": 9.0},
    ]
    merged = QualityLoopController._median_merge_scores(samples, ["剧情连贯性", "角色一致性"])
    assert merged["剧情连贯性"] == 8.0


def test_median_merge_single_sample_returns_base():
    """With only one sample, no median is possible -- return base unchanged."""
    samples = [{"剧情连贯性": 7.0, "综合评分": 7.0}]
    merged = QualityLoopController._median_merge_scores(samples, ["剧情连贯性"])
    assert merged["剧情连贯性"] == 7.0


# ---- _score_with_resample gating --------------------------------------

class _FakeAnalyzer:
    """Records calls and returns scripted scores in sequence."""

    def __init__(self, score_sequence):
        self._scores = list(score_sequence)
        self.calls = 0

    def analyze_content(self, content, chapter_num=None):
        if self.calls < len(self._scores):
            result = self._scores[self.calls]
        else:
            result = self._scores[-1]
        self.calls += 1
        return dict(result)

    def get_dimension_names(self):
        return ["剧情连贯性", "角色一致性", "写作质量"]


class _FakePolicy:
    hard_reject_threshold = 5.0
    resample_borderline_scores = True
    default_quality_threshold = 8.5


def _make_controller(analyzer):
    ctrl = QualityLoopController.__new__(QualityLoopController)
    ctrl.analyzer = analyzer
    ctrl.policy = _FakePolicy()
    return ctrl


def test_resample_skipped_on_clean_pass():
    """Score >= threshold: no resampling, single call."""
    analyzer = _FakeAnalyzer([{"综合评分": 9.0, "剧情连贯性": 9.0}])
    ctrl = _make_controller(analyzer)
    result = ctrl._score_with_resample("content", chapter_num=1, threshold=8.5)
    assert analyzer.calls == 1
    assert result["综合评分"] == 9.0


def test_resample_skipped_on_clear_failure():
    """Score < hard_reject_threshold: no resampling, single call."""
    analyzer = _FakeAnalyzer([{"综合评分": 3.0, "剧情连贯性": 3.0}])
    ctrl = _make_controller(analyzer)
    result = ctrl._score_with_resample("content", chapter_num=1, threshold=8.5)
    assert analyzer.calls == 1


def test_resample_triggered_on_borderline():
    """Score in [hard_reject, threshold): resample and median-merge.
    This is the ch25 scenario -- first call 6.72, resamples reveal 8.x."""
    analyzer = _FakeAnalyzer([
        {"综合评分": 6.72, "剧情连贯性": 7.0, "角色一致性": 6.5, "写作质量": 7.0},
        {"综合评分": 8.8, "剧情连贯性": 9.0, "角色一致性": 9.0, "写作质量": 8.5},
        {"综合评分": 8.0, "剧情连贯性": 8.0, "角色一致性": 8.0, "写作质量": 8.0},
    ])
    ctrl = _make_controller(analyzer)
    result = ctrl._score_with_resample("content", chapter_num=25, threshold=8.5)
    assert analyzer.calls == 3  # 1 initial + 2 resamples
    merged_overall = result["综合评分"]
    # Median of [6.72, 8.8, 8.0] = 8.0, well above the 6.72 that trapped ch25
    assert merged_overall == 8.0
    assert merged_overall > 6.72


def test_resample_can_be_disabled_via_policy():
    """resample_borderline_scores=False turns off the feature."""
    analyzer = _FakeAnalyzer([{"综合评分": 6.72, "剧情连贯性": 7.0}])
    ctrl = _make_controller(analyzer)
    ctrl.policy.resample_borderline_scores = False
    result = ctrl._score_with_resample("content", chapter_num=25, threshold=8.5)
    assert analyzer.calls == 1
