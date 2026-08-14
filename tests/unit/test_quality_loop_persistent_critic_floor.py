# -*- coding: utf-8 -*-
"""FIX-63: critic persistent floor prevents scorer re-inflation.

Scenario: the LLM scorer gives 9.0+ every iteration (prose-level inflation),
but the critic rejects with 4.0 every iteration (structural problems).
Without the persistent floor, the loop oscillates:
  iter0: scorer 9.1 -> critic rejects 4.0 -> clamp 4.5
  iter1: scorer 9.1 again -> clamp 4.5 -> never converges

With the persistent floor, the critic's 4.0 is remembered and applied every
iteration, so the loop sees a stable low score and stops faster.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


class _InflatedScorer:
    """Always returns 9.0+ regardless of content quality."""
    def analyze_content(self, content, chapter_num=0):
        return {
            "剧情连贯性": 9.2, "角色一致性": 9.0, "写作质量": 9.1,
            "架构遵循度": 9.0, "设定遵循度": 9.0, "字数达标率": 9.0,
            "情感张力": 9.0, "系统机制": 9.0, "字数": 5000,
            "综合评分": 9.1, "_llm_parse_failed": False,
        }


class _FloorRejectCritic:
    """Always rejects with score 4.0 (at the clamp floor)."""
    def critique_chapter(self, content, **kw):
        return {
            "rating": "Reject", "score": 4.0,
            "toxic_comment": "structural problems",
            "improvement_demand": "rewrite",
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
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _InflatedScorer()
    ctrl.critic_agent = _FloorRejectCritic()
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_persistent_critic_floor_prevents_scorer_inflation():
    """The critic's 4.0 rejection must clamp the score every iteration,
    not just the first. Without persistence, the scorer's 9.1 would
    re-inflate and the loop would never recognize the structural failure."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=4
    )
    status = result.get("status", "")
    # The chapter must NOT be finalized as success (scorer says 9.1 but
    # critic says 4.0 every time -> structural rejection).
    assert status != "success", (
        f"Chapter with persistent critic rejection (4.0) was finalized as "
        f"'success' despite scorer-critic calibration gap. Got status={status!r}"
    )
    # The final score should be clamped well below threshold
    final_score = result.get("final_score", result.get("best_score", 10.0))
    assert final_score < 7.0, (
        f"Persistent critic floor should clamp final score below 7.0. "
        f"Got final_score={final_score}"
    )
