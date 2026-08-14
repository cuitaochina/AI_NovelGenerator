# -*- coding: utf-8 -*-
"""State-accumulation test for the surgical-rewrite convergence fix.

Drives the real execute_quality_loop with a stub adapter and verifies:
  1. _preserved_strengths accumulates dims scoring >= 7.5 across iterations.
  2. _persistent_fixes accumulates dims scoring < 7.5 across iterations.

This proves the convergence mechanism is wired end-to-end: each iteration's
scoring feeds the next iteration's prompt constraints, so fixes accumulate
instead of getting overwritten by the next rewrite.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _MixedScoreAnalyzer:
    def analyze_content(self, content, chapter_num=0):
        return {
            "剧情连贯性": 8.0,
            "角色一致性": 8.0,
            "写作质量": 8.0,
            "架构遵循度": 8.0,
            "设定遵循度": 5.5,
            "字数达标率": 8.0,
            "情感张力": 8.0,
            "系统机制": 4.0,
            "字数": 5000,
            "综合评分": 7.0,
            "_llm_parse_failed": False,
        }


class _NoConflictChecker:
    def check_consistency(self, content, chapter_num):
        return []

    def update_facts(self, content, chapter_num):
        pass


class _CapturingAdapter:
    def __init__(self):
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        body = "第1章 测试\n\n" + ("重写后的正文。" * 700)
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
        "max_iterations": 3,
        "quality_policy": {
            "consistency_hard_gate": False,
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
            "force_critic_logging_each_iteration": False,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _MixedScoreAnalyzer()
    ctrl.critic_agent = None
    adapter = _CapturingAdapter()
    ctrl.llm_adapter = adapter
    ctrl.polish_adapter = adapter
    ctrl.consistency_checker = _NoConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    ctrl._run_llm_consistency_review = lambda content, chapter_num=0: ""
    return ctrl, adapter


def test_preserved_strengths_accumulate_across_iterations():
    tmp = tempfile.mkdtemp()
    ctrl, _ = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文测试。" * 900)
    ctrl.execute_quality_loop(initial, chapter_num=1, threshold=8.5, max_iterations_override=3)
    assert "写作质量" in ctrl._preserved_strengths, (
        "strong dim missing: " + repr(ctrl._preserved_strengths)
    )
    assert "情感张力" in ctrl._preserved_strengths


def test_persistent_fixes_accumulate_across_iterations():
    tmp = tempfile.mkdtemp()
    ctrl, _ = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文测试。" * 900)
    ctrl.execute_quality_loop(initial, chapter_num=1, threshold=8.5, max_iterations_override=3)
    assert "系统机制" in ctrl._persistent_fixes, (
        "weak dim missing: " + repr(ctrl._persistent_fixes)
    )
    assert "设定遵循度" in ctrl._persistent_fixes


def test_strengths_block_appears_in_later_prompts():
    tmp = tempfile.mkdtemp()
    ctrl, adapter = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文测试。" * 900)
    ctrl.execute_quality_loop(initial, chapter_num=1, threshold=8.5, max_iterations_override=3)
    assert any("已达标维度" in p for p in adapter.prompts), "no preserve-strengths block"
    assert any("已修复项" in p for p in adapter.prompts), "no persistent-fixes block"
