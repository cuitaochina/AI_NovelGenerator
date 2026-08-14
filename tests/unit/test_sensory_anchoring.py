# -*- coding: utf-8 -*-
"""Tests for Round-30 sensory-anchoring + cliché-simile-ban constraints.

The harsh critic identified 设定溢出 (setting overflow) as the #1 complaint
(32.8% of 582 critic mentions across 41 files): abstract system nouns
(法则/机制/命运视界) sounding like game-code, breaking xianxia immersion.
Unlike Round-22 (word blocklist, reverted for false positives on legit
setting nouns), this is a craft directive: don't ban the nouns, change HOW
they're expressed — sensory-first, explanation-banned.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from prompts.chapter_prompts import _build_next_chapter_prompt, _build_first_chapter_prompt


def test_sensory_anchoring_in_next_chapter_prompt():
    """_SENSORY_ANCHORING rules must be in the next-chapter assembled prompt."""
    prompt = _build_next_chapter_prompt()
    assert "感官锚定" in prompt


def test_sensory_first_rule_present():
    """Core principle: 感官优先、名词殿后 (sensory-first, noun-last)."""
    prompt = _build_next_chapter_prompt()
    assert "先感后名" in prompt


def test_code_voice_ban_present():
    """Ban code-voice / manual-style explanation of metaphysical concepts."""
    prompt = _build_next_chapter_prompt()
    assert "机制" in prompt or "说明书" in prompt


def test_modern_jargon_rule_present():
    """Modern terms (代价/止损/阈值) must be classicalized, not used raw."""
    prompt = _build_next_chapter_prompt()
    assert "代价支付" in prompt or "古典化" in prompt


def test_concrete_imagery_guidance_present():
    """Abstract concepts carried by concrete imagery (红线/眼睛/账本)."""
    prompt = _build_next_chapter_prompt()
    assert "红线" in prompt or "具象意象" in prompt


def test_cliche_simile_ban_in_next_chapter_prompt():
    """_CLICHE_SIMILE_BAN must be in the next-chapter assembled prompt."""
    prompt = _build_next_chapter_prompt()
    assert "比喻与意象" in prompt


def test_overused_simile_examples_banned():
    """Specific overused similes (如山岳般) must be explicitly banned."""
    prompt = _build_next_chapter_prompt()
    assert "如山岳般" in prompt


def test_sensory_anchoring_not_in_first_chapter():
    """First chapter doesn't carry next-chapter sensory anchoring."""
    prompt = _build_first_chapter_prompt()
    assert "感官锚定" not in prompt


def test_prompt_assembly_no_duplicate_injection():
    """Each module header should appear exactly once (no double-injection)."""
    prompt = _build_next_chapter_prompt()
    assert prompt.count("感官锚定") == 1
    assert prompt.count("比喻与意象") == 1
