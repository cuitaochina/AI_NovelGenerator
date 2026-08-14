# -*- coding: utf-8 -*-
"""FIX-93: continuity context must include the protagonist's full state and
characters mentioned in the current chapter, not just the first 4000 chars.

Root cause: _build_continuity_context truncated character_state.txt to 4000
chars (12.4% of a typical multi-chapter novel). This hid the protagonist's
abilities, relationships, items, and ALL secondary characters from the LLM
during rewrites, causing it to introduce NEW inconsistencies while fixing
flagged ones.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


SAMPLE_STATE = """秦昭野
基础信息
- 身份：边荒寒门子弟
能力与限制
- 残石能力：看见命运缝线
- 每次改命抹去自身记忆

孟獠
基础信息
- 身份：孟阀旁支管事
- 战斗能力：筑基后期

承第
基础信息
- 身份：寒塬分档阁守阁人
- 关键能力：碑刻辨识
"""


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai",
        "api_key": "sk",
        "base_url": "x",
        "model_name": "m",
        "temperature": 0.7,
        "max_tokens": 4000,
        "timeout": 60,
        "default_quality_threshold": 8.5,
        "max_iterations": 2,
        "quality_policy": {
            "consistency_hard_gate": False,
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
            "force_critic_logging_each_iteration": False,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    return ctrl


def test_protagonist_always_included():
    """The first character block (protagonist) must always be fully included."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    result = ctrl._extract_relevant_char_state(SAMPLE_STATE)
    assert "秦昭野" in result
    assert "残石能力" in result
    assert "改命抹去自身记忆" in result


def test_mentioned_character_included():
    """Characters mentioned in the current chapter content must be included."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    ctrl._current_rewrite_content = "承第看着秦昭野离去，心中暗叹。"
    result = ctrl._extract_relevant_char_state(SAMPLE_STATE)
    assert "承第" in result
    assert "碑刻辨识" in result


def test_unmentioned_character_excluded_when_budget_tight():
    """Characters NOT mentioned in the current chapter should be excluded
    when the budget is tight."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    ctrl._current_rewrite_content = "秦昭野独自修行。"
    # Use a tiny budget to force exclusion
    result = ctrl._extract_relevant_char_state(SAMPLE_STATE, max_chars=80)
    assert "秦昭野" in result
    assert "孟獠" not in result
    assert "承第" not in result


def test_all_included_when_budget_allows():
    """When budget allows, all characters should be included."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    ctrl._current_rewrite_content = "秦昭野独自修行。"
    result = ctrl._extract_relevant_char_state(SAMPLE_STATE, max_chars=500)
    assert "秦昭野" in result
    assert "孟獠" in result
    assert "承第" in result
