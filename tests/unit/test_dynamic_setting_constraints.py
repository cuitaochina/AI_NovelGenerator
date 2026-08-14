# -*- coding: utf-8 -*-
"""R38 contract tests: dynamic setting constraint extractor.

Locks in that the extractor surfaces the sealed-ability / cost / wound / time
constraints ch96 violated, and does not flag neutral description as a constraint.
"""
from __future__ import annotations

from novel_generator.dynamic_setting_constraints import (
    build_dynamic_constraint_prompt,
    extract_dynamic_setting_constraints,
)


# A realistic character_state fragment modelled on the actual ch95 state that
# produced ch96's consistency conflicts.
_STATE = """├──能力
│   ├──天书(残卷)：识海中的神秘古籍，命运视界功能被封禁三日
│   ├──掠夺剑意：强行利用他人剑意，因废脉体质导致左臂彻底坏死
│   └──直觉本能：在失去视觉感知的情况下依然敏锐
├──生死状态: 【濒死/重伤】
├──状态
│   ├──身体状态: 左臂彻底坏死并正向心脏蔓延（剩三日寿命），肺叶受损
│   └──心理状态: 冷静隐忍，为生存不惜透支身体
├──事件
│   ├──支付止损代价：永久失去关于“起源”古碑的记忆，换取暂时的生存
│   └──接受交易线索：前往黑水镇寻找以“命运”为代价的医者"""


def test_extracts_sealed_ability_as_constraint():
    items = extract_dynamic_setting_constraints(_STATE)
    joined = "\n".join(items)
    # The sealed ability that ch96 wrongly re-used MUST surface as a constraint.
    assert any("命运视界" in i and "封禁" in i for i in items), joined
    assert "被封禁" in joined or "封禁" in joined


def test_extracts_unpaid_cost_as_constraint():
    items = extract_dynamic_setting_constraints(_STATE)
    joined = "\n".join(items)
    # The mandated cost ch96 skipped MUST surface.
    assert any("代价" in i for i in items), joined
    assert "永久失去" in joined


def test_extracts_wound_and_time_limit():
    items = extract_dynamic_setting_constraints(_STATE)
    joined = "\n".join(items)
    assert "坏死" in joined
    assert "剩三日寿命" in joined or "寿命" in joined


def test_does_not_flag_plot_direction_or_mood():
    """A line that merely mentions a constraint token (e.g. 代价) inside a
    plot-direction / mood statement must NOT be treated as a hard constraint."""
    items = extract_dynamic_setting_constraints(_STATE)
    joined = "\n".join(items)
    # Plot direction line (接受交易线索...以命运为代价的医者) must be excluded.
    assert "接受交易线索" not in joined
    # Mood line must be excluded.
    assert "心理状态" not in joined


def test_empty_state_returns_empty():
    assert extract_dynamic_setting_constraints("") == []
    assert extract_dynamic_setting_constraints("主角是一个勇敢的少年。") == []


def test_prompt_block_empty_when_no_constraint():
    assert build_dynamic_constraint_prompt("普通背景描述，无任何约束信号。") == ""


def test_prompt_block_carries_hard_constraint_header():
    block = build_dynamic_constraint_prompt(_STATE)
    assert "【本章动态设定硬约束】" in block
    assert "命运视界" in block
    # The block must instruct that sealed abilities must not appear.
    assert "不得违反" in block



def test_prompt_block_blocks_semantic_workarounds():
    """R38: header must forbid re-skinning a sealed ability as a vision /
    warning / past-life memory / alternate name, which is how DeepSeek evaded
    the original weaker wording."""
    block = build_dynamic_constraint_prompt(_STATE)
    assert "画面" in block
    assert "前世记忆" in block
    assert "变相调用" in block
