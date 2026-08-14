# -*- coding: utf-8 -*-
"""Regression: the length-overshoot clamp must honor the user's "字数从宽"
(word-count leniency) policy. The OLD config killed ceiling drafts purely on
length: compress_threshold = target * 1.25 and a >= 1.5 ratio clamped the
score to 6.0. A genuinely good 2.5x-target chapter (wxhyj ch13: 8436 CJK chars
vs target 4000 -> ratio 1.69 under the old 1.25x ceiling) was dragged from a
clean ~8.2 down to 6.0 and burned max_iterations.

NEW policy (字数从宽, 字数权重小):
  - compress_threshold = target * 2.0  (was 1.25)
  - ratio >= 2.5 (>= 5x target, egregious)        -> cap 6.0
  - ratio >= 1.5 (>= 3x target, clearly bloated)  -> cap 7.5
  - ratio <  1.5 (2.0x-3.0x target, generous)     -> NO cap, feedback only

This drives execute_quality_loop with a stub analyzer returning a clean 9.0
composite (all weighted dims 9.0; 字数达标率 set low to dodge the FIX-124
inflation guard, which only fires when EVERY dim clusters in [8.5, 9.8]).
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc  # noqa: E402

_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController  # noqa: E402

# Weighted dims all 9.0 -> composite 9.0 (>= 8.5 threshold). 字数达标率 carries
# weight 0 and is set to 5.0 so min(dims)=5.0 < 8.5, which keeps the FIX-124
# inflation guard from firing (it requires lo>=8.5 AND hi<=9.8 AND spread<=1.5).
_HIGH_DIMS = {
    "情感张力": 9.0,    # weight .30
    "写作质量": 9.0,    # weight .25
    "角色一致性": 9.0,  # weight .25
    "剧情连贯性": 9.0,  # weight .05
    "系统机制": 9.0,    # weight .05
    "设定遵循度": 9.0,  # weight .05
    "架构遵循度": 9.0,  # weight .05
    "字数达标率": 5.0,  # weight .00  (low -> dodges inflation guard)
    "综合评分": 9.0,
}


class _HighScoreAnalyzer:
    """Always returns a clean 9.0 composite, never tripping the guard."""

    def analyze_content(self, content, chapter_num=0):
        out = dict(_HIGH_DIMS)
        out["_llm_parse_failed"] = False
        return out


class _NoConflictChecker:
    def check_consistency(self, content, chapter_num):
        return []

    def update_facts(self, content, chapter_num):
        pass


class _StubAdapter:
    """Returns benign rewritten prose. ``body_chars`` controls the rewrite
    length so the egregious-backstop test can keep drafts long across iters."""

    def __init__(self, body_chars=6000):
        self._body_chars = body_chars

    def invoke(self, prompt):
        unit = "正文内容测试"  # 6 CJK chars
        n = max(1, self._body_chars // len(unit))
        body = "第1章 测试\n\n" + (unit * n)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp, body_chars=6000):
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
            "enable_compression": False,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _HighScoreAnalyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter(body_chars=body_chars)
    ctrl.consistency_checker = _NoConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    ctrl._run_llm_consistency_review = lambda content, chapter_num=0: ""
    return ctrl


def _draft(cjk_chars):
    """Build a draft with an exact CJK-ideograph count (count_chapter_words
    only counts [\\u4e00-\\u9fff])."""
    unit = "正文内容测试"  # 6 CJK chars
    n = max(1, cjk_chars // len(unit))
    return "第1章 测试\n\n" + (unit * n)


def test_lenient_overshoot_not_clamped():
    """A 2.5x-target draft (10800 CJK vs target 4000 -> ratio 1.35 under the
    2.0x ceiling) must finalize as success at its honest 9.0, NOT be clamped
    to 6.0/7.5. Under the old 1.25x ceiling this ratio was 2.16 -> capped 6.0.
    """
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, body_chars=6000)
    result = ctrl.execute_quality_loop(
        _draft(10800), chapter_num=1, threshold=8.5,
        max_iterations_override=3, target_word_count=4000,
    )
    assert result.get("status") == "success", (
        "lenient 2.5x draft must finalize as success, got "
        + repr(result.get("status"))
        + " | final_score=" + repr(result.get("final_score"))
    )
    assert result.get("final_score", 0) >= 8.5, (
        "lenient draft score must not be length-clamped below threshold, got "
        + repr(result.get("final_score"))
    )


def test_egregious_overshoot_still_capped():
    """Control: a 5.4x-target draft (21600 CJK -> ratio 2.7 >= 2.5) must stay
    capped to 6.0 and NOT finalize as success, even with a clean 9.0 analyzer.
    The adapter keeps rewrites long so the cap bites every pass. Proves the
    fix relaxed the clamp rather than disabling length control entirely."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp, body_chars=21600)
    result = ctrl.execute_quality_loop(
        _draft(21600), chapter_num=1, threshold=8.5,
        max_iterations_override=2, target_word_count=4000,
    )
    assert result.get("status") != "success", (
        "egregious 5x+ draft must not finalize as success, got "
        + repr(result.get("status"))
        + " | final_score=" + repr(result.get("final_score"))
    )
    assert result.get("final_score", 10) <= 6.5, (
        "egregious draft must be capped near 6.0, got "
        + repr(result.get("final_score"))
    )


def test_lenient_tiers_present_in_source():
    """Static guard: the relaxed ceiling and three-tier clamp must be in place
    so they cannot be silently reverted to the old 1.25x / hard-6.0 behavior."""
    path = os.path.join(
        os.path.dirname(__file__), "..", "..",
        "novel_generator", "quality_loop_controller.py",
    )
    src = open(path, encoding="utf-8").read()
    assert "target_word_count * 2.0" in src, (
        "compress_threshold must use 2.0x target (字数从宽), not 1.25x"
    )
    assert "if _len_over_ratio >= 2.5:" in src, (
        "egregious backstop tier (>=2.5 -> 6.0) missing"
    )
    assert "elif _len_over_ratio >= 1.5:" in src, (
        "bloated tier (>=1.5 -> 7.5) missing"
    )
    # The old single hard cap must be gone
    assert "if _len_over_ratio >= 1.5:\n                    overall_score = min(overall_score, 6.0)" not in src, (
        "old hard-6.0 cap at ratio 1.5 still present"
    )


if __name__ == "__main__":
    import unittest

    unittest.main(verbosity=2)
