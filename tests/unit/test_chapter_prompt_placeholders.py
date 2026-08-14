# -*- coding: utf-8 -*-
"""Regression: chapter draft prompts must .format() without KeyError after edits.

松绑（_EPIC_QUALITY_RULES / _AI_BLACKLIST）与新增 _STYLE_EXEMPLARS 都是对模板
正文的改动。模板通过 build_chapter_prompt 的 .format(**kwargs) 注入大量占位符；
任何占位符被误删或新增未声明的 {literal} 都会让生成流程运行时 KeyError。
本测试用一个全占位符填充的 dict 跑通 first / next 两个模板的格式化。
"""
from __future__ import annotations

import re

from prompts.chapter_prompts import (
    _EPIC_QUALITY_RULES,
    first_chapter_draft_prompt,
    next_chapter_draft_prompt,
)

# first chapter 模板的所有命名占位符（来自 chapter.py build_chapter_prompt 调用现场）。
_PLACEHOLDERS_FIRST = {
    "protagonist_name", "system_name", "core_abilities", "protagonist_identity",
    "novel_setting", "word_number", "word_count_guide", "user_guidance",
    "TWO_TRACK_NARRATIVE_RULE", "cot_instructions", "subtext_guide",
    "literary_style_guide",
    "novel_number", "chapter_title", "chapter_role", "chapter_purpose",
    "suspense_level", "foreshadowing", "plot_twist_level", "chapter_summary",
    "characters_involved", "key_items", "scene_location", "time_constraint",
}

_PLACEHOLDERS_NEXT = _PLACEHOLDERS_FIRST | {"cultural_depth_guide"}


def _placeholders(template: str) -> set[str]:
    return set(re.findall(r"\{([a-zA-Z_][a-zA-Z0-9_]*)\}", template))


def test_first_chapter_template_has_no_undeclared_placeholders() -> None:
    """模板里出现的所有 {...} 必须都在已知占位符集合内（防止误改引入 {literal}）。"""
    found = _placeholders(first_chapter_draft_prompt)
    unknown = found - _PLACEHOLDERS_FIRST
    assert not unknown, f"first chapter template has undeclared placeholders: {unknown}"


def test_next_chapter_template_has_no_undeclared_placeholders() -> None:
    found = _placeholders(next_chapter_draft_prompt)
    unknown = found - _PLACEHOLDERS_NEXT
    assert not unknown, f"next chapter template has undeclared placeholders: {unknown}"


def test_first_chapter_template_formats_without_error() -> None:
    kwargs = {k: f"<{k}>" for k in _PLACEHOLDERS_FIRST}
    rendered = first_chapter_draft_prompt.format(**kwargs)
    assert "<protagonist_name>" in rendered
    # 风格锚与核心约束必须出现在渲染结果中
    assert "风格锚样本" in rendered
    assert "独立面板禁令" in rendered
    assert "禁用科技/编程词汇" in rendered


def test_next_chapter_template_formats_without_error() -> None:
    kwargs = {k: f"<{k}>" for k in _PLACEHOLDERS_NEXT}
    rendered = next_chapter_draft_prompt.format(**kwargs)
    assert "<protagonist_name>" in rendered
    assert "风格锚样本" in rendered
    assert "独立面板禁令" in rendered
    assert "<cultural_depth_guide>" in rendered  # cultural_depth 占位符必须保留



def test_epic_quality_rules_contradiction_removed() -> None:
    """R35: _EPIC_QUALITY_RULES must no longer forbid fresh concrete similes.

    Old rule 2 said "不要为避开黑名单而硬造生僻物象（如像半解冻的泥）" which directly
    contradicts _CLICHE_SIMILE_BAN's demand for fresh dynamic imagery, trapping the
    model into producing no vivid imagery at all (root cause of template prose).
    """
    assert "硬造生僻物象" not in _EPIC_QUALITY_RULES
    assert "像半解冻的泥" not in _EPIC_QUALITY_RULES
    # And it must be gone from the full assembled next-chapter template too.
    assert "硬造生僻物象" not in next_chapter_draft_prompt


def test_epic_quality_rules_duplicates_removed() -> None:
    """R35: drop pure duplicates that bloat the prompt and dilute signal."""
    assert "对话推进原则" not in _EPIC_QUALITY_RULES      # dup of _SCENE_REQUIREMENTS
    assert "表达优先级" not in _EPIC_QUALITY_RULES        # dup of _LITERARY_TECHNIQUE
    assert "配角无系统禁令" not in _EPIC_QUALITY_RULES    # dup of _CORE_SETTINGS


def test_epic_quality_rules_contracts_preserved() -> None:
    """R35: the test-protected rules (panel ban + tech vocab) must survive the trim."""
    assert "独立面板禁令" in _EPIC_QUALITY_RULES
    assert "禁用科技/编程词汇" in _EPIC_QUALITY_RULES
    # Renumbering must be contiguous (1., 2.) with no leftover 3./4.
    assert "1. 沉浸感保护" in _EPIC_QUALITY_RULES
    assert "2. 禁用科技/编程词汇" in _EPIC_QUALITY_RULES
    assert "\n3. " not in _EPIC_QUALITY_RULES
    assert "\n4. " not in _EPIC_QUALITY_RULES
