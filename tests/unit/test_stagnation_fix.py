"""FIX-89: Stagnation logic should not count slow positive progress."""
import pytest


def simulate_stagnation_v2(score_trajectory, stagnation_threshold=0.08, stagnation_count_limit=2):
    """Simulate the FIXED stagnation logic."""
    stagnation_count = 0
    previous_score = None
    threshold = 8.5
    max_iterations = 20

    for iteration in range(min(len(score_trajectory), max_iterations)):
        score = score_trajectory[iteration]
        if iteration > 0:
            score_delta = score - previous_score
            is_improving = score_delta > 0
            is_flat = abs(score_delta) < stagnation_threshold
            if is_flat and not is_improving:
                stagnation_count += 1
                if stagnation_count >= stagnation_count_limit:
                    return iteration, score, "stagnation_stop"
            else:
                stagnation_count = 0
        previous_score = score
        if score >= threshold:
            return iteration, score, "success"

    return len(score_trajectory) - 1, score_trajectory[-1], "max_iterations_or_end"


class TestStagnationFix:
    def test_slow_positive_progress_not_stagnation(self):
        """Score improving by 0.03/iter should NOT trigger stagnation."""
        traj = [7.5, 7.53, 7.56, 7.59, 7.62, 7.65, 7.68, 7.71, 7.74, 7.77]
        it, sc, reason = simulate_stagnation_v2(traj, 0.08, 2)
        assert reason != "stagnation_stop", f"Slow progress incorrectly stopped: {reason}"

    def test_genuine_stagnation_still_triggers(self):
        """Score not improving at all SHOULD trigger stagnation."""
        traj = [7.5, 7.5, 7.5]
        it, sc, reason = simulate_stagnation_v2(traj, 0.08, 2)
        assert reason == "stagnation_stop", f"Genuine stagnation not detected: {reason}"

    def test_regression_treated_as_stagnation(self):
        """Score going DOWN slightly should trigger stagnation."""
        traj = [7.5, 7.48, 7.46]
        it, sc, reason = simulate_stagnation_v2(traj, 0.08, 2)
        assert reason == "stagnation_stop", f"Regression not detected: {reason}"

    def test_large_improvement_resets_counter(self):
        """Large improvement should reset stagnation counter."""
        # First big jump, then flat - stagnation should restart AFTER the jump
        traj = [7.0, 7.8, 7.8, 7.8]
        it, sc, reason = simulate_stagnation_v2(traj, 0.08, 2)
        # iter 0->1: delta=0.8 (improving, resets counter)
        # iter 1->2: delta=0.0 (stagnation_count=1)
        # iter 2->3: delta=0.0 (stagnation_count=2 -> stop)
        assert it == 3, f"Counter not reset by improvement: stopped at iter {it}"
        assert reason == "stagnation_stop"

    def test_slow_progress_does_not_trigger_stagnation(self):
        """Slow steady progress should NOT trigger stagnation stop.
        Even though each delta < threshold, the score IS improving."""
        traj = [7.0 + 0.03 * i for i in range(20)]
        it, sc, reason = simulate_stagnation_v2(traj, 0.08, 2)
        assert reason != "stagnation_stop", f"Slow progress incorrectly stopped: {reason}"
        # Should run all 20 iterations (max_iterations), not stop early
        assert sc >= 7.5
