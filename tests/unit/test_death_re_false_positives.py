# -*- coding: utf-8 -*-
"""FIX-75: _DEATH_RE false-positive suppression + lazy name capture."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.state_manager import WorldStateManager, _DEATH_RE, _NON_NAME_CJK


class TestDeathReFalsePositives(unittest.TestCase):
    def test_non_character_nouns_filtered(self):
        """Death words preceded by common nouns must not match."""
        for text, expected_bad in [
            ("因为死亡恐惧而颤抖", "因为"),
            ("他的死亡让所有人震惊", "他的"),
            ("随着死亡降临", "随着"),
            ("血脉死亡之力", "血脉"),
            ("灵气死亡般沉寂", "灵气"),
            ("太阳死亡后的大地", "太阳"),
        ]:
            matches = [m.group(1) for m in _DEATH_RE.finditer(text)]
            filtered = [x for x in matches if x not in _NON_NAME_CJK]
            self.assertEqual(filtered, [], msg=f"text={text!r} leaked={filtered}")

    def test_clause_anchor_required(self):
        """Death in the middle of a phrase (no sentence boundary) should not match."""
        text = "这场战争的死亡人数超过预期"
        matches = list(_DEATH_RE.finditer(text))
        self.assertEqual(matches, [], msg=f"unexpected match: {matches}")

    def test_lazy_capture_excludes_prefix(self):
        """Greedy capture was absorbing prefix words into the name."""
        m = _DEATH_RE.search("。赵拓当场毙命。")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "赵拓")

        m = _DEATH_RE.search("。魔头被杀死亡。")
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "魔头")

    def test_real_death_matches(self):
        for text, expected in [
            ("。黑衣人陨落。", "黑衣人"),
            ("。林尘身死道消。", "林尘"),
        ]:
            m = _DEATH_RE.search(text)
            self.assertIsNotNone(m, msg=f"text={text!r}")
            self.assertEqual(m.group(1), expected, msg=f"text={text!r}")


class TestDeathExtractionKnownNamesFilter(unittest.TestCase):
    def test_unknown_name_not_flagged(self):
        """When known_names exist, unknown names must not create death flags."""
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = WorldStateManager(tmpdir)
            mgr.state["relationships"] = {"赵拓": {"affinity": 50}}
            mgr.state["protagonist"] = {"name": "林尘", "realm": "引炁"}
            mgr.extract_structured_facts("。某路人甲当场毙命。")
            flags = mgr.state.get("world_flags", {})
            self.assertFalse(
                any("某路人甲" in k for k in flags),
                "unknown character should not be flagged as dead",
            )

    def test_known_name_flagged_on_death(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            mgr = WorldStateManager(tmpdir)
            mgr.state["relationships"] = {"赵拓": {"affinity": 50}}
            mgr.state["protagonist"] = {"name": "林尘", "realm": "引炁"}
            mgr.extract_structured_facts("。赵拓当场毙命。")
            flags = mgr.state.get("world_flags", {})
            self.assertTrue(flags.get("赵拓_已死亡", False))


if __name__ == "__main__":
    unittest.main()
