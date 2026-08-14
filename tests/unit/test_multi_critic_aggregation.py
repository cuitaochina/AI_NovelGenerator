"""Regression tests for multi-critic aggregation robustness.

The old single-veto + all-parse-failed behavior let one flaky/strict agent
(parse_failed or stray Reject) veto a chapter that the scorer (9.x),
single-critic, consistency, timeline, and purity all accepted. The loop
then re-ran 3x and ended best_effort. These tests target the pure
aggregation function directly so they are deterministic (the live
multi-critic runs agents concurrently).
"""
from __future__ import annotations

from novel_generator.multi_critic_agents import _aggregate_multi_critic_results


def _agent(rating, score, parse_failed=False, issues=None):
    return {
        "rating": rating,
        "score": score,
        "issues": issues or [],
        "suggestion": "",
        "parse_failed": parse_failed,
    }


def test_all_agents_pass_yields_pass():
    results = {"a": _agent("Pass", 9.0), "b": _agent("Pass", 9.0), "c": _agent("Pass", 9.0)}
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is True
    assert agg["min_score"] == 9.0


def test_single_reject_does_not_veto_when_majority_pass():
    """One Reject among 4 Passes must not veto the chapter (single-veto bug)."""
    results = {
        "a": _agent("Pass", 9.0),
        "b": _agent("Pass", 9.0),
        "c": _agent("Pass", 9.0),
        "d": _agent("Pass", 9.0),
        "e": _agent("Reject", 4.0),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is True, "single Reject among 4 Passes must not veto"


def test_majority_reject_still_fails():
    """A true majority rejecting must still fail."""
    results = {
        "a": _agent("Reject", 4.0),
        "b": _agent("Reject", 4.0),
        "c": _agent("Reject", 4.0),
        "d": _agent("Pass", 8.0),
        "e": _agent("Pass", 8.0),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is False


def test_tie_reject_fails():
    """A 2-2 tie (half reject) fails to avoid promoting contested chapters."""
    results = {
        "a": _agent("Reject", 5.0),
        "b": _agent("Reject", 5.0),
        "c": _agent("Pass", 8.0),
        "d": _agent("Pass", 8.0),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is False


def test_all_parse_failed_is_abstain_not_fail():
    """A total parse outage (all agents failed) must abstain, not hard-fail."""
    results = {
        "a": _agent("Error", 0.0, parse_failed=True),
        "b": _agent("Error", 0.0, parse_failed=True),
        "c": _agent("Error", 0.0, parse_failed=True),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["any_parse_failed"] is True
    assert agg["overall_pass"] is True, "all-parse-failed must be abstain"


def test_some_parse_failed_does_not_block_majority():
    """If 3 of 5 agents pass and 2 parse-failed, the chapter passes (quorum
    of valid results, abstains ignored)."""
    results = {
        "a": _agent("Pass", 9.0),
        "b": _agent("Pass", 9.0),
        "c": _agent("Pass", 9.0),
        "d": _agent("Error", 0.0, parse_failed=True),
        "e": _agent("Error", 0.0, parse_failed=True),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is True
    assert agg["any_parse_failed"] is True


def test_single_outlier_low_score_does_not_fail_when_quorum_strong():
    """One 4.0-Pass among four 9.0-Passes passes: the floor is judged on the
    quorum average, not on a single agent's min, so one strict/erratic agent
    cannot veto a chapter the rest rated highly."""
    results = {
        "a": _agent("Pass", 9.0),
        "b": _agent("Pass", 9.0),
        "c": _agent("Pass", 9.0),
        "d": _agent("Pass", 4.0),
        "e": _agent("Pass", 9.0),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is True


def test_single_low_score_does_not_fail_when_rest_high():
    """One 4.0-pass among four 9.0-passes should still pass — the floor
    must be judged on quorum, not single-agent min."""
    results = {
        "a": _agent("Pass", 9.0),
        "b": _agent("Pass", 9.0),
        "c": _agent("Pass", 9.0),
        "d": _agent("Pass", 9.0),
        "e": _agent("Pass", 4.0),
    }
    agg = _aggregate_multi_critic_results(results)
    assert agg["overall_pass"] is True

def test_weak_quorum_below_floor_fails():
    """When the quorum AVERAGE is below the floor, the chapter fails even
    without explicit Rejects. This catches uniformly mediocre chapters."""
    results = {
        "a": _agent("Pass", 5.0),
        "b": _agent("Pass", 5.0),
        "c": _agent("Pass", 5.0),
        "d": _agent("Pass", 6.0),
        "e": _agent("Pass", 6.0),
    }
    agg = _aggregate_multi_critic_results(results)
    # avg = 5.4 < 6.0 floor
    assert agg["overall_pass"] is False

