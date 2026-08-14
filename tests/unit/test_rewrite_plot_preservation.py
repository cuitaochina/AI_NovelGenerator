from __future__ import annotations
from typing import cast
from unittest.mock import patch
from novel_generator.quality_loop_controller import QualityLoopController


def _make_controller() -> QualityLoopController:
    """Build a controller via object.__new__ without running __init__."""
    return cast(QualityLoopController, cast(object, object.__new__(QualityLoopController)))


def _make_full_controller() -> QualityLoopController:
    """Controller with the minimal attrs _generate_improvement_plan touches."""
    c = _make_controller()
    c.novel_path = "."               # real-ish path; architecture file absent -> ""
    c._tried_dimensions = []
    c._current_chapter = 99
    c.policy = type("P", (), {"severe_threshold_offset": 1.5})()
    c._last_round_score_info = {}
    c.consistency_checker = None
    c.density_checker = None
    c.hook_tracker = None
    c.thread_tracker = None
    c.voice_tracker = None
    return c


def test_plain_plan_preserves_plot():
    controller = _make_controller()
    instr = controller._plot_preservation_instruction("提升情感张力与写作质量")
    assert "严格保留原有剧情" in instr
    assert "结构冲突定向修正" not in instr


def test_structural_conflict_plan_permits_targeted_correction():
    controller = _make_controller()
    instr = controller._plot_preservation_instruction("【🔴 一致性问题·二次验证未通过】以下矛盾在上一轮优化后仍然存在，本轮必须优先修正：\n- ⚠️【未修正】角色复活")
    assert "结构冲突定向修正" in instr
    assert "必须逐条修复" in instr
    assert "核心事件结论" in instr


def test_llm_consistency_hard_conflict_marker_triggers_correction():
    controller = _make_controller()
    instr = controller._plot_preservation_instruction("【LLM深度一致性审校·硬冲突】以下设定冲突必须在本次重写中逐条修复")
    assert "结构冲突定向修正" in instr


def test_opening_anchor_drift_marker_triggers_correction():
    controller = _make_controller()
    instr = controller._plot_preservation_instruction("开篇锚点漂移: 未覆盖人物锚点(秦昭野、阿九)")
    assert "结构冲突定向修正" in instr


def test_empty_plan_defaults_to_preserve():
    controller = _make_controller()
    assert "严格保留原有剧情" in controller._plot_preservation_instruction("")
    assert "严格保留原有剧情" in controller._plot_preservation_instruction(None)  # type: ignore[arg-type]


# --- Flag-driven (authoritative) path ---------------------------------------

def test_flag_forces_correction_even_when_plan_has_no_markers():
    """The explicit flag is authoritative: a plan with NO conflict markers must
    still switch to structural-correction mode when the call site set the flag.

    This is the core robustness fix: previously the mode depended on the
    diagnosis LLM rephrasing the plan to keep the markers, which is fragile.
    """
    controller = _make_controller()
    # Plan text has zero conflict markers, but the flag says structural conflict.
    instr = controller._plot_preservation_instruction("将情感张力从6分提升至8分，增加高潮冲突。", structural_conflict=True)
    assert "结构冲突定向修正" in instr
    assert "严格保留原有剧情" not in instr


def test_flag_false_with_markers_still_corrects_via_fallback():
    """When the flag is False but markers survive in the plan text, the
    defensive marker scan still triggers correction (fallback preserved)."""
    controller = _make_controller()
    instr = controller._plot_preservation_instruction("【硬冲突】设定矛盾未修正", structural_conflict=False)
    assert "结构冲突定向修正" in instr


# --- Improvement-plan no-crash guarantee ------------------------------------

def test_generate_improvement_plan_does_not_crash_without_full_init():
    """_generate_improvement_plan must degrade gracefully when invoked on a
    controller that was not fully initialized (missing novel_path / guardrail
    file), returning a string instead of raising AttributeError.
    """
    controller = _make_full_controller()
    scores = {"情感张力": 5.0}
    with patch.object(QualityLoopController, "_invoke_with_boost", return_value="诊断结果: 增加冲突。"):
        result = controller._generate_improvement_plan(scores, "第一章 正文内容。", chapter_num=1)
    assert isinstance(result, str)
