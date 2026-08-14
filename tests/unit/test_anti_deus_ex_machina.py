# -*- coding: utf-8 -*-
"""Tests for Round-31 anti-deus-ex-machina constraint.

The harsh critic flagged 机械降神 (deus ex machina) as a recurring
structural flaw (5.2% of complaints, concentrated in ch94): when the
protagonist is cornered, resolution comes from a previously-unestablished
character/ability ("刚好路过、刚好救下、刚好认识") rather than already-laid
groundwork. These tests verify the anti-DEM constraint is wired into the
next-chapter assembly.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from prompts.chapter_prompts import _build_next_chapter_prompt, _build_first_chapter_prompt


def test_anti_dem_in_next_chapter_prompt():
    """_ANTI_DEUS_EX_MACHINA must be in the next-chapter assembled prompt."""
    prompt = _build_next_chapter_prompt()
    assert "因果闭环约束" in prompt


def test_foreshadow_principle_present():
    """Rule 1: resolution elements must be foreshadowed beforehand."""
    prompt = _build_next_chapter_prompt()
    assert "前置原则" in prompt or "已建立" in prompt


def test_external_help_motivation_rule_present():
    """Rule 2: external help must have motivation + cost, not unconditional."""
    prompt = _build_next_chapter_prompt()
    assert "动机" in prompt and "代价" in prompt


def test_coincidence_triple_ban_present():
    """Rule 3: ban "刚好路过、刚好救下、刚好认识" coincidence stacking."""
    prompt = _build_next_chapter_prompt()
    assert "刚好" in prompt


def test_cost_over_rescue_rule_present():
    """Rule 4: when cornered, prefer paying a cost over waiting for rescue."""
    prompt = _build_next_chapter_prompt()
    assert "走投无路" in prompt


def test_anti_dem_not_in_first_chapter():
    """First chapter doesn't carry the next-chapter anti-DEM constraint."""
    prompt = _build_first_chapter_prompt()
    assert "因果闭环约束" not in prompt


def test_prompt_assembly_no_duplicate_injection():
    """Module header should appear exactly once."""
    prompt = _build_next_chapter_prompt()
    assert prompt.count("因果闭环约束") == 1
