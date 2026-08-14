"""Regression test: cultivation 域词汇表必须有单一源。

P0-Cultivation 修复时把 state_manager 和 cultivation_state_guard 都手工扩展到 31 级，
但 architecture_parser 仍保留独立的 9 级定义（第 4 处分叉）。
P1-Cultivation 把单一源提到 novel_generator/core/rules.py，三处全部 import。

此测试断言三处引用的是 **同一个 list 对象**（用 is 判断），不是相等副本。
这样未来有人复制粘贴定义会被立即识别。
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


def test_cultivation_realms_is_single_shared_object_across_three_modules() -> None:
    """state_manager / cultivation_state_guard / architecture_parser 引用同一 list。"""
    from novel_generator.core.rules import CULTIVATION_REALMS as shared
    from novel_generator.state_manager import _CULTIVATION_REALMS as sm
    from novel_generator.validators.cultivation_state_guard import CULTIVATION_LEVELS as guard
    from novel_generator.architecture_parser import ArchitectureParser

    # Identity check — 必须是同一对象，不只是相等
    assert sm is shared, (
        "state_manager._CULTIVATION_REALMS 必须是 core.rules.CULTIVATION_REALMS 的别名，"
        "不应是独立定义的副本。请改为 from novel_generator.core.rules import CULTIVATION_REALMS"
    )
    assert guard is shared, (
        "cultivation_state_guard.CULTIVATION_LEVELS 必须是 core.rules.CULTIVATION_REALMS 的别名，"
        "不应是独立定义的副本。"
    )
    assert ArchitectureParser.CULTIVATION_REALMS is shared, (
        "ArchitectureParser.CULTIVATION_REALMS 必须引用 core.rules.CULTIVATION_REALMS，"
        "不应是独立定义的 9 级列表。"
    )


def test_cultivation_realms_contains_key_levels_from_both_systems() -> None:
    """单一源必须同时覆盖五行混元诀 + 标准 9 级体系的关键境界。"""
    from novel_generator.core.rules import CULTIVATION_REALMS

    # 五行混元诀特有
    wuxing_markers = ["废脉", "引炁初期", "锻骨境", "凝脉境"]
    # 标准 9 级（含子级）
    standard_markers = [
        "练气初期", "练气巅峰",
        "筑基初期", "筑基中期", "筑基后期", "筑基圆满",
        "金丹初期", "金丹期",
        "元婴初期", "元婴期",
        "化神初期", "化神期",
        "炼虚期", "合体期", "大乘期", "渡劫期",
    ]

    for realm in wuxing_markers + standard_markers:
        assert realm in CULTIVATION_REALMS, f"关键境界 '{realm}' 缺失于 CULTIVATION_REALMS"


def test_no_module_hardcodes_cultivation_list_literal() -> None:
    """AST 扫描：state_manager / cultivation_state_guard / architecture_parser
    不应再独立定义 cultivation realm 列表字面量。

    防御未来回归：如果有人复制粘贴一份列表回来，本测试会立即 RED。
    """
    project_root = Path(__file__).parent.parent.parent
    targets = [
        project_root / "novel_generator" / "state_manager.py",
        project_root / "novel_generator" / "validators" / "cultivation_state_guard.py",
        project_root / "novel_generator" / "architecture_parser.py",
    ]

    # 关键境界 token — 任何包含这些字符串的字面量 list 都是分叉
    forbidden_tokens = ("废脉", "练气初期", "筑基初期", "金丹期", "渡劫期")

    offenders: list[str] = []
    for path in targets:
        if not path.exists():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign):
                continue
            for target in node.targets:
                if not isinstance(target, ast.Name):
                    continue
                if not (
                    "CULTIVATION" in target.id.upper()
                    or "REALM" in target.id.upper()
                ):
                    continue
                # 检查赋值右边
                value = node.value
                if isinstance(value, ast.List):
                    joined = ast.unparse(value)
                    if any(tok in joined for tok in forbidden_tokens):
                        offenders.append(f"{path.name}: {target.id} = [字面量含境界token]")
                elif isinstance(value, ast.Name):
                    # import 别名是合法的（e.g. _CULTIVATION_REALMS = CULTIVATION_REALMS）
                    continue

    assert not offenders, (
        "以下位置重新引入了 cultivation realm 字面量（应从 core.rules 导入）：\n  - "
        + "\n  - ".join(offenders)
    )
