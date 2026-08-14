"""Test that the LLM consistency hard gate respects self-declared severity.

A reviewer that calls its own conflict 轻微 (minor) should deliver the
conflict items to the rewrite prompt (soft feedback) but must NOT trigger
the hard gate that blocks finalization.  A severe conflict must still
trigger the gate.

This locks in the FIX-MINOR-CONFLICT wiring of conflict_is_minor().
"""
import sys
import unittest
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")

from novel_generator.consistency_review import (
    conflict_is_minor,
    extract_conflict_items,
    has_obvious_conflict,
)


class TestSeverityAwareHardGate(unittest.TestCase):
    """Verify the hard-gate trigger respects conflict severity."""

    def test_minor_conflict_does_not_trigger_hard_gate(self):
        """A reviewer self-declaring 轻微 conflict must be classified minor."""
        review = (
            "整体契合度极高。但仍存在一处行动轨迹的逻辑衔接断裂。\n\n"
            "**问题：秦昭野的行动轨迹与前置状态总结存在轻微冲突。**\n"
            "- 原因：角色状态账本记载他前往居所，但章节中在库阁相遇。\n"
            "- 建议修复：补充一两句转场说明。"
        )
        self.assertTrue(has_obvious_conflict(review))
        items = extract_conflict_items(review, limit=3)
        self.assertGreater(len(items), 0)
        all_minor = all(conflict_is_minor(str(item)) for item in items)
        self.assertTrue(all_minor, "self-declared minor conflict should not trigger hard gate")

    def test_severe_conflict_triggers_hard_gate(self):
        """A reviewer declaring 严重/崩坏 must trigger the hard gate."""
        review = (
            "经核对发现严重设定矛盾。\n\n"
            "**问题：主角的修炼境界出现崩坏。**\n"
            "- 原因：前文主角已达筑基期，但本章突然退回练气期。\n"
        )
        self.assertTrue(has_obvious_conflict(review))
        items = extract_conflict_items(review, limit=3)
        self.assertGreater(len(items), 0)
        all_minor = all(conflict_is_minor(str(item)) for item in items)
        self.assertFalse(all_minor, "severe conflict must trigger hard gate")

    def test_no_conflict_returns_empty_items(self):
        """A clean review with no conflict must produce no items."""
        review = (
            "经核对，最新章节与小说设定、角色状态账本完全一致，未发现明显冲突。"
            "人物行为动机、空间位移、时间线均自洽。"
        )
        # Even if has_obvious_conflict is False, items must be empty
        items = extract_conflict_items(review, limit=3)
        self.assertEqual(len(items), 0)

    def test_conflict_is_minor_function_directly(self):
        """Direct tests for the conflict_is_minor classifier."""
        self.assertTrue(conflict_is_minor("存在轻微冲突"))
        self.assertTrue(conflict_is_minor("较轻的设定差异"))
        self.assertFalse(conflict_is_minor("严重的境界崩坏"))
        self.assertFalse(conflict_is_minor("轻微冲突但严重违反设定"))
        self.assertFalse(conflict_is_minor("无标记冲突"))


if __name__ == "__main__":
    unittest.main(verbosity=2)