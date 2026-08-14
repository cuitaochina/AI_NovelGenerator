"""Failing test: truncation continuation must carry consistency conflicts.

Evidence: ch25 7/18 run. Every rewrite response was truncated at 5041 chars
(GLM-5.2 JSON output limit). The main rewrite prompt DID carry the location
conflict (秦昭野 居所 vs 库阁) via _llm_conflict_items at L4112-4118. But the
truncation-continuation call (_continue_truncated_response) runs as a separate
call with its own prompt that does NOT carry _llm_conflict_items. So even when
FIX-TRUNC recovers the lost characters, the recovered text cannot satisfy the
consistency hard gate because the location fix is never injected into the
continuation. This test demonstrates the defect by asserting the continuation
prompt contains the conflict item when one is present.
"""
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, ".")
from novel_generator.quality_loop_controller import QualityLoopController


class TestTruncationContinuationCarriesConflicts(unittest.TestCase):
    def _make_controller(self):
        # Minimal stub: bypass full __init__ (heavy deps). We only need
        # the two methods under test and the _invoke_with_boost seam.
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl._current_chapter = 25
        ctrl._current_iteration = 4
        ctrl._current_no_mechanism_lock = ""
        ctrl._current_llm_conflict_items = []
        ctrl._current_unresolved_conflicts = []
        return ctrl

    def test_continuation_prompt_omits_conflict_when_none(self):
        ctrl = self._make_controller()
        ctrl._current_llm_conflict_items = []
        ctrl._current_unresolved_conflicts = []
        captured = {}
        def fake_invoke(prompt):
            captured["prompt"] = prompt
            return "续写内容..."
        with patch.object(ctrl, "_invoke_with_boost", side_effect=fake_invoke):
            ctrl._continue_truncated_response("前文已写部分" * 100, "原文" * 200)
        self.assertNotIn("一致性硬冲突", captured["prompt"])
        self.assertNotIn("必须修复", captured["prompt"])

    def test_continuation_prompt_includes_llm_conflict_item(self):
        """FAILING: defect — conflict not propagated to continuation."""
        ctrl = self._make_controller()
        ctrl._current_llm_conflict_items = [
            "问题：秦昭野的行动轨迹与前置状态总结存在轻微冲突。原因：账本记载他直奔居所，章节却让他在库阁出现。建议：补一句转场说明。"
        ]
        ctrl._current_unresolved_conflicts = []
        captured = {}
        def fake_invoke(prompt):
            captured["prompt"] = prompt
            return "续写内容..."
        with patch.object(ctrl, "_invoke_with_boost", side_effect=fake_invoke):
            ctrl._continue_truncated_response("前文已写部分" * 100, "原文" * 200)
        self.assertIn("秦昭野的行动轨迹", captured["prompt"])
        self.assertIn("转场说明", captured["prompt"])

    def test_continuation_prompt_includes_unresolved_conflict(self):
        """FAILING: defect — unresolved conflicts not propagated either."""
        ctrl = self._make_controller()
        ctrl._current_llm_conflict_items = []
        ctrl._current_unresolved_conflicts = [
            {"severity": "high", "message": "时间线冲突：本章时间早于上一章"}
        ]
        captured = {}
        def fake_invoke(prompt):
            captured["prompt"] = prompt
            return "续写内容..."
        with patch.object(ctrl, "_invoke_with_boost", side_effect=fake_invoke):
            ctrl._continue_truncated_response("前文已写部分" * 100, "原文" * 200)
        self.assertIn("时间线冲突", captured["prompt"])


if __name__ == "__main__":
    unittest.main(verbosity=2)