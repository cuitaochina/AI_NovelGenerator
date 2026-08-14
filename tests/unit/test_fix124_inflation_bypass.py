# -*- coding: utf-8 -*-
"""Regression: FIX-124 inflation guardrail recalibrates a draft whose
dimensions ALL sit in [8.5, 9.8] down to [6.0, 8.0]. Such a draft cleared the
raw 8.5 quality bar by definition (every dim >= 8.5), but the recalibrated
composite (<= 8.0) could never reach the 8.5 success threshold, so ceiling-
level drafts (ch13 best-of-N raw 8.28, DS cross-score 8.0+) were mislabeled
~6.0 and burned max_iterations / hard_gate_blocked instead of finalizing.

FIX-124-BYPASS: when _inflation_guard_applied is set, the loop treats the
draft as having met the quality bar (it has, on the raw scale) and finalizes
as "success" whenever no real hard gate blocks it. The independent critic
gate remains the safety net.

This drives execute_quality_loop with a stub analyzer that returns
recalibrated (post-guard) dimensions below threshold plus the flag, and
asserts the chapter finalizes as "success". A control case with the SAME low
dimensions but WITHOUT the flag must NOT finalize as success (proves the flag
is decisive, not the low score).
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc

_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController  # noqa: E402

# Canonical weighted dimension names (chapter_quality_analyzer.DIMENSION_WEIGHTS).
# Recalibrated (post-guard) values: every dim ~7.0 -> weighted ~7.0 < threshold
# 8.5. On the RAW scale these were 8.6-9.0 (a genuine ceiling-level draft);
# the guard compressed them. The flag marks that compression happened.
_RECALIBRATED_DIMS = {
    "\u60c5\u611f\u5f20\u529b": 7.2,   # 情感张力
    "\u5199\u4f5c\u8d28\u91cf": 6.9,   # 写作质量
    "\u89d2\u8272\u4e00\u81f4\u6027": 7.1,  # 角色一致性
    "\u5267\u60c5\u8fde\u8d2f\u6027": 7.0,  # 剧情连贯性
    "\u7cfb\u7edf\u673a\u5236": 7.0,   # 系统机制
    "\u8bbe\u5b9a\u9075\u5faa\u5ea6": 7.0,  # 设定遵循度
    "\u67b6\u6784\u9075\u5faa\u5ea6": 7.0,  # 架构遵循度
    "\u5b57\u6570\u8fbe\u6807\u7387": 7.0,  # 字数达标率
    "\u5b57\u6570": 5000,              # 字数
    "\u7efc\u5408\u8bc4\u5206": 7.0,   # 综合评分
}


class _InflationGuardAnalyzer:
    """Returns recalibrated (post-FIX-124) dimensions + the guard flag.

    This is exactly what the loop observes for a draft that tripped the
    inflation guard: composite < threshold, with _inflation_guard_applied.
    """

    def __init__(self, with_flag=True):
        self._with_flag = with_flag

    def analyze_content(self, content, chapter_num=0):
        out = dict(_RECALIBRATED_DIMS)
        out["_llm_parse_failed"] = False
        if self._with_flag:
            out["_inflation_guard_applied"] = True
        return out


class _NoConflictChecker:
    def check_consistency(self, content, chapter_num):
        return []

    def update_facts(self, content, chapter_num):
        pass


class _StubAdapter:
    """Returns a long-enough rewrite so word-count gates never fire."""

    def invoke(self, prompt):
        body = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + ("\u91cd\u5199\u540e\u7684\u6b63\u6587\u5185\u5bb9\u3002" * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp, with_flag=True):
    cfg = {
        "interface_format": "openai",
        "api_key": "sk",
        "base_url": "x",
        "model_name": "m",
        "temperature": 0.7,
        "max_tokens": 4000,
        "timeout": 60,
        "default_quality_threshold": 8.5,
        "max_iterations": 3,
        "quality_policy": {
            "consistency_hard_gate": True,
            "enable_llm_consistency_check": True,
            "enable_timeline_check": False,
            "timeline_hard_gate": False,
            "continuity_hard_gate": False,
            "cultivation_hard_gate": False,
            "word_count_hard_gate": True,
            "romance_hard_gate": False,
            "critic_hard_gate": True,
            "force_critic_logging_each_iteration": False,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _InflationGuardAnalyzer(with_flag=with_flag)
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = _NoConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    ctrl._run_llm_consistency_review = lambda content, chapter_num=0: ""
    return ctrl


_INITIAL = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + ("\u6b63\u6587\u5185\u5bb9\u6d4b\u8bd5\u3002" * 900)


def test_inflation_guarded_draft_finalizes_as_success():
    """A draft that tripped FIX-124 (all raw dims >= 8.5) has, by definition,
    cleared the quality bar. The recalibrated composite (~7.0 < 8.5) must NOT
    block finalization -> status "success", not max_iterations/blocked."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, with_flag=True)
    result = ctrl.execute_quality_loop(
        _INITIAL, chapter_num=1, threshold=8.5, max_iterations_override=3,
        target_word_count=4000,
    )
    status = result.get("status", "")
    assert status == "success", (
        "guard-fired ceiling draft must finalize as success, got " + repr(status)
        + " | final_score=" + repr(result.get("final_score"))
        + " | triggers=" + repr(result.get("hard_gate_reasons"))
    )
    assert not result.get("hard_gate_blocked", True)


def test_same_low_score_without_flag_does_not_finalize():
    """Control: identical recalibrated dims (~7.0) but NO guard flag. There is
    no raw-scale pass to honor, so the loop must NOT report success (proves the
    flag is decisive and we did not just lower the bar globally)."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, with_flag=False)
    result = ctrl.execute_quality_loop(
        _INITIAL, chapter_num=1, threshold=8.5, max_iterations_override=3,
        target_word_count=4000,
    )
    status = result.get("status", "")
    assert status != "success", (
        "below-threshold draft without the guard flag must not finalize as "
        "success, got " + repr(status)
    )


def test_bypass_present_at_both_sites():
    """Static guard: the bypass must exist at the trigger site and the success
    gate so it cannot be silently removed."""
    path = os.path.join(
        os.path.dirname(__file__), "..", "..",
        "novel_generator", "quality_loop_controller.py",
    )
    src = open(path, encoding="utf-8").read()
    # trigger site: must not add score_below_threshold when guard fired
    assert 'not scores.get("_inflation_guard_applied")' in src, (
        "FIX-124-BYPASS missing at trigger site (score_below_threshold)"
    )
    # success site: must honor the guard flag
    assert "_guard_passed" in src and (
        "overall_score >= threshold or _guard_passed" in src
    ), "FIX-124-BYPASS missing at success gate"


if __name__ == "__main__":
    import unittest

    unittest.main(verbosity=2)
