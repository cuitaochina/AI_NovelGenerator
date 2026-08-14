# -*- coding: utf-8 -*-
"""Round-33: Word count guidance no longer suppresses chapter length.

Root cause: hard_cap == target made the LLM treat the target as a ceiling,
causing chronic 60-70% underproduction. Fix: target is a goal (80% floor,
130% ceiling), "宁少勿多" removed.
"""
import os


def _chapter_source():
    return open(
        os.path.join(os.path.dirname(__file__), "..", "..", "novel_generator", "chapter.py"),
        encoding="utf-8",
    ).read()


def test_no_underwrite_encouragement():
    """'宁少勿多' actively encourages underwriting — must be removed."""
    src = _chapter_source()
    assert "宁少勿多" not in src


def test_target_is_goal_not_ceiling():
    """Word count guide must frame target as a goal to reach."""
    src = _chapter_source()
    assert "目标导向" in src


def test_content_floor_exists():
    """80% floor prevents chronic underwriting."""
    src = _chapter_source()
    assert "内容地板" in src


def test_ceiling_is_130_percent():
    """Hard cap at 1.3x target (was 1.2x), giving headroom to reach target."""
    src = _chapter_source()
    assert "word_number * 1.3" in src


def test_old_120_ceiling_removed():
    """Old 1.2x ceiling in word count guide must be gone."""
    src = _chapter_source()
    # The old guide had int(word_number * 1.2) in BOTH modes.
    # After fix, only 1.3 should appear in the guide.
    assert "word_number * 1.2" not in src
