# -*- coding: utf-8 -*-
"""Deterministic tests for the prose-tic detector (R21).

The LLM scorer under-reports countable crutch tics even at temp=0. This
detector makes 写作质量 honestly reflect tic density and feeds concrete
findings to the quality loop's rewrite. These tests verify counting, cap
logic, penalty calculation, and the hard cap.
"""
import pytest

from chapter_quality_analyzer import detect_prose_tics


CLEAN = (
    "秦昭野推开门。寒风灌入。\n"
    "他看清来人的脸，呼吸骤停。\n"
    "剑光一闪。然后消失了。\n"
    "三步外，尸体倒下。\n"
) * 3  # no tics -> no penalty


def test_clean_text_zero_penalty():
    result = detect_prose_tics(CLEAN)
    assert result["penalty"] == 0.0
    assert result["findings"] == []


def test_structural_rhetoric_not_penalized():
    """不是X是Y (emphatic negation) and 像X被Y (passive simile) are legitimate
    rhetorical structures, not crutch tics. They were removed from R21 because
    they fired at cap on ceiling-level drafts (wxhyj ch13 灰烬阁: 不是X是Y x32,
    像X被Y x10, all quality prose). A text using only these structures must
    incur ZERO prose-tic penalty; structural cliche is the LLM scorer's job."""
    text = ("不是恐惧，是更深的绝望。" * 10) + ("像一张被反复擦洗的老脸。" * 10)
    result = detect_prose_tics(text)
    assert result["penalty"] == 0.0, (
        "structural rhetoric must not be penalized: " + repr(result["details"])
    )
    assert "不是X是Y句式复读" not in result["details"]
    assert "像X被Y反喻陈词" not in result["details"]


def test_structural_rules_absent_from_registry():
    """Static guard: the over-broad structural rules must stay out of the
    registry so they cannot be silently re-added (they false-fire on good
    prose: ch13 灰烬阁 maxed the 1.5 cap)."""
    from chapter_quality_analyzer import PROSE_TIC_RULES
    names = [r[0] for r in PROSE_TIC_RULES]
    assert "不是X是Y句式复读" not in names
    assert "像X被Y反喻陈词" not in names


def test_tonggou_cap_at_2():
    # 4 瞳孔 hits — cap 2, 2 over, 0.15 each = 0.30
    text = "瞳孔收缩。瞳仁一缩。瞳孔放大。瞳孔骤缩。"
    result = detect_prose_tics(text)
    assert "瞳孔/瞳仁系反应套话" in result["details"]
    hits, over = result["details"]["瞳孔/瞳仁系反应套话"]
    assert hits == 4
    assert over == 2


def test_per_rule_max_penalty_respected():
    # 50 瞳孔 hits — way over cap, but max_penalty is 0.40
    text = "瞳孔。" * 50
    result = detect_prose_tics(text)
    # just this one rule active
    assert result["details"]["瞳孔/瞳仁系反应套话"][0] == 50
    # penalty for this rule capped at 0.40 (not 50-2=48 * 0.15=7.2)
    assert result["penalty"] <= 0.40


def test_total_penalty_hard_cap():
    # trigger every rule massively — total must not exceed 1.5
    text = (
        "不是A，是B。" * 30
        + "瞳孔。" * 20
        + "闷哼。" * 20
        + "识海。" * 20
        + "脊椎。" * 20
        + "还在烧。" * 20
        + "像石头被砸碎。" * 20
        + "嘴角勾起弧度。" * 20
        + "压迫感。" * 20
    )
    result = detect_prose_tics(text)
    assert result["penalty"] <= 1.5
    assert len(result["details"]) >= 7  # most rules triggered


def test_findings_include_human_readable_details():
    text = "瞳孔收缩。瞳孔放大。瞳孔骤缩。瞳仁一缩。"  # 4, over by 2
    result = detect_prose_tics(text)
    assert len(result["findings"]) >= 2  # header + detail
    assert any("瞳孔" in f for f in result["findings"])
    assert any("上限2" in f for f in result["findings"])


def test_within_cap_no_penalty():
    # exactly at cap (2 瞳孔) -> no penalty
    text = "瞳孔收缩。瞳孔放大。"
    result = detect_prose_tics(text)
    assert result["penalty"] == 0.0
    assert "瞳孔/瞳仁系反应套话" not in result["details"]
