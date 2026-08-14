# -*- coding: utf-8 -*-
"""Regression tests for soft-feedback signal injection into the improvement plan.

_low_dialogue and _word_repetition are detected by heuristic checks in the
quality loop but were previously dead data: stored in persistent_feedback/scores
but never consumed by _generate_improvement_plan. These tests verify they now
appear in the generated improvement plan prompt so the LLM receives actionable
style-fix instructions during rewrite/optimize.
"""

from novel_generator.quality_loop_controller import QualityLoopController


class _StubAdapter:
    def invoke(self, prompt: str) -> str:
        return prompt


def _build_controller() -> QualityLoopController:
    c = QualityLoopController.__new__(QualityLoopController)
    c.llm_adapter = _StubAdapter()
    c._current_chapter = 1
    c._current_iteration = 1
    c._tried_dimensions = []
    c._last_round_score_info = {}
    c._retry_temperature_boost = 0.0
    c.hook_tracker = None
    c.thread_tracker = None
    c.voice_tracker = None
    c.density_checker = None
    c.consistency_checker = None
    c.problem_learner = None
    c.critic_agent = None
    c.novel_path = ""  # FIX-115: _build_guardrail_block reads architecture
    c.policy = type("P", (), {})()
    return c


_BASE_SCORES = {
    "\u60c5\u611f\u5f20\u529b": 6.0,
    "\u5199\u4f5c\u8d28\u91cf": 7.0,
    "\u89d2\u8272\u4e00\u81f4\u6027": 7.0,
    "\u5267\u60c5\u8fde\u8d2f\u6027": 7.0,
    "\u7cfb\u7edf\u673a\u5236": 7.0,
    "\u8bbe\u5b9a\u9075\u5faa\u5ea6": 7.0,
    "\u67b6\u6784\u9075\u5faa\u5ea6": 7.0,
    "\u5b57\u6570\u8fbe\u6807\u7387": 7.0,
}


def test_low_dialogue_injects_warning() -> None:
    c = _build_controller()
    scores = dict(_BASE_SCORES)
    scores["_low_dialogue"] = {"ratio": 3.5}
    plan = c._generate_improvement_plan(scores, "x" * 3000, chapter_num=1)
    assert "\u5bf9\u8bdd\u4e0d\u8db3" in plan
    assert "3.5%" in plan


def test_word_repetition_injects_warning() -> None:
    c = _build_controller()
    scores = dict(_BASE_SCORES)
    scores["_word_repetition"] = {"overused": [("\u6b7b\u6b7b", 8), ("\u731b\u7136", 6)]}
    plan = c._generate_improvement_plan(scores, "x" * 3000, chapter_num=1)
    assert "\u9ad8\u9891\u8bcd\u91cd\u590d" in plan
    assert "\u6b7b\u6b7b" in plan


def test_clean_scores_produce_no_style_warning() -> None:
    c = _build_controller()
    scores = dict(_BASE_SCORES)
    plan = c._generate_improvement_plan(scores, "x" * 3000, chapter_num=1)
    assert "\u5bf9\u8bdd\u4e0d\u8db3" not in plan
    assert "\u9ad8\u9891\u8bcd\u91cd\u590d" not in plan
