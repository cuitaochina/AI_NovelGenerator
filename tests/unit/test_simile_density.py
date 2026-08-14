# -*- coding: utf-8 -*-
"""FIX 99: simile density checker tests."""
import sys
sys.path.insert(0, ".")
from novel_generator.density_checker import DensityChecker


def test_count_similes_basic():
    assert DensityChecker._count_similes("像") == 1
    assert DensityChecker._count_similes("abc") == 0
    assert DensityChecker._count_similes("") == 0


def test_simile_budget_pass():
    """Chapter under budget (2/1000) should not flag."""
    text = "一" * 5000 + "像" * 8  # 1.6/1000
    dc = DensityChecker()
    r = dc.analyze(text)
    assert "明喻过密" not in r.get("details", {})
    assert "明喻偏多" not in r.get("details", {})


def test_simile_budget_warning():
    """Chapter at 4/1000 should flag as warning (3-5 range)."""
    text = "一" * 2000 + "像" * 8  # 4/1000
    dc = DensityChecker()
    r = dc.analyze(text)
    assert "明喻偏多" in r.get("details", {})


def test_simile_budget_extreme():
    """Chapter at 7/1000 should heavily penalize score."""
    text = "一" * 1000 + "像" * 8  # 8/1000
    dc = DensityChecker()
    r = dc.analyze(text)
    assert r["density_score"] <= 8.0  # penalized by 2.0


def test_ch2_simile_caught():
    """Real chapter 2 (94 similes) must be flagged."""
    import os
    path = "wxhyj/chapters/chapter_2.txt"
    if not os.path.exists(path):
        return
    t = open(path, encoding="utf-8").read()
    dc = DensityChecker()
    r = dc.analyze(t)
    assert "明喻过密" in r.get("details", {})
    feedback = r["details"]["明喻过密"][0]
    assert "删除" in feedback  # actionable


def test_ch3_simile_not_flagged():
    """Real chapter 3 (22 similes, 1.6/1000) should pass."""
    import os
    path = "wxhyj/chapters/chapter_3.txt"
    if not os.path.exists(path):
        return
    t = open(path, encoding="utf-8").read()
    dc = DensityChecker()
    r = dc.analyze(t)
    assert "明喻过密" not in r.get("details", {})
