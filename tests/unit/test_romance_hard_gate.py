# -*- coding: utf-8 -*-
"""
Romance hard gate 静态结构验证。

验证 quality_loop_controller.py 正确声明 + 读取 + 调用 romance_hard_gate：
  1. QualityLoopPolicy 含 romance_hard_gate: bool = True 字段
  2. __init__ 读取 self.romance_hard_gate = bool(self.policy.romance_hard_gate)
  3. execute_quality_loop 内有两个 romance trigger_reasons：
     "hard_gate_romance_missing" 和 "hard_gate_romance_gap"
  4. hard_gate_blocked 两个评估点（迭代中 + 最终）均包含 romance reasons
  5. romance 检查块调用 architecture_parser（读 female_leads）
     + chapter_directory_parser.load_chapter_info（读蓝图信号）

采用 AST 静态扫描，不 import 模块（quality_loop_controller 重依赖链会
在本地未装 google/pydantic/nltk/chromadb 时 ImportError）。
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_CONTROLLER = Path(__file__).resolve().parents[2] / "novel_generator" / "quality_loop_controller.py"
assert _CONTROLLER.is_file(), f"missing: {_CONTROLLER}"


def _tree() -> ast.Module:
    return ast.parse(_CONTROLLER.read_text(encoding="utf-8"), filename=str(_CONTROLLER))


def _find_class(tree: ast.Module, name: str) -> ast.ClassDef:
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise AssertionError(f"class {name} not found")


def _find_assign_value(tree: ast.Module, target_name: str) -> ast.AST | None:
    """Find `target_name = <value>` at any scope; return value AST."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == target_name:
                    return node.value
    return None


def _string_literals_in(node: ast.AST) -> list[str]:
    """Collect all string literal values within an AST node (recursive)."""
    out: list[str] = []
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
            out.append(sub.value)
    return out


# ---------------------------------------------------------------------------
# 1. QualityLoopPolicy 字段
# ---------------------------------------------------------------------------


def test_quality_loop_policy_has_romance_hard_gate_field_default_true() -> None:
    """QualityLoopPolicy 必须声明 romance_hard_gate: bool = True（默认开启）."""
    tree = _tree()
    policy = _find_class(tree, "QualityLoopPolicy")
    for stmt in policy.body:
        if isinstance(stmt, ast.AnnAssign):
            target = stmt.target
            if (
                isinstance(target, ast.Name)
                and target.id == "romance_hard_gate"
                and isinstance(stmt.annotation, ast.Name)
                and stmt.annotation.id == "bool"
                and isinstance(stmt.value, ast.Constant)
                and stmt.value.value is True
            ):
                return
    pytest.fail(
        "QualityLoopPolicy 缺少 romance_hard_gate: bool = True 字段声明；"
        "P1-#2 修复被回退或未完整应用"
    )


# ---------------------------------------------------------------------------
# 2. __init__ 读取字段
# ---------------------------------------------------------------------------


def test_init_reads_romance_hard_gate_from_policy() -> None:
    """QualityLoopController.__init__ 必须读 self.romance_hard_gate."""
    tree = _tree()
    init_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "__init__":
            # 判定是否属于 QualityLoopController（粗略：参数含 novel_path）
            arg_names = [a.arg for a in node.args.args]
            if "novel_path" in arg_names:
                init_method = node
                break
    assert init_method is not None, "QualityLoopController.__init__ 未找到"

    # 找 self.romance_hard_gate = bool(self.policy.romance_hard_gate)
    for stmt in ast.walk(init_method):
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if (
                    isinstance(t, ast.Attribute)
                    and isinstance(t.value, ast.Name)
                    and t.value.id == "self"
                    and t.attr == "romance_hard_gate"
                ):
                    # 检查右侧
                    if isinstance(stmt.value, ast.Call):
                        fn = stmt.value.func
                        if (
                            isinstance(fn, ast.Name)
                            and fn.id == "bool"
                            and len(stmt.value.args) == 1
                        ):
                            arg = stmt.value.args[0]
                            if (
                                isinstance(arg, ast.Attribute)
                                and isinstance(arg.value, ast.Attribute)
                                and arg.value.attr == "policy"
                                and arg.attr == "romance_hard_gate"
                            ):
                                return
    pytest.fail(
        "__init__ 未读取 self.policy.romance_hard_gate；"
        "romance_hard_gate policy 字段被声明但未生效"
    )


# ---------------------------------------------------------------------------
# 3. execute_quality_loop 内含 romance trigger reasons
# ---------------------------------------------------------------------------


def test_execute_quality_loop_emits_romance_trigger_reasons() -> None:
    """execute_quality_loop 必须向 trigger_reasons 追加两个 romance reasons."""
    tree = _tree()
    loop_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "execute_quality_loop":
            loop_method = node
            break
    assert loop_method is not None, "execute_quality_loop 未找到"

    all_strings = _string_literals_in(loop_method)
    assert "hard_gate_romance_missing" in all_strings, (
        "execute_quality_loop 未触发 hard_gate_romance_missing；"
        "章节级 romance 契约检查未实现"
    )
    assert "hard_gate_romance_gap" in all_strings, (
        "execute_quality_loop 未触发 hard_gate_romance_gap；"
        "区间级 romance 契约检查未实现"
    )


