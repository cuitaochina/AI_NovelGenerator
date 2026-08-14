# -*- coding: utf-8 -*-
"""Regression guard for the ch25 false-hard-gate-skip.

Root cause: quality_loop_controller.py appended hard_gate_llm_consistency
unconditionally whenever has_obvious_conflict returned True. A reviewer
self-declaring a conflict as a minor one was treated identically to a severe
conflict, so the chapter was skipped even though its score was well above
hard_reject_threshold and the only issue was cosmetic.

Contract: when the LLM consistency review reports ONLY minor conflicts, the
hard gate must NOT trigger. The chapter finalizes via max_iterations_reached,
NOT hard_gate_blocked. Severe conflicts must still hard-gate.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


_MINOR_CONFLICT_REVIEW = (
    "\u7ecf\u8be6\u7ec6\u6838\u5bf9\uff0c\u6574\u4f53\u5951\u5408\u5ea6\u6781\u9ad8\u3002\n"
    "\u4f46\u4ecd\u5b58\u5728\u4e00\u5904\u884c\u52a8\u8f68\u8ff9\u7684\u903b\u8f91\u8854\u63a5\u65ad\u88c2\u3002\n"
    "\u95ee\u9898\uff1a\u79e6\u662d\u91ce\u7684\u884c\u52a8\u8f68\u8ff9\u4e0e\u524d\u7f6e\u72b6\u6001\u603b\u7ed3\u5b58\u5728\u8f7b\u5fae\u51b2\u7a81\u3002\n"
    "\u539f\u56e0\uff1a\u524d\u6587\u6458\u8981\u8bb0\u8f7d\u4ed6\u524d\u5f80\u5c45\u6240\uff0c\u672c\u7ae0\u5374\u5728\u5e93\u9601\u76f8\u9047\u3002\n"
    "\u5efa\u8bae\u4fee\u590d\uff1a\u8865\u5145\u4e00\u4e24\u53e5\u8f6c\u573a\u8bf4\u660e\u3002\n"
)

_SEVERE_CONFLICT_REVIEW = (
    "\u95ee\u98981\uff1a\u89d2\u8272\u8bbe\u5b9a\u4e25\u91cd\u77db\u76fe\u3002\n"
    "\u8bc1\u636e\uff1a\u4e3b\u89d2\u4e0a\u4e00\u7ae0\u88ab\u65ad\u81c2\uff0c\u672c\u7ae0\u5374\u53cc\u624b\u6301\u5251\u6218\u6597\uff0c\u8bbe\u5b9a\u524d\u540e\u4e0d\u4e00\u81f4\u3002\n"
)


class _LowScoreAnalyzer:
    def analyze_content(self, content, chapter_num=0):
        s = 6.72
        return {
            "\u5267\u60c5\u8fde\u8d2f\u6027": s, "\u89d2\u8272\u4e00\u81f4\u6027": s,
            "\u5199\u4f5c\u8d28\u91cf": 7.0, "\u67b6\u6784\u9075\u5faa\u5ea6": s,
            "\u8bbe\u5b9a\u9075\u5faa\u5ea6": 5.5, "\u5b57\u6570\u8fbe\u6807\u7387": s,
            "\u60c5\u611f\u5f20\u529b": s, "\u7cfb\u7edf\u673a\u5236": s, "\u5b57\u6570": 5000,
            "\u7efc\u5408\u8bc4\u5206": s, "_llm_parse_failed": False,
        }


class _NoConflictChecker:
    def check_consistency(self, content, chapter_num):
        return []

    def update_facts(self, content, chapter_num):
        pass


class _StubAdapter:
    def invoke(self, prompt):
        body = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + ("\u91cd\u5199\u540e\u7684\u6b63\u6587\u5185\u5bb9\u3002" * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp, review_text):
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
            "force_critic_logging_each_iteration": False,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _LowScoreAnalyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = _NoConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    ctrl._run_llm_consistency_review = lambda content, chapter_num=0: review_text
    return ctrl


def test_minor_conflict_does_not_hard_gate_skip():
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, _MINOR_CONFLICT_REVIEW)
    initial = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + ("\u6b63\u6587\u5185\u5bb9\u6d4b\u8bd5\u3002" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    status = result.get("status", "")
    assert status != "hard_gate_blocked", (
        "minor-conflict chapter was hard-gate-skipped: status=" + repr(status)
    )
    assert not result.get("hard_gate_blocked", True), (
        "hard_gate_blocked must be False when all conflicts are minor"
    )
    assert status == "max_iterations_reached", (
        "expected max_iterations_reached, got " + repr(status)
    )


def test_severe_conflict_still_hard_gates():
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, _SEVERE_CONFLICT_REVIEW)
    initial = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + ("\u6b63\u6587\u5185\u5bb9\u6d4b\u8bd5\u3002" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    status = result.get("status", "")
    assert status == "hard_gate_blocked", (
        "severe conflict must hard-gate, got status=" + repr(status)
    )
    assert result.get("hard_gate_blocked") is True
