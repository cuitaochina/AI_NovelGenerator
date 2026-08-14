"""Regression: runtime hard-constraint brief must carry core principle rules.

The brief is the prominent prefix injected into every draft. Previously it
only extracted sections 0/88/141, so the cost-first rule, victory-must-bind-
real-loss rule, and three-track-nine-arts vocabulary never reached the draft
model where their signal was strongest. This caused every chapter to violate
them and get flagged by the consistency reviewer."""
from __future__ import annotations
import re
from pathlib import Path


def _guardrail_brief_signature(src: str) -> str:
    """Isolate the build_runtime_guardrail_brief signature block only.

    A naive grep for 'section_numbers' also matches build_runtime_architecture_context's
    'section_numbers_hint = ()' default, which would read the wrong (empty) tuple.
    """
    m = re.search(r'def build_runtime_guardrail_brief\((.*?)\)\s*->\s*str:', src, re.DOTALL)
    assert m, 'build_runtime_guardrail_brief definition not found'
    return m.group(1)


def test_guardrail_brief_default_sections_include_cost_and_vocabulary():
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'architecture_runtime_slice.py'
    ).read_text(encoding='utf-8')
    sig = _guardrail_brief_signature(src)
    m = re.search(r'section_numbers[^=]*=\s*\(([^)]*)\)', sig)
    assert m, 'section_numbers default tuple not found in guardrail brief signature'
    nums = [int(x) for x in re.findall(r'\d+', m.group(1))]
    assert 1 in nums, 'section 1 (cost-first) must be in the brief'
    assert 4 in nums, 'section 4 (three-track-nine-arts) must be in the brief'


def test_guardrail_brief_emits_principle_rules_with_defaults():
    """Behavioral contract: with the default section set, the brief must surface
    the cost-first principle and the three-track-nine-arts principle."""
    from novel_generator.architecture_runtime_slice import build_runtime_guardrail_brief

    arch = (
        "## 0. 项目概述\n\n一句话简介。\n\n"
        "## 1. 核心原则\n\n"
        "代价先行：任何胜利都必须先付代价。越级胜利必须列出成本。"
        "胜利绑定真实失去，不得白嫖。\n\n"
        "## 4. 战斗与词表\n\n"
        "三轨九术：本稿统一词表。无代价越阶一律禁止。\n\n"
        "## 88. 伏笔表\n\n伏笔A、伏笔B。\n\n"
        "## 141. 索引\n\n本架构索引。\n\n"
    )
    brief = build_runtime_guardrail_brief(arch)
    assert brief, 'brief must not be empty'
    assert '代价先行' in brief, 'cost-first principle missing from brief'
    assert '三轨九术' in brief, 'three-track-nine-arts principle missing from brief'
    assert '无代价越阶' in brief, 'no-cost-tier-skip ban missing from brief'
    assert '胜利绑定真实失去' in brief, 'victory-binds-real-loss rule missing from brief'
