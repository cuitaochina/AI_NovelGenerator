# -*- coding: utf-8 -*-
"""Round-19b regression: CONSISTENCY_PROMPT must include a front-loading
(信息透支) check dimension, and a leak report framed per the prompt must be
caught by has_obvious_conflict so it feeds the rewrite loop.

Evidence: end-to-end A/B via real GLM reviewer — a chapter that fully explains
执笔者 mechanism (vol33 content) was flagged as 信息透支 conflict with an
actionable fix suggestion, while a mystery-preserving chapter returned
"无明显冲突".
"""
import pytest

from novel_generator.consistency_review import (
    CONSISTENCY_PROMPT,
    extract_conflict_items,
    has_obvious_conflict,
)


@pytest.mark.unit
def test_prompt_has_front_loading_dimension():
    # The prompt must instruct the reviewer to check for info overdraft.
    assert "信息透支" in CONSISTENCY_PROMPT
    assert "设定硬伤" in CONSISTENCY_PROMPT
    # Must name the reserved endgame categories so the reviewer knows what to gate.
    assert "执笔者" in CONSISTENCY_PROMPT
    assert "天书源海" in CONSISTENCY_PROMPT
    assert "命轨税" in CONSISTENCY_PROMPT


@pytest.mark.unit
def test_prompt_placeholders_intact():
    # All 5 format() placeholders must appear exactly once each, or check_consistency breaks.
    for ph in ["{novel_setting}", "{character_state}", "{global_summary}",
               "{plot_arcs}", "{chapter_text}"]:
        assert CONSISTENCY_PROMPT.count(ph) == 1, f"placeholder {ph} count off"
    # And it must render without error.
    CONSISTENCY_PROMPT.format(
        novel_setting="x", character_state="x", global_summary="x",
        plot_arcs="x", chapter_text="x",
    )


@pytest.mark.unit
def test_leak_report_caught_as_conflict():
    # A front-loading report framed per the prompt (信息透支 + 原文证据)
    # must be caught by has_obvious_conflict and yield a conflict item, so it
    # feeds the hard-gate / rewrite loop in quality_loop_controller.
    leak_review = (
        "一、设定冲突：无明显冲突。\n\n"
        "二、信息透支：发现一处设定硬伤。\n"
        "问题1：信息透支（预留卷33）。本章完整解释了执笔者的机制——"
        "原文写道“执笔者非人非仙，替天道润色命数”。\n"
        "原因：架构将执笔者机制预留至卷33揭面，本章属卷1，提前完整解释。\n"
        "建议修复：改为残缺暗示，删除机制解释。\n"
    )
    assert has_obvious_conflict(leak_review), "front-loading leak not caught"
    items = extract_conflict_items(leak_review, limit=3)
    assert len(items) >= 1


@pytest.mark.unit
def test_clean_chapter_not_false_positive():
    # A clean review (no leak, no conflict) must NOT be flagged.
    clean_review = "无明显冲突。本章未发现设定冲突或信息透支。"
    assert not has_obvious_conflict(clean_review)
