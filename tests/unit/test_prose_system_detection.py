# -*- coding: utf-8 -*-
"""FIX-PROSE-SYSTEM: detect prose-level system-as-detection-tool references.

Root cause (ch25): the LLM generates narrative-level system feedback for
non-protagonist characters even when blueprints say "无新增机制" and the
generation prompt has explicit bans. The sanitizer strips panel UI tokens
(经验值+N, 经验池：N/N) but cannot remove prose-level "系统在她...震"
references without destroying the sentence. These survive into the scorer,
which correctly flags 系统机制=2.0, but the purity validator passes (0
violations), so the rewrite loop never gets specific line-level targets.

This test verifies the purity validator now detects these prose-level
system-detection patterns so they flow into rewrite feedback as concrete
targets.

False-positive guard: the protagonist's system is always called 命轨残篇 /
残碑系统 / 天书残石 in the actual prose, never bare 系统. These patterns use
negative lookbehind to exclude protagonist system names.
"""
from __future__ import annotations

import importlib.util
import pathlib

_spec = importlib.util.spec_from_file_location(
    "npv_prose",
    str(
        pathlib.Path(__file__).resolve().parents[2]
        / "novel_generator"
        / "validators"
        / "narrative_purity_validator.py"
    ),
)
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)


def _result(text):
    return npv.validate_narrative_purity(text)


# --- Regression: ch25-style prose-level system references must be caught ---

PROSE_SYSTEM_SAMPLES = [
    "系统在她确认这一点的瞬间又震了一下。",
    "系统给出的核验方向与她自己的判断完全吻合。",
    "系统会替她在毫秒之间完成交叉核验。",
    "三阶系统就已经在一寸距离上捕捉到了远超寻常的信息密度。",
    "系统就已经在一寸之外开始预扫描了。",
    "系统确认它与史官院最深层的密档体例高度近似。",
    "系统在她脑海中再次震颤。",
    "系统给出的最后一条分析安静地浮在意识边缘。",
]


def test_prose_system_detection_catches_ch25_patterns():
    """Each ch25-style prose-level system reference must be caught."""
    for sample in PROSE_SYSTEM_SAMPLES:
        r = _result(sample)
        assert not r["passed"], (
            f"Expected violation for: {sample!r}, got passed=True"
        )


def test_prose_system_detection_reports_meaningful_violations():
    """Violations should mention the system-as-tool pattern."""
    text = "系统给出的核验方向与她自己的判断完全吻合。系统会替她完成交叉核验。"
    r = _result(text)
    assert not r["passed"]
    assert r["total"] >= 2, f"Expected >=2 violations, got {r['total']}"


# --- False-positive guard: protagonist system prose must still pass ---

PROTAGONIST_SYSTEM_SAMPLES = [
    "命轨残篇在他试图回忆的那一瞬又捕捉到了识海波动。",
    "残碑系统在他掌心微微发热，经脉中真炁流转。",
    "天书残石浮出淡淡字迹，丈、息、时辰的度量清晰可辨。",
]


def test_protagonist_system_prose_not_false_positive():
    """Protagonist system references (命轨残篇/残碑系统/天书残石) must pass."""
    for sample in PROTAGONIST_SYSTEM_SAMPLES:
        r = _result(sample)
        assert r["passed"], (
            f"False positive on protagonist prose: {sample!r} -> {r['violations']}"
        )


def test_clean_prose_without_system_still_passes():
    """Normal prose without any system reference must pass."""
    text = "烛火将她的影子压在纸面上，指尖划过承平七年的条目，墨色偏冷。"
    assert _result(text)["passed"]