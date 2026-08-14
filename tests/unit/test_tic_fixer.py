# -*- coding: utf-8 -*-
"""回归测试：确定性 tic 修复器。"""
from novel_generator.tic_fixer import (
    apply_deterministic_tic_fix,
    is_short_standalone,
    merge_short_para_runs,
)

_LONG = "这是一段足够长的正常段落描述，用来把测试文本撑过五十个字符的长度门槛，确保确定性修复逻辑能够被正常触发执行。"


def test_consecutive_short_paras_merged():
    text = "他睁眼。\n\n废脉。\n\n残片。\n\n" + _LONG
    fixed, stats = merge_short_para_runs(text)
    assert stats["before"] == 3
    assert stats["after"] == 0
    assert "他睁眼。 废脉。 残片。" in fixed
    assert _LONG in fixed


def test_single_short_para_preserved():
    text = _LONG + "\n\n他睁眼。\n\n" + _LONG
    fixed, stats = merge_short_para_runs(text)
    assert stats["before"] == 1
    assert stats["after"] == 1
    assert fixed == text


def test_apply_deterministic_skips_clean_content():
    text = _LONG + "\n\n" + _LONG + "\n\n" + _LONG
    assert apply_deterministic_tic_fix(text) == text


def test_apply_deterministic_fixes_dirty_content():
    text = "他睁眼。\n\n废脉。\n\n残片。\n\n孟獠。\n\n" + _LONG
    result = apply_deterministic_tic_fix(text)
    assert result != text
    assert "他睁眼。 废脉。" in result


def test_is_short_standalone():
    assert is_short_standalone("他睁眼。")
    assert is_short_standalone("废脉。")
    assert is_short_standalone("“醒了？”")
    assert not is_short_standalone("这是一段较长的段落描述。")
    assert not is_short_standalone("他睁开眼，看到岩壁。")


def test_empty_and_tiny_input():
    assert apply_deterministic_tic_fix("") == ""
    assert apply_deterministic_tic_fix("短") == "短"
    assert apply_deterministic_tic_fix(None) is None
