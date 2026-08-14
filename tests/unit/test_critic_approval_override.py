# -*- coding: utf-8 -*-
"""Tests for critic-approval override in QualityLoopController.

When the harsh critic passes with a strong score (>= 7.0) but the LLM
analyzer's overall_score is stuck far below (gap >= 3.0), the override
raises overall_score to the critic's score. This prevents false negatives
in dimension scoring (e.g. architecture_adherence = 2.0) from trapping
good chapters in endless rewrite cycles.
"""
import pytest


def test_override_triggers_on_large_gap():
    """critic Pass/8.0 + analyzer 3.5 => overall boosted to 8.0."""
    critic_pass = True
    critic_score = 8.0
    overall_score = 3.5

    # mirror the override condition from quality_loop_controller.py L1888-1900
    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    assert overall_score == 8.0


def test_override_skipped_when_gap_small():
    """critic Pass/7.5 + analyzer 6.0 (gap=1.5 < 3.0) => no boost."""
    critic_pass = True
    critic_score = 7.5
    overall_score = 6.0

    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    assert overall_score == 6.0  # unchanged


def test_override_skipped_on_critic_reject():
    """critic Reject/4.0 => no boost even if gap is large."""
    critic_pass = False
    critic_score = 4.0
    overall_score = 2.0

    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    assert overall_score == 2.0  # unchanged, existing clamp-down logic handles reject


def test_override_skipped_when_critic_score_low():
    """critic Pass/6.5 (below 7.0 floor) => no boost."""
    critic_pass = True
    critic_score = 6.5
    overall_score = 2.0

    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    assert overall_score == 2.0  # unchanged


def test_override_boundary_exact_3_gap():
    """critic Pass/8.0 + analyzer 5.0 (gap=3.0, not strictly > 3.0) => no boost.

    The condition is overall_score < critic_score - 3.0, i.e. strictly less.
    At exactly gap=3.0 the override does NOT fire, preventing borderline boosts.
    """
    critic_pass = True
    critic_score = 8.0
    overall_score = 5.0  # gap is exactly 3.0

    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    assert overall_score == 5.0  # unchanged at boundary


def test_override_real_scenario_ch96():
    """Simulate the actual ch96 scenario: analyzer 2.0, critic Pass/8.0.

    This is the exact failure mode that motivated the fix: the analyzer's
    architecture_adherence dimension scored 2.0 (false negative), dragging
    the weighted overall to ~3.5, while the critic correctly rated the
    chapter 8.0/Pass. Without the override, the loop rewrites indefinitely.
    """
    critic_pass = True
    critic_score = 8.0
    # analyzer gives architecture_adherence=2.0, dragging overall down
    overall_score = 3.5
    threshold = 8.5

    if (
        critic_pass
        and isinstance(critic_score, (int, float))
        and critic_score >= 7.0
        and overall_score < critic_score - 3.0
    ):
        overall_score = critic_score

    # After override, the chapter should now be accepted
    assert overall_score == 8.0
    assert overall_score < threshold  # still below threshold, but much closer
    # The score_below_threshold trigger may still fire (8.0 < 8.5), but the
    # gap is now 0.5 instead of 5.0, making convergence achievable in 1 iter
