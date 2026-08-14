# -*- coding: utf-8 -*-
"""Unit tests for the classical-style guard view + modern-management-term
detection extension to the narrative purity validator."""
import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from novel_generator.architecture_runtime_slice import build_classical_style_guard_view

_purity_path = ROOT / "novel_generator" / "validators" / "narrative_purity_validator.py"
_spec = importlib.util.spec_from_file_location("npv_guard", _purity_path)
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)


# --- classical-style guard view ---


def test_guard_lists_all_flagged_modern_terms():
    out = build_classical_style_guard_view("## 136. x\n", 94, 94)
    for term in ["投资", "案例", "模型", "计算", "概率", "外挂", "脚本"]:
        assert term in out, f"missing {term}"


def test_guard_provides_classical_replacement():
    out = build_classical_style_guard_view("## 136. x\n", 94, 94)
    assert "下注" in out  # 投资 -> 下注
    assert "旧档" in out  # 案例/卷宗 -> 旧档
    assert "推演" in out  # 计算 -> 推演


def test_guard_applies_to_dialogue_too():
    out = build_classical_style_guard_view("## 136. x\n", 94, 94)
    assert "台词" in out and "对话" in out


def test_guard_carries_current_chapter():
    out = build_classical_style_guard_view("## 136. x\n", 250, 255)
    assert "250-255" in out


def test_guard_respects_max_chars():
    out = build_classical_style_guard_view("## 136. x\n", 94, 94, max_chars=200)
    assert len(out) <= 200


# --- narrative_purity_validator modern-management-term detection ---


def _result(text):
    return npv.validate_narrative_purity(text)


@pytest.mark.parametrize(
    "term",
    ["投资", "案例", "模型", "复核", "外挂", "脚本", "后门", "直播", "净收益"],
)
def test_purity_flags_modern_management_term(term):
    text = f"商青阙视他为研究对象，这是一次典型的{term}，他必须谨慎。"
    result = _result(text)
    assert not result["passed"], f"purity validator missed modern term '{term}'"


def test_purity_does_not_flag_classical_replacement():
    text = "商青阙视他为可托之人，下注于此，这桩旧档足以佐证。"
    result = _result(text)
    assert result["passed"], (
        f"purity validator falsely flagged classical replacements: {result.get('violations')}"
    )


def test_purity_flags_investment_in_dialogue():
    text = "“你不过是我的投资对象罢了。”商青阙冷声道。"
    result = _result(text)
    assert not result["passed"]
    assert any("投资" in str(v) for v in result.get("violations", []))
