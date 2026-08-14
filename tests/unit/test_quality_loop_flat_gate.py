# -*- coding: utf-8 -*-
"""FIX-FLAT-GATE: a clean peak must not be hard-gate-blocked by conflicts
introduced in a later, flat-scored (within 0.3) iteration.

Root cause (ch3 regression, 2026-07-20): iter5 reached 8.12 with a fully
clean consistency review. iter6/7 also scored ~8.12 (flat-tolerance) but
their rewrites introduced NEW hard-gate conflicts. The flat-promotion
branch overwrote _best_trigger_reasons with the dirty iteration's triggers,
so the post-loop hard gate blocked the clean finalized version and ch3 was
skipped (~1h of content lost).

Contract: when a chapter's best version was promoted from a CLEAN iteration
(no hard-gate reasons) and a later flat-scored iteration introduces hard-gate
reasons, the post-loop gate must evaluate the CLEAN best version's triggers,
not the dirty flat-promoted one. final_status must NOT be "hard_gate_blocked".
"""
import json
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _PeakThenDirtyAnalyzer:
    """iter0: 7.0 (rewrite) -> iter1: 8.12 clean peak -> iter2: 8.12 dirty.

    The scalar score is identical on iter1 and iter2 (flat, within 0.3),
    forcing the flat-promotion branch. The LLM consistency stub below makes
    iter1 clean and iter2 conflict-bearing.
    """
    _calls = 0
    _seq = [7.0, 8.12, 8.12, 8.12]

    def analyze_content(self, content, chapter_num=0):
        i = _PeakThenDirtyAnalyzer._calls
        _PeakThenDirtyAnalyzer._calls += 1
        s = self._seq[i] if i < len(self._seq) else self._seq[-1]
        return {
            "剧情连贯性": s, "角色一致性": s, "写作质量": s,
            "架构遵循度": s, "设定遵循度": s, "字数达标率": s,
            "情感张力": s, "系统机制": s, "字数": 5000,
            "综合评分": s, "_llm_parse_failed": False,
        }


_CLEAN_REVIEW = "无明显冲突。本章与设定、角色状态账本完全一致。"
_DIRTY_REVIEW = (
    "存在以下明显冲突：\n\n"
    "## 问题一：反派境界超出当前阶段战力设定\n"
    "**问题：** 孟獠为化婴境强者，但化婴境对应卷13-16，当前处于卷1。\n"
    "**原因：** 战力崩盘设定。\n"
    "**建议修复：** 下调境界至锻骨境。\n\n"
    "## 问题二：关键道具物理位置矛盾\n"
    "**问题：** 残片位置在右腿绑腿与胸口之间前后矛盾。\n"
    "**原因：** 物理位置不一致。\n"
    "**建议修复：** 统一为右腿绑腿。\n"
)


class _StubAdapter:
    def invoke(self, prompt):
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"],
             "revised_text": "第1章 测试\n\n" + ("重写正文内容。" * 500)},
            ensure_ascii=False,
        )


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai", "api_key": "sk", "base_url": "x",
        "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
        "timeout": 60, "default_quality_threshold": 8.5, "max_iterations": 5,
        "quality_policy": {
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
            "enable_llm_consistency_check": True,
            "consistency_hard_gate": True,
            "enable_timeline_check": False,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _PeakThenDirtyAnalyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_clean_peak_not_blocked_by_dirty_flat_promotion():
    """The clean peak's trigger_reasons must survive a dirty flat-promotion."""
    _PeakThenDirtyAnalyzer._calls = 0
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)

    # Drive _run_llm_consistency_review: clean on iter1 (the peak), dirty after.
    call_state = {"n": 0}

    def fake_review(content):
        call_state["n"] += 1
        # iter0 (7.0) and iter1 (8.12 peak) -> clean; iter2+ -> dirty
        return _CLEAN_REVIEW if call_state["n"] <= 2 else _DIRTY_REVIEW

    with patch.object(ctrl, "_run_llm_consistency_review", side_effect=fake_review):
        result = ctrl.execute_quality_loop(
            "第1章 测试\n\n" + ("正文内容测试。" * 900),
            chapter_num=1, threshold=8.5, max_iterations_override=4,
        )

    status = result.get("status", "")
    assert status != "hard_gate_blocked", (
        f"Clean 8.12 peak was hard-gate-blocked by a dirty flat-promoted "
        f"iteration. status={status!r}, reasons={result.get('hard_gate_reasons')}. "
        f"FIX-FLAT-GATE should preserve the clean peak's triggers."
    )
    # The finalized content is the best version; its gate must be clean.
    assert not result.get("hard_gate_blocked", True), (
        f"hard_gate_blocked must be False for a chapter whose best version "
        f"was clean. reasons={result.get('hard_gate_reasons')}"
    )


if __name__ == "__main__":
    test_clean_peak_not_blocked_by_dirty_flat_promotion()
    print("PASS: FIX-FLAT-GATE clean peak survives dirty flat-promotion")