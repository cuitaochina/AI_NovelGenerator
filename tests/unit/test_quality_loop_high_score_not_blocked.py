# -*- coding: utf-8 -*-
"""FIX-90: high-scoring chapters must not be blocked by stale hard-gate triggers.

Root cause: after the quality loop exhausted max_iterations, the post-loop code
recomputed ``hard_gate_blocked`` from the LAST iteration's trigger_reasons. A
chapter whose final_score was 9.0+ (well above the 8.5 threshold) was still
marked ``hard_gate_blocked`` if its final iteration triggered any hard gate
(e.g. ``hard_gate_rule_conflict``). The P1-D defense in
generation_handlers.py then skipped finalization, leaving every chapter as an
unpolished draft.

Contract: when ``final_score >= default_quality_threshold``, the hard-gate
block must be cleared so the chapter can be finalized. The hard gate triggers
were issues the loop was actively iterating on; they are not blockers when the
content itself scored above threshold.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
# Isolate FIX-90: prevent the multi-critic module from running so the test
# exercises the post-loop hard-gate decision logic directly.
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _HighScoreAnalyzer:
    """Always scores >= threshold so the loop enters the success-check branch,
    but never improves enough to trigger a stagnation early-stop."""
    _counter = 0

    def analyze_content(self, content, chapter_num=0):
        _HighScoreAnalyzer._counter += 1
        base = 9.0 + (_HighScoreAnalyzer._counter * 0.05)  # slight increase
        return {
            "剧情连贯性": base, "角色一致性": base, "写作质量": base,
            "架构遵循度": base, "设定遵循度": base, "字数达标率": base,
            "情感张力": base, "系统机制": base, "字数": 5000,
            "综合评分": base, "_llm_parse_failed": False,
        }


class _AlwaysConflictChecker:
    """Always reports a high-severity conflict -> hard_gate_rule_conflict."""

    def check_consistency(self, content, chapter_num):
        return [{"severity": "high", "rule": "test_conflict", "message": "test high-severity conflict"}]

    def update_facts(self, content, chapter_num):
        pass


class _LowScoreAnalyzer:
    """Always scores below threshold (and above hard_reject)."""

    def analyze_content(self, content, chapter_num=0):
        return {
            "剧情连贯性": 6.5, "角色一致性": 6.5, "写作质量": 6.5,
            "架构遵循度": 6.5, "设定遵循度": 6.5, "字数达标率": 6.5,
            "情感张力": 6.5, "系统机制": 6.5, "字数": 5000,
            "综合评分": 6.5, "_llm_parse_failed": False,
        }


class _StubAdapter:
    """Returns a minimal rewrite so the loop can iterate."""

    def invoke(self, prompt):
        body = "第1章 测试\n\n" + ("重写后的正文内容。" * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp, analyzer):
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
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
            "force_critic_logging_each_iteration": False,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = analyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = _AlwaysConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_high_score_not_blocked_by_hard_gate():
    """A chapter scoring >= threshold must be finalized even if its last
    iteration triggered a hard gate."""
    _HighScoreAnalyzer._counter = 0
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, _HighScoreAnalyzer)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    status = result.get("status", "")
    final_score = result.get("final_score", 0.0)
    assert final_score >= 8.5, (
        f"Expected final_score >= 8.5, got {final_score}"
    )
    assert status != "hard_gate_blocked", (
        f"High-scoring chapter (final_score={final_score}) was blocked by "
        f"stale hard-gate triggers — status={status!r}. FIX-90 should clear "
        f"the block when final_score >= threshold."
    )
    assert not result.get("hard_gate_blocked", True), (
        "hard_gate_blocked must be False for high-scoring chapters"
    )


def test_low_score_still_blocked_by_hard_gate():
    """A chapter below threshold that triggers hard gates must still be blocked
    so it does not finalize as a low-quality draft."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, _LowScoreAnalyzer)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    status = result.get("status", "")
    final_score = result.get("final_score", 0.0)
    assert final_score < 8.5, (
        f"Sanity check failed: expected final_score < 8.5, got {final_score}"
    )
    assert status == "hard_gate_blocked", (
        f"Low-scoring chapter (final_score={final_score}) with hard-gate "
        f"triggers must be blocked — got status={status!r}"
    )
    assert result.get("hard_gate_blocked") is True, (
        "hard_gate_blocked must remain True for below-threshold chapters"
    )
