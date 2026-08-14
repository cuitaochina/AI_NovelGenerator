"""FIX-97 integration test: prove injected conflicts reach the actual rewrite prompt."""
from unittest import mock
import pytest
pytestmark = pytest.mark.integration

PLAN_HDR = "【必须修复·设定一致性冲突】"
CONFLICT_TEXT = "秦昭野轨迹冲突详情"

def test_rewrite_chapter_prompt_contains_conflict_items():
    from novel_generator import quality_loop_controller as mod
    fn = mod.QualityLoopController._rewrite_chapter
    captured = {}
    def fake_invoke(prompt):
        captured["prompt"] = prompt
        return '{"revised_text": "new", "change_log": [], "self_check": []}'
    self = mock.MagicMock()
    self._invoke_rewrite.side_effect = fake_invoke
    self._build_guardrail_block.return_value = ""
    self._build_continuity_context.return_value = ""
    self._plot_preservation_instruction.return_value = ""
    self._current_chapter = 25
    self._current_iteration = 1
    self._extract_revised_text.side_effect = lambda r: "new"
    plan = "base" + chr(10) + chr(10) + PLAN_HDR + chr(10) + "- " + CONFLICT_TEXT
    fn(self, "original content", plan, 8000, 10000, 15000)
    assert CONFLICT_TEXT in captured["prompt"], "conflict text must appear in rewrite prompt"
    assert "必须修复" in captured["prompt"], "must-fix header must appear in rewrite prompt"

def test_targeted_optimize_prompt_contains_conflict_items():
    from novel_generator import quality_loop_controller as mod
    fn = mod.QualityLoopController._targeted_optimize
    captured = {}
    def fake_invoke(prompt):
        captured["prompt"] = prompt
        return '{"revised_text": "new", "change_log": [], "self_check": []}'
    self = mock.MagicMock()
    self._invoke_rewrite.side_effect = fake_invoke
    self._build_guardrail_block.return_value = ""
    self._build_continuity_context.return_value = ""
    self._plot_preservation_instruction.return_value = ""
    self._current_chapter = 25
    self._current_iteration = 1
    self._extract_revised_text.side_effect = lambda r: "new"
    plan = "base" + chr(10) + chr(10) + PLAN_HDR + chr(10) + "- " + CONFLICT_TEXT
    fn(self, "original content", plan, ["weak_dim"], critic_directive="", structural_conflict=False)
    assert CONFLICT_TEXT in captured["prompt"], "conflict text must appear in optimize prompt"
