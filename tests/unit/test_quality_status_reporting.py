"""Regression tests for quality-loop status -> reporting mapping.

Root cause fixed:
1. QualityLoopController returns status == "success" on a clean pass
   (execute_quality_loop return), but _run_quality_loop_with_reporting
   checked ``status == "pass"`` which never matches. The pass branch
   (can_finalize=True) was dead code, so every cleanly-passing chapter was
   reported as "ended" with can_finalize=False.
2. _post_loop_updates recorded stats ``overall`` from the dimension-weighted
   score (best_scores['综合评分']) but derived ``status`` from ``final_score``
   which can be independently clamped. This produced score=9.x +
   status=best_effort for the same chapter.
"""
from __future__ import annotations

from ui.generation_handlers import classify_quality_loop_status
from novel_generator.quality_loop_controller import _stats_status_from_scores


def test_success_is_classified_as_pass():
    info = classify_quality_loop_status("success", final_score=9.2, hard_gate_blocked=False)
    assert info.is_pass is True
    assert info.can_finalize is True
    assert info.stage == "quality_pass"


def test_pass_legacy_status_still_classified_as_pass():
    info = classify_quality_loop_status("pass", final_score=9.0, hard_gate_blocked=False)
    assert info.is_pass is True
    assert info.can_finalize is True


def test_max_iterations_reached_is_not_a_pass():
    info = classify_quality_loop_status(
        "max_iterations_reached", final_score=9.1, hard_gate_blocked=False
    )
    assert info.is_pass is False
    assert info.can_finalize is False


def test_hard_gate_blocked_is_not_a_pass_regardless_of_score():
    info = classify_quality_loop_status(
        "hard_gate_blocked", final_score=9.3, hard_gate_blocked=True
    )
    assert info.is_pass is False
    assert info.can_finalize is False


def test_stats_status_consistent_with_recorded_overall():
    best_scores = {"综合评分": 9.0, "写作质量": 9.1}
    status = _stats_status_from_scores(best_scores, final_score=9.0, threshold=8.5)
    assert status == "success"


def test_stats_status_best_effort_when_score_below_threshold():
    best_scores = {"综合评分": 5.5, "写作质量": 5.5}
    status = _stats_status_from_scores(best_scores, final_score=5.5, threshold=8.5)
    assert status == "best_effort"


def test_stats_status_reflects_final_score_not_inflated_prose():
    """Status must reflect the quality loop's decision (final_score), not the
    headline prose score. When a chapter has strong prose (综合评分 9.4) but a
    gate legitimately lowered the decision score (final_score 5.5), the status
    must be best_effort so the user sees the real verdict — not a masked pass."""
    best_scores = {"综合评分": 9.4, "写作质量": 9.5}
    final_score = 5.5  # legitimately lowered by a gate
    status = _stats_status_from_scores(best_scores, final_score=final_score, threshold=8.5)
    assert status == "best_effort"


def test_handler_delegates_status_classification_to_contract():
    """The handler must classify the quality-loop status via the tested
    classify_quality_loop_status() contract. A revert to the legacy inline
    `elif status == 'pass'` check would drop this delegation and break the
    test, guarding against the dead-code regression."""
    import ui.generation_handlers as gh
    from ui.generation_handlers import classify_quality_loop_status

    src = open(gh.__file__, encoding='utf-8').read()
    assert 'classify_quality_loop_status(status' in src, (
        'handler must delegate status classification to classify_quality_loop_status'
    )
    info = classify_quality_loop_status('success', 9.2, False)
    assert info.is_pass and info.can_finalize
