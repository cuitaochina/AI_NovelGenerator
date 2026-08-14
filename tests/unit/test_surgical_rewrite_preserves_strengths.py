# -*- coding: utf-8 -*-
"""Regression tests for the surgical-rewrite convergence fix.

Root cause these tests guard against:
  _targeted_optimize used to demand forced substantial changes in the same
  prompt that asked for surgical precision. The LLM resolved the
  contradiction by paraphrasing the whole chapter -> 99-100% change rate on
  every iteration -> fix-one-break-another thrashing -> score plateaus and
  the chapter gets hard-gated.

The fix:
  1. _preserved_strengths / _persistent_fixes state tracks what to keep.
  2. The targeted-optimize prompt injects preserve-strengths + no-regress
     constraints and explicitly permits low change rate.
  3. A change-rate diagnostic logs when the LLM ignores the instruction.
"""
import inspect
import json

import pytest

from novel_generator.quality_loop_controller import QualityLoopController


@pytest.fixture
def controller():
    c = QualityLoopController.__new__(QualityLoopController)
    c._preserved_strengths = []
    c._persistent_fixes = []
    c._current_chapter = 25
    c._current_iteration = 3
    return c


class TestStateInitialization:
    def test_state_attrs_exist_in_source(self):
        src = inspect.getsource(QualityLoopController)
        assert "self._preserved_strengths = []" in src
        assert "self._persistent_fixes = []" in src


class TestPromptIsSurgical:
    def _build_prompt(self, controller, content="X" * 2000):
        captured = {}

        def fake_invoke(prompt):
            captured["prompt"] = prompt
            return json.dumps(
                {"change_log": ["fix1"], "self_check": ["ok"], "revised_text": content},
                ensure_ascii=False,
            )

        controller._invoke_rewrite = fake_invoke
        controller._log_llm_conversation = lambda *a, **k: None
        controller._build_guardrail_block = lambda: ""
        controller._build_continuity_context = lambda: ""
        controller._extract_revised_text = lambda result: content
        controller._preserved_strengths = ["\u60c5\u611f\u5f20\u529b", "\u5199\u4f5c\u8d28\u91cf"]
        controller._persistent_fixes = ["\u7cfb\u7edf\u673a\u5236"]

        controller._targeted_optimize(
            content=content,
            plan="fix system mechanics",
            weak_dimensions=["\u7cfb\u7edf\u673a\u5236"],
            critic_directive="",
            structural_conflict=False,
        )
        return captured["prompt"]

    def test_prompt_injects_preserved_strengths(self, controller):
        prompt = self._build_prompt(controller)
        assert "\u60c5\u611f\u5f20\u529b" in prompt
        assert "\u5199\u4f5c\u8d28\u91cf" in prompt
        assert "\u5df2\u8fbe\u6807\u7ef4\u5ea6" in prompt or "\u539f\u5c01" in prompt

    def test_prompt_injects_persistent_fixes(self, controller):
        prompt = self._build_prompt(controller)
        assert "\u7cfb\u7edf\u673a\u5236" in prompt
        assert "\u5df2\u4fee\u590d\u9879" in prompt or "\u4e0d\u5f97\u56de\u9000" in prompt

    def test_prompt_no_longer_demands_substantial_changes(self, controller):
        prompt = self._build_prompt(controller)
        assert "\u7981\u6b62\u8fd4\u56de\u4e0e\u539f\u6587\u76f8\u540c\u7684\u5185\u5bb9" not in prompt
        assert "\u5fc5\u987b\u81f3\u5c11\u4fee\u65393\u5904" not in prompt

    def test_prompt_explicitly_allows_low_change_rate(self, controller):
        prompt = self._build_prompt(controller)
        assert "\u4f4e\u53d8\u5316\u7387" in prompt or "\u9ad8\u5ea6\u76f8\u4f3c" in prompt

    def test_prompt_scopes_edits_to_weak_dims(self, controller):
        prompt = self._build_prompt(controller)
        assert "\u53ea\u52a8\u5f31\u9879" in prompt or "\u672a\u6d89\u53ca\u8fd9\u4e9b\u5f31\u9879" in prompt


class TestPromptRespectsEmptyState:
    def test_prompt_works_with_empty_state(self, controller):
        controller._preserved_strengths = []
        controller._persistent_fixes = []
        captured = {}

        def fake_invoke(prompt):
            captured["prompt"] = prompt
            return json.dumps(
                {"change_log": [], "self_check": [], "revised_text": "X" * 2000},
                ensure_ascii=False,
            )

        controller._invoke_rewrite = fake_invoke
        controller._log_llm_conversation = lambda *a, **k: None
        controller._build_guardrail_block = lambda: ""
        controller._build_continuity_context = lambda: ""
        controller._extract_revised_text = lambda result: "X" * 2000

        controller._targeted_optimize(
            content="X" * 2000,
            plan="fix",
            weak_dimensions=["\u7cfb\u7edf\u673a\u5236"],
            critic_directive="",
            structural_conflict=False,
        )
        prompt = captured["prompt"]
        assert "\u65e0" in prompt or "\uff08\u65e0\uff09" in prompt


class TestDiagnosticExists:
    def test_diagnostic_log_in_source(self):
        src = inspect.getsource(QualityLoopController)
        assert "targeted_optimize_change_rate_high" in src
        assert "targeted_optimize_change_rate:" in src
