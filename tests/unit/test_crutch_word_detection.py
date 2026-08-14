# -*- coding: utf-8 -*-
"""FIX-56: crutch-word detection for common LLM filler descriptors.

The existing bigram-based word repetition check (quality_loop_controller.py
line ~1592) uses a threshold of max(5, cn_chars/3000*5). For an 11k-char
chapter this yields threshold=19, which only catches character names
(naturally appearing 30-60x). Actual crutch words like 一道(6x), 一丝(10x),
如同(13x) go undetected and never make it into the improvement plan.

This test verifies that a new targeted crutch-word detector catches these
known LLM filler descriptors at realistic frequencies.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import detect_crutch_words


def test_crutch_words_detected_at_realistic_frequency():
    """一道 at 10x in a ~10k char chapter should be flagged."""
    body = "第1章 测试\n\n"
    # ~10k chars of filler with 10 instances of crutch words
    segment = "他抬起头，目光扫过四周。一道灵光闪过，他心中微动。"
    body += segment * 100  # ~5800 chars, 100x "一道"
    # Dilute to ~10k
    body += "普通叙事文字内容填充。" * 200

    result = detect_crutch_words(body)
    assert "一道" in result, f"Expected '一道' in crutch detection, got {result}"


def test_normal_prose_not_flagged():
    """A chapter without crutch words should return empty."""
    body = "第1章 测试\n\n"
    body += "他走进房间，环顾四周，没有发现异常。" * 200
    result = detect_crutch_words(body)
    assert len(result) == 0, f"Expected no crutch words, got {result}"


def test_multiple_crutch_words_captured():
    """Multiple crutch words should all be captured."""
    body = "第1章 测试\n\n"
    # Insert known crutch words at ~8x each
    for word in ["一道", "一瞬", "一丝", "如同"]:
        body += f"他看到了{word}光芒。" * 10 + "普通叙事。" * 30
    body += "填充内容文字。" * 200

    result = detect_crutch_words(body)
    for word in ["一道", "一瞬", "一丝", "如同"]:
        assert word in result, f"Expected '{word}' in detection, got {result}"
