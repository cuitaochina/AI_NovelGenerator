# -*- coding: utf-8 -*-
"""R39 contract tests: blueprint-fidelity directive.

Locks in that build_blueprint_fidelity_directive() returns a non-empty
hard-constraint block that (a) elevates the blueprint's tactical
characterization (伪装 / 侥幸 / 惨胜 / 被动) to a binding contract and
(b) explicitly forbids escalating it into 主动对抗 / 规则博弈 / 完胜,
which is the exact drift the ch96 draft exhibited.
"""
from __future__ import annotations

from novel_generator.dynamic_setting_constraints import (
    build_blueprint_fidelity_directive,
)


def test_directive_is_non_empty():
    d = build_blueprint_fidelity_directive()
    assert isinstance(d, str) and len(d) > 100


def test_directive_marks_itself_a_hard_constraint():
    d = build_blueprint_fidelity_directive()
    assert "硬约束" in d
    assert "蓝图" in d


def test_directive_covers_tactical_characterizations():
    """The blueprint modes the draft must honor, not escalate."""
    d = build_blueprint_fidelity_directive()
    for term in ("伪装", "侥幸", "惨胜", "被动"):
        assert term in d, term


def test_directive_forbids_escalation_targets():
    """The dramatic escalation directions the directive must forbid."""
    d = build_blueprint_fidelity_directive()
    for term in ("对抗", "完胜", "碾压", "规则博弈"):
        assert term in d, term


def test_directive_requires_paying_costs():
    """蓝图写 自残/重伤/代价 must be honored with real cost."""
    d = build_blueprint_fidelity_directive()
    assert "代价" in d
    assert "自残" in d or "重伤" in d
