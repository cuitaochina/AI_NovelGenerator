# tests/unit/test_word_count_hard_gate.py
# -*- coding: utf-8 -*-
"""
P1-#3: Word count hard gate 回归测试。

验证 quality_loop_controller.py 的字数 hard gate：
  - QualityLoopPolicy 含 word_count_hard_gate: bool = True 字段
  - __init__ 读取 self.policy.word_count_hard_gate
  - execute_quality_loop 含 hard_gate_word_count_severe_overrun + _underrun 字符串字面量
  - hard_gate_blocked 评估点（>=2 处）含 word_count reasons
  - 检查块用 count_chapter_words + target_word_count × 3.0 / 0.4 阈值
  - 检查块以 if self.word_count_hard_gate: 守卫包裹
"""
import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_CONTROLLER = Path(__file__).resolve().parents[2] / "novel_generator" / "quality_loop_controller.py"


def _controller_ast() -> ast.Module:
    return ast.parse(_CONTROLLER.read_text(encoding="utf-8"))


def _class_body(tree: ast.Module, name: str) -> list[ast.stmt]:
    """Get class body statements by name (top-level class)."""
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node.body
    return []


def _func_body(statements: list[ast.stmt], name: str) -> list[ast.stmt]:
    """Get function body statements by name from a list of class-level statements."""
    for node in statements:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node.body
    return []


def _all_str_consts(statements: list[ast.stmt]) -> list[str]:
    """Collect all string constants from any nesting of the given statements."""
    out: list[str] = []

    class _Walker(ast.NodeVisitor):
        def visit_Constant(self, node: ast.Constant) -> None:
            if isinstance(node.value, str):
                out.append(node.value)
            self.generic_visit(node)

    for stmt in statements:
        _Walker().visit(stmt)
    return out


def _all_attribute_loads(statements: list[ast.stmt]) -> list[tuple[str, str]]:
    """Collect all (obj_name, attr_name) attribute loads in the statements."""
    out: list[tuple[str, str]] = []

    class _Walker(ast.NodeVisitor):
        def visit_Attribute(self, node: ast.Attribute) -> None:
            if isinstance(node.ctx, ast.Load) and isinstance(node.value, ast.Name):
                out.append((node.value.id, node.attr))
            self.generic_visit(node)

    for stmt in statements:
        _Walker().visit(stmt)
    return out


# -------------------------------------------------------------------


def test_policy_has_word_count_hard_gate_field() -> None:
    """QualityLoopPolicy dataclass declares word_count_hard_gate: bool = True."""
    tree = _controller_ast()
    policy_body = _class_body(tree, "QualityLoopPolicy")
    found = False
    for node in policy_body:
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            if node.target.id == "word_count_hard_gate":
                # Annotation should be `bool`
                ann = node.annotation
                assert isinstance(ann, ast.Name) and ann.id == "bool", (
                    f"word_count_hard_gate annotation must be `bool`, got {ast.dump(ann)}"
                )
                # Default should be True
                assert node.value is not None and isinstance(node.value, ast.Constant) and node.value.value is True, (
                    "word_count_hard_gate default must be True"
                )
                found = True
                break
    assert found, "QualityLoopPolicy must declare `word_count_hard_gate: bool = True` field"


def test_init_reads_word_count_hard_gate_policy() -> None:
    """__init__ reads self.policy.word_count_hard_gate via bool() cast."""
    tree = _controller_ast()
    init_body = _func_body(_class_body(tree, "QualityLoopController"), "__init__")
    assert init_body, "QualityLoopController.__init__ must exist"

    # Find pattern: self.word_count_hard_gate = bool(self.policy.word_count_hard_gate)
    found = False
    for node in init_body:
        if not isinstance(node, ast.Assign):
            continue
        if len(node.targets) != 1:
            continue
        target = node.targets[0]
        if not (isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name)):
            continue
        if not (target.value.id == "self" and target.attr == "word_count_hard_gate"):
            continue
        # Check RHS: bool(self.policy.word_count_hard_gate)
        call = node.value
        if not isinstance(call, ast.Call):
            continue
        if not (isinstance(call.func, ast.Name) and call.func.id == "bool"):
            continue
        if len(call.args) != 1:
            continue
        arg = call.args[0]
        if not (isinstance(arg, ast.Attribute) and isinstance(arg.value, ast.Attribute)):
            continue
        if not (
            isinstance(arg.value.value, ast.Name)
            and arg.value.value.id == "self"
            and arg.value.attr == "policy"
            and arg.attr == "word_count_hard_gate"
        ):
            continue
        found = True
        break
    assert found, "__init__ must have `self.word_count_hard_gate = bool(self.policy.word_count_hard_gate)`"


