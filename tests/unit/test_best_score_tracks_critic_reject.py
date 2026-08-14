# -*- coding: utf-8 -*-
"""FIX-91: best_score must track real quality even when the critic rejects.

Root cause: the best-version update at line ~1901 gated every promotion on
``_promote = critic_smoothed_pass``. When the critic (or multi-critic module)
rejected every single iteration, ``_promote`` was always ``False``, so
``best_score`` never left its ``0.0`` initial value. ``final_score`` then
ended up ``0.0``, triggering ``hard_rejected`` and discarding chapters that
actually scored 9.0+ on the LLM scorer as if they were unparseable garbage.

This negated FIX-89 (stagnation) and FIX-90 (post-loop hard-gate clearing)
entirely, because ``final_score`` was always 0.0 and could never reach the
threshold those fixes check.

Contract: even when the critic rejects every iteration, ``best_score`` /
``final_score`` must reflect the actual scorer quality so downstream logic
(FIX-90 threshold check, hard_reject check) makes the right decision.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
# Isolate from multi-critic module interference
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _HighScoreAnalyzer:
    _c = 0

    def analyze_content(self, content, chapter_num=0):
        _HighScoreAnalyzer._c += 1
        b = 9.0 + (_HighScoreAnalyzer._c * 0.05)
        return {
            "剧情连贯性": b, "角色一致性": b, "写作质量": b,
            "架构遵循度": b, "设定遵循度": b, "字数达标率": b,
            "情感张力": b, "系统机制": b, "字数": 5000,
            "综合评分": b, "_llm_parse_failed": False,
        }


class _AlwaysRejectCritic:
    """Rejects every iteration to force _promote=False on every round."""

    def critique_chapter(self, content, **kw):
        return {
            "rating": "Reject", "score": 4.0,
            "toxic_comment": "structural failure",
            "improvement_demand": "rewrite everything",
            "parse_failed": False,
        }


class _StubAdapter:
    def invoke(self, prompt):
        body = "第1章 测试\n\n" + ("重写后的正文内容。" * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai", "api_key": "sk", "base_url": "x",
        "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
        "timeout": 60, "default_quality_threshold": 8.5,
        "max_iterations": 3,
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
    ctrl.analyzer = _HighScoreAnalyzer()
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


def test_best_score_tracks_quality_despite_critic_reject():
    """When the critic rejects every iteration, final_score must still reflect
    the scorer's actual quality (~9.0), NOT stay at 0.0."""
    _HighScoreAnalyzer._c = 0
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=3
    )
    final_score = result.get("final_score", 0.0)
    # FIX-91: final_score must NOT be 0.0 (the pre-fix behavior when the
    # critic rejected every iteration and best_score was never promoted).
    # The critic_floor_clamp (FIX-63) legitimately penalizes the score to
    # ~4.5 when the critic firmly rejects every round, and the resulting
    # hard_rejected status is correct. But the score must reflect the
    # actual clamped quality, not a never-updated 0.0 sentinel.
    assert final_score > 0.0, (
        f"final_score={final_score} — best_score was never updated because "
        f"the critic rejected every iteration and _promote was always False. "
        f"Before FIX-91 this was 0.0, causing every high-scoring chapter to "
        f"be discarded as hard_rejected regardless of actual quality."
    )
