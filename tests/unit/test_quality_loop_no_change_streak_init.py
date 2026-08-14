# -*- coding: utf-8 -*-
"""FIX-53: no_change_streak must be initialized, else the quality loop crashes.

Root cause: the no-change / content-shrink detection block references
`no_change_streak` (lines ~2324, 2339, 2349) but the variable is never
initialized in the loop's variable-init section. When a rewrite produces a
shrunk or unchanged result on the first reachable iteration, the loop raises
UnboundLocalError and the chapter generation aborts mid-loop.

Contract: execute_quality_loop must never raise UnboundLocalError; when
content shrinks or stays unchanged it should count the streak and break
gracefully (no_change_streak >= 3).
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


class _FakeAnalyzer:
    def analyze_content(self, content, chapter_num=0):
        return {
            "剧情连贯性": 9.2, "角色一致性": 9.0, "写作质量": 9.1,
            "架构遵循度": 9.0, "设定遵循度": 9.0, "字数达标率": 9.0,
            "情感张力": 9.0, "系统机制": 9.0, "字数": 4000,
            "综合评分": 9.1, "_llm_parse_failed": False,
        }


class _RejectCritic:
    def critique_chapter(self, content, **kw):
        return {"rating": "Reject", "score": 4.0, "toxic_comment": "OOC",
                "improvement_demand": "fix", "parse_failed": False}


class _ShrinkingAdapter:
    """Rewrite returns content much shorter than input -> triggers shrink path."""

    def invoke(self, prompt):
        return '{"change_log":["x"],"self_check":["y"],"revised_text":"短"}'


def _build_controller(tmp):
    cfg = {"interface_format": "openai", "api_key": "sk", "base_url": "x",
           "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
           "timeout": 60, "default_quality_threshold": 8.5, "max_iterations": 3}
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _FakeAnalyzer()
    ctrl.critic_agent = _RejectCritic()
    ctrl.llm_adapter = _ShrinkingAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_quality_loop_does_not_crash_on_content_shrink():
    """A rewrite that shrinks content must not crash with UnboundLocalError."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 500)
    try:
        result = ctrl.execute_quality_loop(
            initial, chapter_num=1, threshold=8.5, max_iterations_override=5
        )
    except UnboundLocalError as e:
        raise AssertionError(
            f"execute_quality_loop crashed with UnboundLocalError: {e}. "
            "no_change_streak is not initialized."
        )
    assert isinstance(result, dict)
    assert "content" in result
    assert "status" in result
