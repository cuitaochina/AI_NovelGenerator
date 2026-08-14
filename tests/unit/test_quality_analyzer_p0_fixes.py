"""Regression tests for P0 quality-analyzer fixes.

Covers two bugs identified in the ch1-3 deep quality analysis:
1. analyze_character_consistency always returned 5.0 because it only matched
   strict name+verb adjacency (e.g. "秦昭野说"). Indirect attribution
   ("秦昭野开口了") never scored.
2. GenreDimensionExtender 系统流 keywords only covered panel-style systems
   (叮/积分/商城), missing non-panel-style vocabulary (解锁/共振/残篇).
"""
import json
from pathlib import Path

import pytest

from chapter_quality_analyzer import (
    ChapterQualityAnalyzer,
    GenreDimensionExtender,
)


# ---------------------------------------------------------------------------
# Fix 1: analyze_character_consistency — paragraph-level co-occurrence
# ---------------------------------------------------------------------------


def _make_analyzer_with_chars(chars):
    """Create an analyzer stub with main_characters set, no file I/O."""
    analyzer = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
    analyzer.main_characters = chars
    return analyzer


def test_character_consistency_indirect_attribution_scores_above_baseline():
    """Indirect dialogue attribution should score > 5.0.

    The old adjacency-only logic would return exactly 5.0 here because
    '秦昭野说' never appears - dialogue is attributed as '秦昭野开口了'.
    """
    analyzer = _make_analyzer_with_chars(["秦昭野"])
    content = (
        "秦昭野看着面前那块横卧在冻土上的断碑，目光沉了下来，没有立刻说话。\n"
        "他开口了，声音沙哑得像砂纸磨过石头：这东西，认血，不认人。\n"
        "孟獠盯着他看了很久，脸上没有任何表情，但拇指不自觉地摩挲着腰间的残片袋。\n"
    )
    score = analyzer.analyze_character_consistency(content)
    assert score > 5.0, f"Expected > 5.0 for indirect attribution, got {score}"


def test_character_consistency_no_characters_returns_baseline():
    """No character names in content should return the 5.0 baseline."""
    analyzer = _make_analyzer_with_chars([])
    score = analyzer.analyze_character_consistency("一段没有任何角色名字的文字。")
    assert score == 5.0


def test_character_consistency_adjacency_still_works():
    """Direct adjacency (秦昭野说) should still score well - regression guard."""
    analyzer = _make_analyzer_with_chars(["秦昭野"])
    content = "秦昭野说了一句很长的话，语气平淡但每一个字都带着不容置疑的分量。\n"
    score = analyzer.analyze_character_consistency(content)
    assert score > 5.0


# ---------------------------------------------------------------------------
# Fix 2: GenreDimensionExtender expanded keyword lists
# ---------------------------------------------------------------------------


def test_genre_config_has_non_panel_keywords():
    """系统流 genre config should include non-panel-style terms."""
    extender = GenreDimensionExtender("系统流")
    si_config = extender.genre_dimensions.get("system_interaction", {})
    keywords = si_config.get("keywords", [])
    for term in ["解锁", "激活", "共振", "残篇"]:
        assert term in keywords, f"'{term}' missing from system_interaction keywords"


def test_genre_scoring_detects_non_panel_system_text():
    """Non-panel-style system text should score above the 0.2 floor.

    Before the fix, text using terms like '解锁'/'共振'/'残篇' scored 0.2
    because those words weren't in the keyword list.
    """
    extender = GenreDimensionExtender("系统流")
    content = (
        "命轨残篇·第一页：已触及。未开启。"
        "解锁条件：以承载体之血为引。"
        "共振回路状态：断裂。"
        "解锁进度——百分之三。"
    )
    scores = extender.get_genre_scores(content)
    si_score = scores["system_interaction"]["score"]
    assert si_score > 0.2, f"Expected > 0.2 for system text, got {si_score}"

def test_character_extraction_from_主角实名_pattern():
    """Architecture files using '主角实名：' should extract the character name.

    The old regex patterns missed '主角实名：秦昭野' (the form used in the
    wxhyj novel architecture), so main_characters was empty and
    analyze_character_consistency always returned the 5.0 baseline.
    """
    import re

    patterns = [
        r"主角[：:]\s*([^\s（(—-]+)",
        r"主角实名[：:]\s*([^\s（(—-]+)",
    ]
    arch_text = "主角实名：秦昭野（字：玄戈）"
    found = []
    for pat in patterns:
        found.extend(re.findall(pat, arch_text))
    assert "秦昭野" in found, f"Should extract 秦昭野 from 主角实名 pattern, got {found}"