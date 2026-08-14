# -*- coding: utf-8 -*-
"""FIX-INTRO-MECH: mechanism-introduction scoring exemption.

The LLM scorer's 系统机制 rubric ("机制与剧情是否有化学反应？") structurally
penalizes chapters where the system is at an emergent/introductory stage —
which is every mechanism-declaring chapter in the first ~100 chapters of a
gradual-unlock novel. The mechanism hasn't developed deep plot chemistry yet
BY DESIGN.

Contract: _blueprint_is_mechanism_introduction must return True for chapters
whose blueprint declares a mechanism at an emergent stage (初鸣/首次/解锁/
第一阶段 etc.), and False for no-mechanism chapters and regular mechanism
chapters. The exemption text must be appended to the scorer prompt for these
chapters so 系统机制 is judged on "correct restrained introduction" not
"full plot chemistry".
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from chapter_quality_analyzer import (
    _blueprint_is_mechanism_introduction,
    _blueprint_is_no_mechanism,
    _MECHANISM_INTRODUCTION_SCORING_EXEMPTION,
)


# === Detection tests ===

def test_ch3_blueprint_detected_as_introduction():
    """ch3 declares 天书初鸣 mechanism at emergent stage → must be detected."""
    from pathlib import Path
    bp = Path(r"D:\AI_NovelGenerator\wxhyj\chapter_blueprints\chapter_3.txt").read_text(encoding="utf-8")
    assert _blueprint_is_mechanism_introduction(bp), (
        "ch3 blueprint declares 天书初鸣 mechanism with '确立' marker — "
        "must be detected as mechanism-introduction"
    )


def test_no_mechanism_chapter_not_detected_as_introduction():
    """ch6 is explicitly no-mechanism → must NOT be detected as introduction."""
    bp = (
        "系统机制变化：无新增机制（天书异象仅作为隐秘伏笔延续，未形成系统化面板）。\n"
        "其他内容。"
    )
    assert _blueprint_is_no_mechanism(bp), "sanity: ch6 IS no-mechanism"
    assert not _blueprint_is_mechanism_introduction(bp), (
        "no-mechanism chapter must not be detected as introduction"
    )


def test_regular_mechanism_chapter_not_detected():
    """A chapter using a fully-developed mechanism must NOT get the exemption."""
    bp = (
        "系统机制变化：天书命轨推演在实战中全面展开，主角熟练运用寻宝共鸣与破障感知的组合技，"
        "配合前世战斗经验，精准预判敌方三处灵力破绽并一击制胜。本章机制深度参与战斗决策。\n"
    )
    assert not _blueprint_is_mechanism_introduction(bp), (
        "A chapter with a fully-developed mechanism (no emergence markers) "
        "must not be detected as introduction"
    )


def test_intro_markers():
    """Each marker pattern that appears in real blueprints must trigger detection."""
    markers_and_samples = [
        ("初鸣", "系统机制变化：【天书·初鸣】——主角通过特定媒介可窥探命轨。"),
        ("首次", "系统机制变化：天书残页首次出现物理级微颤反应。"),
        ("解锁", "系统机制变化：天书残页激活，解锁命轨推演的基础感知能力。"),
        ("第一阶段", "系统机制变化：金手指正式激活第一阶段微光洞察。"),
        ("建立伏笔", "系统机制变化：本章不正式开启，仅通过残片反应建立伏笔。"),
        ("功能上限", "系统机制变化：寻宝共鸣功能上限锁定为信息辅助。"),
    ]
    for label, sample in markers_and_samples:
        assert _blueprint_is_mechanism_introduction(sample), (
            f"marker '{label}' should trigger introduction detection: {sample}"
        )


def test_exemption_text_exists_and_is_substantial():
    """The exemption constant must exist and contain the key rubric guidance."""
    assert _MECHANISM_INTRODUCTION_SCORING_EXEMPTION, "exemption text is empty"
    assert "8.0-9.0" in _MECHANISM_INTRODUCTION_SCORING_EXEMPTION, (
        "exemption must specify the compliant score range"
    )
    assert "不得因为" in _MECHANISM_INTRODUCTION_SCORING_EXEMPTION, (
        "exemption must tell the scorer what NOT to penalize"
    )


if __name__ == "__main__":
    test_ch3_blueprint_detected_as_introduction()
    test_no_mechanism_chapter_not_detected_as_introduction()
    test_regular_mechanism_chapter_not_detected()
    test_intro_markers()
    test_exemption_text_exists_and_is_substantial()
    print("PASS: FIX-INTRO-MECH all detection + exemption tests")