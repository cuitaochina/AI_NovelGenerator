"""Regression test: cross-chapter short-phrase repetition detector.

The paragraph-level semantic_dedup validator filters paragraphs shorter than
50 chars, so short "talking-head" beats slip through undetected.
check_phrase_repetition closes this gap by detecting short complete sentences
that recur verbatim across multiple chapters.

FIX-A: added check_phrase_repetition to semantic_dedup_validator.py and wired
it into the quality loop as a WARNING-level feedback signal.
"""

from __future__ import annotations

import pytest

from novel_generator.validators.semantic_dedup_validator import (
    check_phrase_repetition,
)

pytestmark = pytest.mark.unit


def test_no_repetition_returns_empty():
    current = "这是完全独特的文字内容没有任何重复的描述。" * 5
    prev = ["另一段完全不同的文字出现在这里的描述。" * 5]
    result = check_phrase_repetition(current, prev, min_repeats=3)
    assert result["passed"] is True
    assert result["violations"] == []


def test_detects_cross_chapter_micro_expression():
    beat = "他没有立刻回答。"
    current = "场景描写。" + beat + "后续剧情继续展开。" * 3
    prev = [
        "第一章内容。" + beat + "其他描述。" * 2,
        "第二章内容。" + beat + "更多描述。" * 2,
        "第三章内容。" + beat + "额外描述。" * 2,
    ]
    result = check_phrase_repetition(current, prev, min_repeats=3)
    assert result["passed"] is False
    phrases = [v["phrase"] for v in result["violations"]]
    assert any("没有立刻回答" in p for p in phrases), "expected beat in " + str(phrases)


def test_filters_structural_dialogue_tags():
    tag = "秦昭野说。"
    current = ("你好。" + tag) * 3
    prev = [
        ("早上好。" + tag) * 2,
        ("再见。" + tag) * 2,
    ]
    result = check_phrase_repetition(current, prev, min_repeats=3)
    phrases = [v["phrase"] for v in result["violations"]]
    assert not any("说。" in p for p in phrases), "dialogue tag should be filtered: " + str(phrases)


def test_min_repeats_threshold():
    beat = "他深吸了一口气。"
    current = "场景。" + beat + "后续。"
    prev = ["第一章。" + beat + "内容。"]
    result = check_phrase_repetition(current, prev, min_repeats=3)
    assert result["passed"] is True


def test_empty_inputs_safe():
    assert check_phrase_repetition("", ["prev text"], min_repeats=2)["passed"] is True
    assert check_phrase_repetition("current text", [], min_repeats=2)["passed"] is True
    assert check_phrase_repetition("current text", None, min_repeats=2)["passed"] is True


def test_violations_sorted_by_frequency():
    common = "最常见的重复短语出现在这里。"
    rare = "较少见的重复短语出现在这里。"
    current = common + rare
    prev_common = [common for _ in range(6)]
    prev_rare = [rare for _ in range(2)]
    result = check_phrase_repetition(current, prev_common + prev_rare, min_repeats=3)
    if result["violations"]:
        counts = [v["chapter_count"] for v in result["violations"]]
        assert counts == sorted(counts, reverse=True)
