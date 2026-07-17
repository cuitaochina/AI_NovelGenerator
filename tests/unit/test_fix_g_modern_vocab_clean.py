# -*- coding: utf-8 -*-
"""Targeted unit test for FIX-G: clean_modern_vocabulary + detect_modern_vocabulary coverage."""
import sys, os
sys.path.insert(0, os.getcwd())
from novel_generator.quality_loop_controller import (
    detect_modern_vocabulary, clean_modern_vocabulary,
)

def test_clean_removes_unambiguous_terms():
    text = "他观察到一个物理现象，背后的信息屏障让他无法推演逻辑链。信号微弱，变量太多。"
    cleaned, replaced = clean_modern_vocabulary(text)
    assert replaced, "expected replacements"
    for w in ["物理现象","信息屏障","逻辑链","信号","变量"]:
        assert w not in cleaned, f"{w} still in cleaned: {cleaned}"
    assert "天地异象" in cleaned and "障眼法" in cleaned
    print("test_clean_removes_unambiguous_terms PASS")

def test_clean_preserves_legitimate_system_word():
    # 系统 (the protagonist's golden finger) must NOT be replaced
    text = "天书系统启动了。"
    cleaned, replaced = clean_modern_vocabulary(text)
    assert "系统" in cleaned, "system word must be preserved"
    assert "系统" not in replaced
    print("test_clean_preserves_legitimate_system_word PASS")

def test_detect_flags_new_compounds():
    text = "这是物理现象，产生了共振"  # 物理现象 always-flag, 共振 warn-only (1<3)
    detected = detect_modern_vocabulary(text)
    assert "物理现象" in detected, "物理现象 must be detected (always-flag)"
    # 共振 is warn-only at <3, should not appear here
    assert "共振" not in detected, "共振 should not flag below threshold"
    print("test_detect_flags_new_compounds PASS")

def test_idempotent():
    text = "物理现象 物理现象"
    cleaned, _ = clean_modern_vocabulary(text)
    cleaned2, replaced2 = clean_modern_vocabulary(cleaned)
    assert replaced2 == {}, "second clean should find nothing"
    print("test_idempotent PASS")

def test_critic_flagged_terms_cleaned():
    # Terms the critic explicitly flagged in ch24 dialogue
    text = "地质勘录记载了骨骼密度与光学特征，软组织有化学残留。"
    detected = detect_modern_vocabulary(text)
    assert "地质勘录" in detected
    cleaned, replaced = clean_modern_vocabulary(text)
    assert "地质" not in cleaned
    assert "软组织" not in cleaned
    assert "骨骼密度" not in cleaned
    assert "光学特征" not in cleaned
    print("test_critic_flagged_terms_cleaned PASS")


if __name__ == "__main__":
    test_clean_removes_unambiguous_terms()
    test_clean_preserves_legitimate_system_word()
    test_detect_flags_new_compounds()
    test_idempotent()
    test_critic_flagged_terms_cleaned()
    print("\nALL FIX-G TESTS PASS")
