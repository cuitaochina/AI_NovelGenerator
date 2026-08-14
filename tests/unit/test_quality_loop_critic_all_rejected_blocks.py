# -*- coding: utf-8 -*-
"""FIX-65: critic all-iterations-rejected must block finalization.

When the critic rejects every iteration and the loop exits at max_iterations,
the final_score penalty must NOT be clamped to keep the score at exactly
hard_reject_threshold. The fix applies the full penalty so final_score drops
below hard_reject_threshold, triggering the hard_rejected status. This blocks
finalization via the P1-D defense in generation_handlers.py.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


class _MidScoreAnalyzer:
    """Scores at 6.0 — above hard_reject_threshold (5.0) but below quality
    threshold (8.5), so the loop runs multiple iterations."""
    def analyze_content(self, content, chapter_num=0):
        return {
            "剧情连贯性": 6.0, "角色一致性": 6.0, "写作质量": 6.0,
            "架构遵循度": 6.0, "设定遵循度": 6.0, "字数达标率": 6.0,
            "情感张力": 6.0, "系统机制": 6.0, "字数": 5000,
            "综合评分": 6.0, "_llm_parse_failed": False,
        }


class _AlwaysRejectCritic:
    """Always rejects with score 4.0."""
    def critique_chapter(self, content, **kw):
        return {
            "rating": "Reject", "score": 4.0,
            "toxic_comment": "structural failure",
            "improvement_demand": "rewrite everything",
            "parse_failed": False,
        }


class _StubAdapter:
    def invoke(self, prompt):
        import json
        body = "第1章 测试\n\n" + ("重写后的正文内容。" * 700)
        return json.dumps({
            "change_log": ["x"], "self_check": ["y"],
            "revised_text": body,
        }, ensure_ascii=False)


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai", "api_key": "sk", "base_url": "x",
        "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
        "timeout": 60, "default_quality_threshold": 8.5,
        "max_iterations": 4,
        "quality_policy": {
            "force_critic_logging_each_iteration": True,
            "consistency_hard_gate": False,
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _MidScoreAnalyzer()
    ctrl.critic_agent = _AlwaysRejectCritic()
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_critic_all_rejected_blocks_finalization():
    """When the critic rejects every iteration, the chapter must NOT be
    finalized. The full penalty must drop final_score below
    hard_reject_threshold, triggering hard_rejected status."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=4
    )
    status = result.get("status", "")
    final_score = result.get("final_score", 10.0)
    # The status must be hard_rejected or hard_gate_blocked — anything that
    # triggers the P1-D finalize-block in generation_handlers.py.
    assert status in ("hard_rejected", "hard_gate_blocked"), (
        f"Critic rejected every iteration but status={status!r} — "
        f"chapter would be finalized despite structural rejection."
    )
    assert final_score < 5.0, (
        f"final_score must drop below 5.0 when critic rejects all iterations. "
        f"Got final_score={final_score}"
    )
