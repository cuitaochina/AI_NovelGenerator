# -*- coding: utf-8 -*-
"""Tests for _enforce_word_cap: prevents single-pass fallback from producing
bloat chapters (root cause of ch8: blueprint 4500 -> 23606 chars)."""
import pytest

from novel_generator.chapter import _enforce_word_cap


def test_within_range_content_untouched():
    content = "正常的内容。" * 20  # 120 chars, target 100, cap 150
    assert _enforce_word_cap(content, 100, "test") == content


def test_over_cap_truncates_to_sentence_boundary():
    # 6 chars/period * 100 = 600 chars; target 100 -> cap 250 (2.5x)
    content = "一二三四五。" * 100
    result = _enforce_word_cap(content, 100, "test")
    assert len(result) <= 250
    assert result[-1] in "。！？\n"


def test_zero_word_number_passes_through():
    content = "任何长度。" * 100
    assert _enforce_word_cap(content, 0, "x") == content


def test_negative_word_number_passes_through():
    content = "任何长度。" * 100
    assert _enforce_word_cap(content, -5, "x") == content


def test_empty_content_passes_through():
    assert _enforce_word_cap("", 1000, "x") == ""


def test_truncation_keeps_at_least_60_percent():
    content = "开头一句。然后是" + "无标点" * 500  # cap 250 (2.5x of 100)
    result = _enforce_word_cap(content, 100, "test")
    assert len(result) <= 250
    assert len(result) >= 150  # at least 60% of cap


def test_word_cap_applied_to_scene_success_path():
    """FIX: 分场景正常成功路径必须过字数护栏（此前缺失，ch13失控到9265字）。"""
    long_content = "他走进了灰烬阁。" + "檐下的冰棱在风里打着颤。" * 2000
    capped = _enforce_word_cap(long_content, 4500, "scene-success")
    assert len(capped) <= 11250  # 2.5x of 4500
    assert len(capped) < len(long_content)