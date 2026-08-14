# -*- coding: utf-8 -*-
"""Tests for _ACTION_DENSITY pacing constraint in chapter prompts.

The harsh critic (reader avatar) identified action-scene pacing as a
recurring quality issue: DeepSeek reasoning models decompose single
actions into sequential micro-movements ("first finger, then second
finger, then third finger") numbered by breath/beat ("第一息/第二息/第三息"),
dragging the pacing. These tests verify the prompt-level constraint that
prevents this failure mode is present in the next-chapter assembly.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from prompts.chapter_prompts import _build_next_chapter_prompt, _build_first_chapter_prompt


def test_action_density_in_next_chapter_prompt():
    """_ACTION_DENSITY rules must be in the next-chapter assembled prompt."""
    prompt = _build_next_chapter_prompt()
    assert "动作密度与节奏约束" in prompt


def test_micro_movement_decomposition_rule_present():
    """Rule 1: ban sequential finger-by-finger micro-movement decomposition."""
    prompt = _build_next_chapter_prompt()
    assert "逐指" in prompt or "微动作" in prompt


def test_numbered_beat_rule_present():
    """Rule 2: numbered sequential beats (第一息/第二息) flagged as padding."""
    prompt = _build_next_chapter_prompt()
    assert "逐息" in prompt or "逐招" in prompt


def test_convergence_rule_present():
    """Rule 5: action must converge to a result, not drag indefinitely."""
    prompt = _build_next_chapter_prompt()
    assert "收敛" in prompt


def test_action_density_not_in_first_chapter():
    """First chapter uses _FIRST_CHAPTER_PACING instead of _ACTION_DENSITY."""
    prompt = _build_first_chapter_prompt()
    assert "动作密度与节奏约束" not in prompt


def test_prompt_assembly_no_duplicates():
    """The pacing header should appear exactly once (no accidental double-injection)."""
    prompt = _build_next_chapter_prompt()
    assert prompt.count("动作密度与节奏约束") == 1
