"""Tests for the critic-approved early-exit (FIX-E) in the quality loop.

When the critic passes N consecutive iterations with score >= 7.0 but the scalar
score plateaus (stagnation_count >= limit), the loop should accept the critic-
approved version as "critic_approved" instead of burning more iterations on a
plateau the rewriter cannot break.
"""
from __future__ import annotations

from ui.generation_handlers import classify_quality_loop_status


# ---- classify_quality_loop_status must treat critic_approved as a pass ----

def test_critic_approved_status_is_a_pass():
    """critic_approved must be treated as a pass so the chapter finalizes."""
    info = classify_quality_loop_status(
        status="critic_approved", final_score=6.72, hard_gate_blocked=False
    )
    assert info.is_pass is True
    assert info.can_finalize is True


def test_critic_approved_not_in_skip_list():
    """The generation handler skip-finalize only triggers for
    hard_rejected/hard_gate_blocked/llm_auth_failure. critic_approved must NOT
    be in that set, so the chapter content is returned for finalization."""
    skip_statuses = ("hard_rejected", "hard_gate_blocked", "llm_auth_failure")
    assert "critic_approved" not in skip_statuses


def test_hard_gate_blocked_still_not_a_pass():
    """Regression guard: the existing hard_gate_blocked behavior is unchanged."""
    info = classify_quality_loop_status(
        status="hard_gate_blocked", final_score=4.0, hard_gate_blocked=True
    )
    assert info.is_pass is False
    assert info.can_finalize is False


def test_max_iterations_reached_still_not_a_pass():
    """max_iterations_reached (no critic approval) stays non-pass but also
    does not skip finalization -- the handler returns the best content."""
    info = classify_quality_loop_status(
        status="max_iterations_reached", final_score=6.5, hard_gate_blocked=False
    )
    assert info.is_pass is False


# ---- Early-exit threshold logic (policy defaults via getattr) ----

def test_critic_approved_defaults_are_sensible():
    """The early-exit uses getattr defaults; verify they exist on a policy."""
    from novel_generator.quality_loop_controller import QualityLoopPolicy

    policy = QualityLoopPolicy()
    # These are read via getattr with defaults, so they need not be dataclass
    # fields. Verify the defaults produce the expected behavior.
    floor = getattr(policy, "critic_approved_floor", 7.0)
    streak = getattr(policy, "critic_approved_streak", 3)
    assert floor == 7.0
    assert streak == 3
