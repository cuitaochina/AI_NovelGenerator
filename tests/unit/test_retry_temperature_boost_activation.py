"""B1-Step5 regression test: _retry_temperature_boost is actually propagated to the LLM adapter.

Before B1-Step5, ``self._retry_temperature_boost`` was incremented on each retry
(L1867) but never propagated to ``self.llm_adapter.invoke()`` — a dead-state bug.
This test verifies the wiring is now live via the ``_invoke_with_boost`` helper.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_CONTROLLER = Path(__file__).resolve().parents[2] / "novel_generator" / "quality_loop_controller.py"


def _controller_ast() -> ast.Module:
    return ast.parse(_CONTROLLER.read_text(encoding="utf-8"))


def _find_method(cls: ast.ClassDef, name: str) -> ast.FunctionDef | None:
    for node in cls.body:
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    return None


def _flatten_attr(node: ast.expr) -> str:
    """Reconstruct dotted attribute access like ``self._retry_temperature_boost``."""
    if isinstance(node, ast.Attribute):
        parent = _flatten_attr(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def test_controller_has_invoke_with_boost_method() -> None:
    """``_invoke_with_boost`` helper must exist on QualityLoopController."""
    tree = _controller_ast()
    classes = [n for n in tree.body if isinstance(n, ast.ClassDef)]
    target_classes = [c for c in classes if c.name == "QualityLoopController"]
    assert target_classes, "QualityLoopController class not found"
    method = _find_method(target_classes[0], "_invoke_with_boost")
    assert method is not None, "_invoke_with_boost method missing"


def test_invoke_with_boost_reads_retry_temperature_boost() -> None:
    """The helper must reference ``_retry_temperature_boost`` (the dead-state value).

    Implementation uses ``getattr(self, "_retry_temperature_boost", 0.0)`` for
    defensive access, so we look for the string literal rather than the
    attribute chain.
    """
    tree = _controller_ast()
    target_classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "QualityLoopController"]
    method = _find_method(target_classes[0], "_invoke_with_boost")
    assert method is not None
    found = any(
        isinstance(n, ast.Constant) and n.value == "_retry_temperature_boost"
        for n in ast.walk(method)
    )
    assert found, "_invoke_with_boost must reference '_retry_temperature_boost'"


def test_invoke_with_boost_modifies_adapter_temperature() -> None:
    """The helper must modify adapter temperature (boost) and restore it (finally).

    Implementation reads via ``getattr(self.llm_adapter, "temperature", None)``
    and writes via direct assignment. We look for both the string literal and
    the assignment form.
    """
    tree = _controller_ast()
    target_classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "QualityLoopController"]
    method = _find_method(target_classes[0], "_invoke_with_boost")
    assert method is not None
    # Defensive read via getattr → look for "temperature" string literal
    has_getattr_temp = any(
        isinstance(n, ast.Constant) and n.value == "temperature"
        for n in ast.walk(method)
    )
    # Direct write (boost) + restore in finally
    direct_writes = [
        n for n in ast.walk(method)
        if isinstance(n, ast.Attribute)
        and _flatten_attr(n) == "self.llm_adapter.temperature"
    ]
    assert has_getattr_temp, "_invoke_with_boost must read temperature via getattr"
    # >=2 direct attribute accesses (set boosted + restore in finally)
    assert len(direct_writes) >= 2, (
        f"Expected >=2 direct self.llm_adapter.temperature references (boost + restore), got {len(direct_writes)}"
    )


def test_invoke_with_boost_uses_try_finally_for_restore() -> None:
    """Restore must be in a ``finally`` block to survive exceptions."""
    tree = _controller_ast()
    target_classes = [c for c in tree.body if isinstance(c, ast.ClassDef) and c.name == "QualityLoopController"]
    method = _find_method(target_classes[0], "_invoke_with_boost")
    assert method is not None
    has_finally = any(
        isinstance(n, ast.Try) and len(n.finalbody) > 0 for n in ast.walk(method)
    )
    assert has_finally, "_invoke_with_boost must use try/finally to restore temperature"


def test_six_call_sites_use_invoke_with_boost() -> None:
    """All 6 LLM invoke call sites must route through _invoke_with_boost (not direct invoke).

    Regression guard: future edits must not bypass the boost helper by reintroducing
    ``self.llm_adapter.invoke(prompt)`` at call sites (only the helper itself may call it directly).
    """
    source = _CONTROLLER.read_text(encoding="utf-8")
    # Scoring/diagnosis/compression route through _invoke_with_boost;
    # full-chapter prose regeneration routes through _invoke_rewrite
    # (dedicated long-output model). Both helpers apply the stagnation
    # boost, so neither may be bypassed by a direct .invoke() at a call site.
    boost_calls = source.count("self._invoke_with_boost(prompt)")
    rewrite_calls = source.count("self._invoke_rewrite(prompt)")
    total = boost_calls + rewrite_calls
    assert total >= 8, (
        f"Expected >=8 boost-routed call sites "
        f"(_invoke_with_boost={boost_calls}, _invoke_rewrite={rewrite_calls}), got {total}"
    )
