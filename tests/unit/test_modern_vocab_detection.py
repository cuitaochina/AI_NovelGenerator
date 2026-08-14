# -*- coding: utf-8 -*-
"""FIX-59: modern vocabulary detection for Chinese cultivation/historical novels.

The NARRATIVE_PURITY_INSTRUCTION covers programming/HUD/cyberpunk terms but
misses modern science, sports, and tactical vocabulary that the critic flags
across ALL chapters (核心爆发力, 附着机制, 排列密码, 感知精度, 概率, 变量).
This test verifies the detector catches these.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import detect_modern_vocabulary


def test_sports_terms_detected():
    body = "第1章 测试\n\n他利用核心爆发力瞬间爆开。" * 50 + "填充文字内容。" * 200
    result = detect_modern_vocabulary(body)
    assert "核心爆发力" in result or "爆发力" in result, f"Expected sports term detection, got {result}"


def test_science_compounds_detected():
    body = "第1章 测试\n\n附着机制和排列密码被感知精度系统读取。" * 50 + "填充文字内容。" * 200
    result = detect_modern_vocabulary(body)
    found_words = set()
    for w in result:
        found_words.add(w)
    assert any(w in found_words for w in ["附着机制", "排列密码", "感知精度"]), (
        f"Expected science compound detection, got {result}"
    )


def test_normal_classical_prose_not_flagged():
    body = "第1章 测试\n\n他运起灵力，经脉中真气流转如江河。" * 200
    result = detect_modern_vocabulary(body)
    assert len(result) == 0, f"Classical prose should not be flagged, got {result}"