def test_execute_quality_loop_contains_word_count_gate_literals() -> None:
    """execute_quality_loop body contains both word_count hard_gate reason literals."""
    tree = _controller_ast()
    body = _func_body(_class_body(tree, "QualityLoopController"), "execute_quality_loop")
    assert body, "execute_quality_loop must exist"
    consts = set(_all_str_consts(body))
    assert "hard_gate_word_count_severe_overrun" in consts, (
        "execute_quality_loop must append 'hard_gate_word_count_severe_overrun' to trigger_reasons"
    )
    assert "hard_gate_word_count_severe_underrun" in consts, (
        "execute_quality_loop must append 'hard_gate_word_count_severe_underrun' to trigger_reasons"
    )


def test_hard_gate_blocked_evaluation_includes_word_count_reasons() -> None:
    """hard_gate_blocked evaluation points (>=2) include word_count reason strings."""
    tree = _controller_ast()
    body = _func_body(_class_body(tree, "QualityLoopController"), "execute_quality_loop")
    assert body, "execute_quality_loop must exist"

    overrun_hits = 0
    underrun_hits = 0

    class _Walker(ast.NodeVisitor):
        def visit_Constant(self, node: ast.Constant) -> None:
            nonlocal overrun_hits, underrun_hits
            if node.value == "hard_gate_word_count_severe_overrun":
                overrun_hits += 1
            elif node.value == "hard_gate_word_count_severe_underrun":
                underrun_hits += 1
            self.generic_visit(node)

    for stmt in body:
        _Walker().visit(stmt)

    # At least 2 references each: one in check block, one (or more) in hard_gate_blocked eval
    assert overrun_hits >= 2, (
        f"'hard_gate_word_count_severe_overrun' must appear >= 2 times "
        f"(check block + hard_gate_blocked eval), found {overrun_hits}"
    )
    assert underrun_hits >= 2, (
        f"'hard_gate_word_count_severe_underrun' must appear >= 2 times "
        f"(check block + hard_gate_blocked eval), found {underrun_hits}"
    )


def test_word_count_check_uses_count_chapter_words_and_target_thresholds() -> None:
    """Check block uses count_chapter_words() and target_word_count × 3.0 / 0.4 thresholds."""
    tree = _controller_ast()
    body = _func_body(_class_body(tree, "QualityLoopController"), "execute_quality_loop")
    assert body, "execute_quality_loop must exist"

    all_attrs = _all_attribute_loads(body)
    # Verify count_chapter_words is called (top-level call)
    has_count_call = any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "count_chapter_words"
        for stmt in body for node in ast.walk(stmt)
    )
    assert has_count_call, "execute_quality_loop must call count_chapter_words()"

    # Verify threshold computation: target_word_count * 3.0 and target_word_count * 0.4
    found_3x = False
    found_0_4x = False
    for stmt in body:
        for node in ast.walk(stmt):
            if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.Mult):
                continue
            # Form: target_word_count * 3.0 or target_word_count * 0.4
            if isinstance(node.left, ast.Name) and node.left.id == "target_word_count":
                if isinstance(node.right, ast.Constant):
                    if node.right.value == 3.0:
                        found_3x = True
                    elif node.right.value == 0.4:
                        found_0_4x = True
            # Also accept int(target_word_count * X) wrapped form (BinOp inside Call)
    assert found_3x, "check block must compute target_word_count * 3.0 (overrun threshold)"
    assert found_0_4x, "check block must compute target_word_count * 0.4 (underrun threshold)"


