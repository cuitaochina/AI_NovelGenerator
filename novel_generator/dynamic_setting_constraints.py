# -*- coding: utf-8 -*-
"""R38: extract dynamic setting constraints from character_state + global_summary.

Why this exists: build_chapter_prompt feeds character_state only as a
"最新角色状态" background block. DeepSeek reads it as description, not as
hard constraints, so ch96 used a sealed ability (命运视界被封禁三日), let a
low-realm protagonist do top-realm work (引炁境干执笔境的活), and resolved a
fate-change without paying the mandated cost (改命必付代价) — three of the
four real consistency conflicts the quality loop's LLM review flagged.

This extractor surfaces those dynamic constraints explicitly so they can be
injected as a【本章动态设定硬约束】block, parallel to the static
runtime_guardrail_brief and the cultivation_constraint block.
"""
from __future__ import annotations

import re
from typing import List

# Constraint signals, grouped by category. A line is a constraint if it
# contains any of these tokens. Keep the tokens specific enough to avoid
# flagging neutral description.
_CONSTRAINT_PATTERNS: list[str] = [
    # ability sealing / loss
    "被封禁", "封禁", "禁用", "暂失", "失去知觉", "无法使用", "无法看见",
    "无法调用", "功能受损", "永久抹除", "失去关于", "失去记忆", "失去部分",
    # cost / debt (改命必付代价)
    "不可逆", "永久失去", "代价", "换取", "尚未兑现", "待偿还", "负债",
    "透支", "反噬",
    # injury / depletion (must affect action per 设定)
    "坏死", "重伤", "濒死", "失血严重", "受损", "蔓延", "衰竭", "残废",
    # time limits
    "剩", "剩余", "寿命", "不得再", "三日内", "日内不得", "限时", "倒计时",
]

# Match on whole lines; a line is a candidate constraint if it carries a signal.
_LINE_RE = re.compile("|".join(re.escape(p) for p in _CONSTRAINT_PATTERNS))

# Lines that LOOK like constraints (carry a signal token) but are actually
# plot direction or mood description, not hard state limits. Excluding these
# keeps the injected block focused on inviolable constraints (e.g. a line like
# "接受交易线索：前往黑水镇寻找以命运为代价的医者" mentions 代价 but is plot
# direction, not a constraint to honor).
_NON_CONSTRAINT_PREFIXES = (
    "心理状态", "心理", "接受", "前往", "寻求", "决定", "选择", "计划",
)
_NON_CONSTRAINT_RE = re.compile(
    r"^(?:" + "|".join(re.escape(x) for x in _NON_CONSTRAINT_PREFIXES) + r")"
)


def extract_dynamic_setting_constraints(
    character_state_text: str,
    global_summary_text: str = "",
) -> List[str]:
    """Extract dynamic setting constraints a chapter must NOT violate.

    Scans character_state (primary) and global_summary (fallback) line by line
    for constraint-bearing statements (sealed abilities, unpaid costs, wounds
    that must affect action, time limits). Returns deduplicated, cleaned lines.

    Empty list means no reliable dynamic constraint could be extracted — the
    caller should then inject nothing (do not invent constraints).
    """
    constraints: list[str] = []
    seen: set[str] = set()

    def _scan(text: str) -> None:
        if not text:
            return
        for raw in text.splitlines():
            line = raw.strip().lstrip("│├└─ ").strip()
            if not line or len(line) < 6:
                continue
            if not _LINE_RE.search(line):
                continue
            # Drop plot-direction / mood lines that merely mention a constraint
            # token in passing.
            if _NON_CONSTRAINT_RE.match(line):
                continue
            key = line
            if key in seen:
                continue
            seen.add(key)
            constraints.append(line)

    _scan(character_state_text)
    _scan(global_summary_text)

    # Cap to keep the prompt block focused; keep the first 12 most-relevant.
    return constraints[:12]


def build_dynamic_constraint_prompt(
    character_state_text: str,
    global_summary_text: str = "",
) -> str:
    """Assemble the【本章动态设定硬约束】prompt block, or '' if none found."""
    items = extract_dynamic_setting_constraints(
        character_state_text, global_summary_text
    )
    if not items:
        return ""
    body = "\n".join(f"- {item}" for item in items)
    return (
        "【本章动态设定硬约束】（以下来自最新角色状态/全局摘要，本章正文绝对不得违反，"
        "违反即视为设定崩坏。特别强调——被封锁/封禁的能力不得以任何形式出场，包括但不限于："
        "不得改用画面、示警、幻象、前世记忆、直觉、替代名词等变相调用其效果；"
        "重伤必须真实影响行动与判断；未付的代价必须在本章兑现；时限与剩余寿命必须延续。）\n"
        + body
    )


# R39: blueprint-fidelity directive. The ch96 blueprint was itself high
# quality, but the draft model read its tactical characterization
# (伪装惨胜 / 侥幸存活 / 被动示弱) as narrative flavour and escalated it
# to 主动对抗 / 规则博弈 for drama, producing 3 of the consistency
# conflicts the review flagged. This standing directive elevates the
# blueprint's per-beat characterization to a binding contract and
# forbids that escalation. Conditional on the blueprint using the listed
# characterizations, so legitimately active chapters are unaffected.
_BLUEPRINT_FIDELITY_DIRECTIVE = (
    "【蓝图忠实度硬约束】\n"
    "本章蓝图是本回生成的唯一剧本契约。正文必须逐条忠实执行蓝图对每个情节节点的“定性”，尤其不得为追求爽感而擅自升级情节性质。判定标准与禁令如下——若蓝图如此写，正文就必须如此执行：\n"
    "- 蓝图写“伪装/伪造/假象/示弱”，正文必须是伪装，绝不得写成真实实力碾压或正面强攻；\n"
    "- 蓝图写“侥幸/运气/惨胜/互爆/死里逃生”，正文必须体现侥幸与代价，绝不得写成干净利落的完胜；\n"
    "- 蓝图写“被动/示弱求生/隐忍”，正文必须被动，绝不得写成主动进攻、规则博弈或与天道/上位者正面对抗；\n"
    "- 蓝图写“自残/重伤/代价/透支/反噬”，正文必须真实付出该代价，绝不得无代价过关或事后毫发无损；\n"
    "- 蓝图写“借助他人/盟友协助/虚影显化”，正文必须体现协助，绝不得让主角独力解决本应合力之事；\n"
    "- 蓝图写“被注视/被记录/被列入名单/暂时未被抹杀”，正文必须体现“暂时逃过但已被盯上”的隐患，绝不得写成主角成功瞒天过海、高枕无忧。\n"
    "总判：凡把蓝图的“伪装/侥幸/被动/惨胜”情节读成了“对抗/完胜/主动/碾压”，即视为严重偏离，必须按蓝图原定性改写。\n"
)


def build_blueprint_fidelity_directive() -> str:
    """Return the R39 blueprint-fidelity hard-constraint block.

    Always non-empty. Appended to every chapter draft prompt so the
    model treats the blueprint's tactical characterization (e.g.
    伪装惨胜 / 侥幸存活) as a binding contract rather than narrative it
    may freely escalate.
    """
    return _BLUEPRINT_FIDELITY_DIRECTIVE


__all__ = [
    "build_blueprint_fidelity_directive",
    "build_dynamic_constraint_prompt",
    "extract_dynamic_setting_constraints",
]
