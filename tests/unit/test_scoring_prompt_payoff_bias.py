# -*- coding: utf-8 -*-
"""Regression: 评分 prompt 维度定义纠偏（2026-07-25）。

背景：LLM 评分 prompt 的维度定义存在偏差，导致文笔好但节奏慢、爽感低的章节
拿高分（实测"写作质量"维度均分 8.67，最高）。根因有二：
1. "写作质量"的"信息密度"被静态描写细腻度满足，而非叙事推进密度。
2. "情感张力"只看困境+结尾钩子，没覆盖网文核心的爽点/读者回报密度。
3. 强制扣分项没有"全程无读者回报"这一项。

本测试固化纠偏后的关键短语，防止回退。
"""
from __future__ import annotations

from chapter_quality_analyzer import LLMSemanticScorer


def test_writing_quality_definition_distinguishes_density_types() -> None:
    """写作质量必须明确区分叙事推进密度 vs 静态细节堆砌密度。"""
    for prompt in (LLMSemanticScorer.SCORING_PROMPT, LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT):
        assert "叙事推进密度" in prompt
        assert "静态细节的堆砌密度" in prompt
        assert "按水文处理" in prompt


def test_emotional_tension_definition_requires_reader_payoff() -> None:
    """情感张力必须判定读者回报/爽点，不止困境和钩子。"""
    for prompt in (LLMSemanticScorer.SCORING_PROMPT, LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT):
        assert "读者回报" in prompt
        assert "全程无回报" in prompt
        assert "局部胜利" in prompt


def test_mandatory_deduction_includes_no_payoff_chapters() -> None:
    """强制扣分项必须包含"全程无读者回报"。"""
    for prompt in (LLMSemanticScorer.SCORING_PROMPT, LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT):
        assert "全程无读者回报" in prompt
        assert "-1.0" in prompt
