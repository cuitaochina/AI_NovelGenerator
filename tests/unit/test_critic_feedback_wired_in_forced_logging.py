# -*- coding: utf-8 -*-
"""Regression: critic improvement_demand must reach the rewriter even when
the dimension score is below threshold (forced-logging mode) and the critic
rates the chapter "Pass".

Root cause (ch25 non-convergence, 9 iterations stuck at 6.72): when
overall_score < threshold, the quality loop enters forced logging mode
(quality_loop_controller.py else-branch around L1762). In that mode,
critic_feedback is only populated when the critic gives Reject or score<3.
When the critic gives Pass (e.g., score 8.5) with a non-empty
improvement_demand containing specific actionable fixes, that feedback is
DISCARDED.

Consequence: the rewriter receives only generic dimension-based instructions
(quantified_instructions dict), not the critic's specific fixes. The rewrite
produces 99-100% text change but doesn't address the actual problems the
scorer penalizes, so the score plateaus iteration after iteration.

Contract: when the critic returns a non-empty improvement_demand, that
feedback MUST be wired into the rewrite prompt so the rewriter can act on it.
"""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController

pytestmark = pytest.mark.unit


_IMPROVEMENT_DEMAND_MARKER = "DELETE_TRAILING_QUESTIONS_MARKER_42"


class _LowScoreAnalyzer:
    def analyze_content(self, content, chapter_num=0):
        s = 6.72
        return {
            "a_ju_qing": s, "b_jiao_se": s, "c_xie_zuo": 7.0,
            "d_jia_gou": s, "e_she_ding": 5.5, "f_zi_shu": s,
            "g_qing_gan": s, "h_xi_tong": s,
            "zi_shu": 5000, "zong_he": s, "_llm_parse_failed": False,
        }


class _PassCriticWithDemand:
    def critique_chapter(self, content, chapter_num, project_path, stage, iteration):
        return {
            "rating": "Pass",
            "score": 8.5,
            "toxic_comment": "test comment",
            "improvement_demand": _IMPROVEMENT_DEMAND_MARKER,
            "parse_failed": False,
        }


class _NoConflictChecker:
    def check_consistency(self, content, chapter_num):
        return []
    def update_facts(self, content, chapter_num):
        pass


class _RecordingAdapter:
    def __init__(self):
        self.prompts = []
    def invoke(self, prompt):
        self.prompts.append(prompt)
        body = "di yi zhang\n\n" + ("zhong xie hou." * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai",
        "api_key": "sk",
        "base_url": "x",
        "model_name": "m",
        "temperature": 0.7,
        "max_tokens": 4000,
        "timeout": 60,
        "default_quality_threshold": 8.5,
        "max_iterations": 2,
        "quality_policy": {
            "consistency_hard_gate": False,
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
            "force_critic_logging_each_iteration": True,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _LowScoreAnalyzer()
    ctrl.critic_agent = _PassCriticWithDemand()
    adapter = _RecordingAdapter()
    ctrl.llm_adapter = adapter
    ctrl.consistency_checker = _NoConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    ctrl._run_llm_consistency_review = lambda content, chapter_num=0: ""
    return ctrl, adapter


def test_critic_improvement_demand_reaches_rewrite_prompt(tmp_path):
    ctrl, adapter = _build_controller(str(tmp_path))
    initial = "di yi zhang\n\n" + ("zheng wen ce shi." * 900)
    ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=2
    )
    assert len(adapter.prompts) > 0, "no rewrite prompts were recorded"
    found = any(_IMPROVEMENT_DEMAND_MARKER in p for p in adapter.prompts)
    assert found, (
        "Critic gave improvement_demand marker but it did not appear in any "
        "rewrite prompt. Forced-logging mode is discarding actionable critic "
        "feedback, causing the loop to rewrite without specific guidance."
    )
