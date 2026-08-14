# -*- coding: utf-8 -*-
"""FIX-79: _sanitize_numeric_field_pollution must not corrupt legitimate numeric phrases."""
import unittest
from novel_generator.finalization import _sanitize_numeric_field_pollution


class TestNumericFieldPollution(unittest.TestCase):
    def test_legitimate_numeric_phrases_preserved(self):
        """Chinese numerals + particles between \u5347\u964d\u589e\u51cf and \u70b9\u5206 must not be replaced."""
        cases = [
            "\u4ed6\u589e\u52a0\u4e86\u4e24\u70b9\u771f\u6c14",      # 他增加了两点真气
            "\u5a01\u80c1\u5ea6\u4e0b\u964d\u4e86\u4e09\u5206\u4e4b\u4e8c",  # 威胁度下降了三分之二
            "\u4ed6\u51cf\u5c11\u4e86\u5341\u70b9\u7075\u529b",        # 他减少了十点灵力
            "\u4f24\u5bb3\u589e\u52a0\u5341\u70b9",                    # 伤害增加十点
        ]
        for text in cases:
            result = _sanitize_numeric_field_pollution(text)
            self.assertEqual(result, text, msg=f"corrupted: {text!r} -> {result!r}")

    def test_character_name_pollution_fixed(self):
        """Actual character name in numeric position must still be replaced."""
        cases = [
            "\u5a01\u80c1\u5ea6\u4e0b\u964d\u79e6\u662d\u91ce\u70b9",  # 威胁度下降秦昭野点
            "\u80fd\u91cf\u589e\u52a0\u6797\u5c18\u70b9",               # 能量增加林尘点
        ]
        for text in cases:
            result = _sanitize_numeric_field_pollution(text)
            self.assertNotEqual(result, text, msg=f"not fixed: {text!r}")
            self.assertIn("N", result)


if __name__ == "__main__":
    unittest.main()