# ---------------------------------------------------------------------------
# 4. hard_gate_blocked 两个评估点都包含 romance reasons
# ---------------------------------------------------------------------------


def test_hard_gate_blocked_evaluation_includes_romance_reasons() -> None:
    """两个 hard_gate_blocked 评估点（迭代中 + 最终）都必须考虑 romance reasons."""
    tree = _tree()
    loop_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "execute_quality_loop":
            loop_method = node
            break
    assert loop_method is not None

    # 在 loop 方法内找所有赋值 hard_gate_blocked = ... 的语句
    blocked_assignments = []
    for stmt in ast.walk(loop_method):
        if isinstance(stmt, ast.Assign):
            for t in stmt.targets:
                if (
                    isinstance(t, ast.Name)
                    and t.id == "hard_gate_blocked"
                ):
                    blocked_assignments.append(stmt)
    # 至少要有 2 处（迭代中 + 最终）
    assert len(blocked_assignments) >= 2, (
        f"期望 ≥2 处 hard_gate_blocked 赋值，实际 {len(blocked_assignments)}"
    )

    # 合并所有 blocked_assignments 内的字符串字面量
    all_strings: list[str] = []
    for assign in blocked_assignments:
        all_strings.extend(_string_literals_in(assign))

    assert "hard_gate_romance_missing" in all_strings, (
        "hard_gate_blocked 评估点未包含 hard_gate_romance_missing"
    )
    assert "hard_gate_romance_gap" in all_strings, (
        "hard_gate_blocked 评估点未包含 hard_gate_romance_gap"
    )


# ---------------------------------------------------------------------------
# 5. romance 检查块调用 architecture_parser + chapter_directory_parser
# ---------------------------------------------------------------------------


def test_romance_block_loads_female_leads_and_blueprint() -> None:
    """romance 检查块必须：
      - 调用 architecture_parser（加载 female_leads）
      - 调用 chapter_directory_parser.load_chapter_info（读蓝图信号）
    """
    tree = _tree()
    loop_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "execute_quality_loop":
            loop_method = node
            break
    assert loop_method is not None

    # 收集所有 ImportFrom 的 module 字符串
    imported_modules: list[str] = []
    imported_names: list[str] = []
    for node in ast.walk(loop_method):
        if isinstance(node, ast.ImportFrom):
            if node.module:
                imported_modules.append(node.module)
            for alias in node.names:
                imported_names.append(alias.name)
    # 也收集所有字符串字面量（用于关键词检查）
    all_strings = _string_literals_in(loop_method)

    # architecture_parser 模块必须被 import
    assert any("architecture_parser" in m for m in imported_modules), (
        f"romance 检查块未 import architecture_parser；imported: {imported_modules[:5]}"
    )
    # load_chapter_info 必须被 import
    assert "load_chapter_info" in imported_names, (
        f"romance 检查块未 import load_chapter_info；imported: {imported_names[:5]}"
    )
    # 必须读 female_leads 字段（属性访问 ast.Attribute.attr）
    has_female_leads_attr = any(
        isinstance(n, ast.Attribute) and n.attr == "female_leads"
        for n in ast.walk(loop_method)
    )
    assert has_female_leads_attr, "romance 检查块未读 .female_leads 属性"
    # 必须传 Novel_architecture.txt 路径
    assert "Novel_architecture.txt" in all_strings, (
        "romance 检查块未指向 Novel_architecture.txt"
    )
    # romance 关键词（复用自 RomanceValidator）至少含几个核心词
    core_romance_keywords = {"暧昧", "表白", "心动", "依偎"}
    found = core_romance_keywords & set(all_strings)
    assert found == core_romance_keywords, (
        f"romance 检查块关键词不完整，缺失: {core_romance_keywords - found}"
    )


# ---------------------------------------------------------------------------
# 6. 守护：self.romance_hard_gate 是 gate 而非总是 True
# ---------------------------------------------------------------------------


def test_romance_gate_is_conditional_on_policy_flag() -> None:
    """romance 检查块必须以 `if self.romance_hard_gate:` 开头（policy flag 控制）."""
    tree = _tree()
    loop_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "execute_quality_loop":
            loop_method = node
            break
    assert loop_method is not None

    # 找所有 if 语句，其 test 为 self.romance_hard_gate
    found_gate = False
    for node in ast.walk(loop_method):
        if isinstance(node, ast.If):
            test_node = node.test
            # self.romance_hard_gate
            if (
                isinstance(test_node, ast.Attribute)
                and isinstance(test_node.value, ast.Name)
                and test_node.value.id == "self"
                and test_node.attr == "romance_hard_gate"
            ):
                found_gate = True
                break
    assert found_gate, (
        "romance 检查块未被 `if self.romance_hard_gate:` 包裹；"
        "policy flag 无法关闭 romance gate"
    )
