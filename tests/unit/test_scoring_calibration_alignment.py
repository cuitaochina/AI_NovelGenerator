"""FIX-87: Scoring prompt calibration alignment test.

Verifies that after recalibration, the scoring system's math is consistent:
- Competent chapters (following the prompt example) score above severe threshold
- Excellent chapters CAN reach the 8.5 pass threshold
- The veto doesn't trigger for competent scores
- The prompt example output produces a weighted score in the expected range
"""
import pytest
from chapter_quality_analyzer import calculate_weighted_score, DIMENSION_WEIGHTS


class TestScoringCalibrationAlignment:
    """Verify scoring calibration is consistent with quality thresholds."""

    # The recalibrated prompt's example output (a "competent" chapter)
    COMPETENT_SCORES = {
        "剧情连贯性": 8.0, "角色一致性": 8.0, "写作质量": 7.5,
        "架构遵循度": 8.0, "设定遵循度": 7.5, "字数达标率": 8.0,
        "情感张力": 8.0, "系统机制": 7.5,
    }

    # An "excellent" chapter with strong hooks and execution
    EXCELLENT_SCORES = {
        "剧情连贯性": 9.0, "角色一致性": 9.0, "写作质量": 8.5,
        "架构遵循度": 9.0, "设定遵循度": 8.5, "字数达标率": 9.0,
        "情感张力": 9.0, "系统机制": 8.5,
    }

    # Threshold from user config
    PASS_THRESHOLD = 8.5
    SEVERE_OFFSET = 2.2
    SEVERE_THRESHOLD = PASS_THRESHOLD - SEVERE_OFFSET  # 6.3

    def test_competent_above_severe_threshold(self):
        """Competent chapter (prompt example) must clear the severe threshold."""
        score = calculate_weighted_score(dict(self.COMPETENT_SCORES))
        assert score >= self.SEVERE_THRESHOLD, (
            f"Competent chapter scored {score}, below severe threshold "
            f"{self.SEVERE_THRESHOLD} — would trigger Full Rewrite"
        )

    def test_competent_no_veto(self):
        """Competent chapter must not trigger the veto (all dims >= 6.0)."""
        score = calculate_weighted_score(dict(self.COMPETENT_SCORES))
        assert score > 5.0, (
            f"Competent chapter scored {score} — veto triggered, capped at 5.0"
        )

    def test_excellent_can_reach_threshold(self):
        """Excellent chapter must be ABLE to reach the 8.5 threshold."""
        score = calculate_weighted_score(dict(self.EXCELLENT_SCORES))
        assert score >= self.PASS_THRESHOLD, (
            f"Excellent chapter scored {score}, below pass threshold "
            f"{self.PASS_THRESHOLD} — threshold structurally unreachable"
        )

    def test_weights_sum_to_one(self):
        """Dimension weights must sum to 1.0 for correct averaging."""
        total = sum(DIMENSION_WEIGHTS.values())
        assert abs(total - 1.0) < 0.01, f"Weights sum to {total}, expected 1.0"

    def test_old_calibration_text_removed(self):
        """The old '6.5-7.5' and 'below 8.0' ceiling must be removed, and the
        superseded FIX-87 '7.5-8.0' anchor must also be gone (replaced by
        7.0-7.9 in FIX-124)."""
        import io
        content = io.open(
            "chapter_quality_analyzer.py", encoding="utf-8"
        ).read()
        assert "6.5-7.5" not in content, "Old calibration ceiling still in prompt"
        assert "分数应低于 8.0" not in content, "Old 'below 8.0' ceiling still in prompt"
        assert "7.5-8.0" not in content, (
            "FIX-87 '7.5-8.0' anchor superseded by FIX-124 '7.0-7.9'"
        )

    def test_new_calibration_text_present(self):
        """FIX-124: the prompt must anchor competent chapters at 7.0-7.9.

        Previous FIX-87 anchor was 7.5-8.0; production evidence (wxhyj run)
        showed the LLM ignored that and gave 8.5-9.8 to every chapter, so
        FIX-124 lowered the anchor to 7.0-7.9 to pull real scores into the
        discriminable range. The math (weighted-score thresholds) is
        unchanged, only the prompt text anchor moved.
        """
        import io
        content = io.open(
            "chapter_quality_analyzer.py", encoding="utf-8"
        ).read()
        assert "7.0-7.9" in content, "FIX-124 competent calibration missing"
        assert "8.0-8.9" in content, "Excellent range missing"
