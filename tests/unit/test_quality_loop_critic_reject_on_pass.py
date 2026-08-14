# -*- coding: utf-8 -*-
"""FIX-55: critic rejection must block finalize-on-pass path.

Scenario: analyzer scores every version ABOVE threshold (no consistency hard
gate triggers), but the critic rejects with a score in the "gap zone" between
critic_floor_clamp_threshold (4.0) and critic_warning_floor (6.0). In this zone:
  - critic_floor_clamp does NOT fire (critic_score > 4.0), so overall_score
    stays above threshold
  - smoothing does NOT apply (best_score starts at 0 < threshold), so
    critic_smoothed_pass stays False
  - BUT the success path returns status="success" regardless of critic_pass

This is a real bypass: a chapter the critic firmly rejects (rating=Reject,
score=5.0 < threshold) gets finalized as "success" if the scalar analyzer
score happens to be high enough.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


class _HighScoreAnalyzer:
    """Scores everything well above threshold so the critic is consulted."""
    def analyze_content(self, content, chapter_num=0):
        return {"剧情连贯性": 9.2, "角色一致性": 9.0, "写作质量": 9.1,
                "架构遵循度": 9.0, "设定遵循度": 9.0, "字数达标率": 9.0,
                "情感张力": 9.0, "系统机制": 9.0, "字数": 5000,
                "综合评分": 9.1, "_llm_parse_failed": False}


class _GapRejectCritic:
    """Rejects with score 5.0 - in the gap between clamp (4.0) and floor (6.0)."""
    def critique_chapter(self, content, **kw):
        return {"rating": "Reject", "score": 5.0, "toxic_comment": "OOC",
                "improvement_demand": "fix", "parse_failed": False}


class _RewriteAdapter:
    def invoke(self, prompt):
        import json
        body = "第1章 测试\n\n" + ("优质重写后的正文内容。" * 700)
        return json.dumps({"change_log": ["x"], "self_check": ["y"],
                           "revised_text": body}, ensure_ascii=False)


def _build_controller(tmp):
    cfg = {"interface_format": "openai", "api_key": "sk", "base_url": "x",
           "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
           "timeout": 60, "default_quality_threshold": 8.5, "max_iterations": 3}
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _HighScoreAnalyzer()
    ctrl.critic_agent = _GapRejectCritic()
    ctrl.llm_adapter = _RewriteAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_critic_rejection_blocks_finalize_on_pass():
    """A chapter scoring >= threshold but rejected by the critic must not be
    finalized as status='success'. The critic rejection must force another
    iteration."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    status = result.get("status", "")
    assert status != "success", (
        f"Chapter rejected by critic was finalized as 'success' despite score "
        f">= threshold. Critic rejection must block the pass-path exit. "
        f"Got status={status!r}"
    )
    # It should have iterated at least twice (not exited on iteration 0)
    assert result.get("iterations", 0) >= 1, (
        f"Loop should have continued past iteration 0 when critic rejected. "
        f"Got iterations={result.get('iterations')}"
    )
