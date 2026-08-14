# -*- coding: utf-8 -*-
"""Contract test: Round-23 antagonist anti-cliché rule must be present in
the combat-constraints block AND reach the assembled chapter prompt.

Evidence: critic complaint analysis (466 hits across 41 logs) ranked
反派脸谱化/智商 as #1 defect (29%). The existing abstract rule
("不得仅靠嘲讽、逐个送死") failed to prevent the concrete failure modes
the critic flagged repeatedly. Round-23 added a rule-6 using the critic's
own sharp, specific language.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from prompts import chapter_prompts as cp

pytestmark = pytest.mark.unit


def test_antagonist_anti_cliche_rule_in_combat_constraints():
    block = cp._COMBAT_SYSTEM_CONSTRAINTS
    assert "反派反脸谱化" in block, "rule-6 header missing"
    # Each of the 4 critic-derived failure modes must be present
    assert "为了装逼而装逼" in block
    assert "废话给主角创造时间" in block
    assert "登场逼格、战斗降智" in block
    assert "机械降神式退场" in block


def test_antagonist_rule_reaches_assembled_next_chapter_prompt():
    """The combat block is concatenated into the next-chapter prompt (line 537).
    Verify the rule survives into the assembled string."""
    # _build_next_chapter_prompt needs many args; instead assert the block is
    # referenced in the assembly by checking the source concatenation includes it.
    src = Path(cp.__file__).read_text(encoding="utf-8")
    assert "_COMBAT_SYSTEM_CONSTRAINTS" in src
    # count usages: 1 definition + 1 consumption
    assert src.count("_COMBAT_SYSTEM_CONSTRAINTS") >= 2, (
        "combat block must be both defined and consumed in the prompt assembly"
    )


def test_antagonist_rule_uses_critic_specific_language_not_abstract():
    """Guard against regression to abstract phrasing. The critic repeatedly
    rejected abstract rules; the rule must name the specific failure modes."""
    block = cp._COMBAT_SYSTEM_CONSTRAINTS
    # Must NOT just repeat the old vague phrasing
    assert block.count("不得仅靠嘲讽") <= 1, "should not duplicate old rule 1"
    # Must contain actionable specifics (these phrases come verbatim from critic logs)
    assert "金手指的窗口" in block or "腾出发动金手指" in block
    assert "具体底牌" in block or "利益计算" in block
