# -*- coding: utf-8 -*-
"""FIX-77: story_ledger death extraction false-positive suppression."""
import unittest
from novel_generator.story_ledger import extract_minimal_events_from_text


class TestStoryLedgerDeathFalsePositives(unittest.TestCase):
    def test_energy_nouns_not_captured(self):
        """Energy/force nouns used in passive voice must not be flagged as deaths."""
        for text in [
            "\u7075\u6c14\u88ab\u62bd\u7a7a\u540e\u6b7b\u53bb",
            "\u5251\u6c14\u88ab\u91ca\u653e\u540e\u65a9\u6740\u4e86\u654c\u4eba",
            "\u795e\u8bc6\u88ab\u538b\u5236\u540e\u6b7b\u53bb",
        ]:
            result = extract_minimal_events_from_text(text)
            self.assertEqual(result["deaths"], [], msg=f"text leaked={result['deaths']}")

    def test_structure_nouns_not_captured(self):
        for text in [
            "\u57ce\u5899\u88ab\u653b\u7834\u540e\u6b7b\u4f24\u65e0\u6570",
            "\u7ed3\u754c\u88ab\u6253\u7834\u540e\u6b7b\u4ea1\u65e0\u6570",
        ]:
            result = extract_minimal_events_from_text(text)
            self.assertEqual(result["deaths"], [], msg=f"text leaked={result['deaths']}")

    def test_real_character_death_captured(self):
        """True positive: actual character name in passive voice."""
        result = extract_minimal_events_from_text("\u8d75\u62d3\u88ab\u4e00\u5251\u65a9\u6740\u5f53\u573a\u3002")
        self.assertIn("\u8d75\u62d3", result["deaths"])

    def test_clause_death_still_works(self):
        result = extract_minimal_events_from_text("\u3002\u9b54\u5934\u6b8a\u843d\u3002")
        # \u6b8a is not a death verb, so this should NOT match. Use actual death verb.
        result2 = extract_minimal_events_from_text("\u3002\u9b54\u5934\u9876\u843d\u3002")
        # Use a known death verb from _DEATH_VERBS
        result3 = extract_minimal_events_from_text("\u3002\u9b54\u5934\u6bd9\u547d\u3002")
        self.assertIn("\u9b54\u5934", result3["deaths"])

    def test_no_false_positive_on_metaphorical_death(self):
        """Non-literal 'death' should not create character death records."""
        result = extract_minimal_events_from_text("\u7075\u6c14\u6b7b\u4ea1\u822c\u6c89\u5bc2")
        # \u7075\u6c14 is in _NON_NAME_CJK, so even if matched, it should be filtered
        self.assertNotIn("\u7075\u6c14", result["deaths"])


if __name__ == "__main__":
    unittest.main()