def test_check_block_is_gated_by_word_count_hard_gate_flag() -> None:
    """Check block is guarded by `if self.word_count_hard_gate [and target_word_count > 0]:`."""
    tree = _controller_ast()
    body = _func_body(_class_body(tree, "QualityLoopController"), "execute_quality_loop")
    assert body, "execute_quality_loop must exist"

    # Find any If node whose test references self.word_count_hard_gate
    found = False

    class _Walker(ast.NodeVisitor):
        def _has_self_wc_attr(self, node: ast.AST) -> bool:
            """Check if an expression contains `self.word_count_hard_gate` attribute load."""
            for inner in ast.walk(node):
                if (
                    isinstance(inner, ast.Attribute)
                    and isinstance(inner.value, ast.Name)
                    and inner.value.id == "self"
                    and inner.attr == "word_count_hard_gate"
                    and isinstance(inner.ctx, ast.Load)
                ):
                    return True
            return False

        def visit_If(self, node: ast.If) -> None:
            nonlocal found
            if self._has_self_wc_attr(node.test):
                # Body must contain word_count reason literals (confirming this is the check block)
                body_consts = set(_all_str_consts(node.body))
                if (
                    "hard_gate_word_count_severe_overrun" in body_consts
                    or "hard_gate_word_count_severe_underrun" in body_consts
                ):
                    found = True
            self.generic_visit(node)

    for stmt in body:
        _Walker().visit(stmt)

    assert found, (
        "Word count check block must be gated by `if self.word_count_hard_gate:` "
        "(possibly combined with `and target_word_count > 0`) "
        "and contain the hard_gate reason literals"
    )


def test_word_count_gate_uses_target_word_count_guard() -> None:
    """Check block guards against target_word_count <= 0 to avoid divide-by-zero / spurious triggers."""
    tree = _controller_ast()
    body = _func_body(_class_body(tree, "QualityLoopController"), "execute_quality_loop")
    assert body, "execute_quality_loop must exist"

    # Find an If with test `self.word_count_hard_gate` and a nested If with `target_word_count > 0`
    found = False

    class _Walker(ast.NodeVisitor):
        def visit_If(self, node: ast.If) -> None:
            nonlocal found
            # Test should be self.word_count_hard_gate (or have target_word_count > 0 combined)
            # We accept combined `if self.word_count_hard_gate and target_word_count > 0:` or
            # separate nested `if self.word_count_hard_gate: if target_word_count > 0:` patterns.
            test = node.test
            # Combined `and` form
            if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
                for val in test.values:
                    if (
                        isinstance(val, ast.Compare)
                        and isinstance(val.left, ast.Name)
                        and val.left.id == "target_word_count"
                    ):
                        # Body must contain word_count literals
                        body_consts = set(_all_str_consts(node.body))
                        if (
                            "hard_gate_word_count_severe_overrun" in body_consts
                            or "hard_gate_word_count_severe_underrun" in body_consts
                        ):
                            found = True
            # Nested form: outer if self.word_count_hard_gate, inner if target_word_count > 0
            if (
                isinstance(test, ast.Attribute)
                and isinstance(test.value, ast.Name)
                and test.value.id == "self"
                and test.attr == "word_count_hard_gate"
            ):
                for inner in node.body:
                    if isinstance(inner, ast.If):
                        inner_test = inner.test
                        if (
                            isinstance(inner_test, ast.Compare)
                            and isinstance(inner_test.left, ast.Name)
                            and inner_test.left.id == "target_word_count"
                        ):
                            body_consts = set(_all_str_consts(node.body))
                            if (
                                "hard_gate_word_count_severe_overrun" in body_consts
                                or "hard_gate_word_count_severe_underrun" in body_consts
                            ):
                                found = True
            self.generic_visit(node)

    for stmt in body:
        _Walker().visit(stmt)

    assert found, (
        "Word count check block must guard against target_word_count <= 0 "
        "(either combined `if self.word_count_hard_gate and target_word_count > 0:` "
        "or nested `if self.word_count_hard_gate: if target_word_count > 0:`)"
    )
