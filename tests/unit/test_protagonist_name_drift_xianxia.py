# -*- coding: utf-8 -*-
"""FIX-78: _normalize_protagonist_name_drift must not corrupt xianxia measure words."""
import unittest
from novel_generator.finalization import _normalize_protagonist_name_drift

PROT = "\u6797\u5c18"  # 林尘


class TestProtagonistNameDriftXianxia(unittest.TestCase):
    def test_xianxia_measure_words_preserved(self):
        """1 followed by xianxia measure words must NOT be replaced."""
        cases = [
            "1\u5251\u5c01\u5589",   # 1剑封喉
            "1\u62db\u5236\u654c",   # 1招制敌
            "1\u9053\u5251\u5149",   # 1道剑光
            "1\u53e3\u9c9c\u8840",   # 1口鲜血
            "1\u58f0\u6012\u543c",   # 1声怒吼
            "1\u51fb\u5c04\u51fa",   # 1击射出
            "1\u638c\u62cd\u788e",   # 1掌拍碎
            "1\u62f3\u6253\u98de",   # 1拳打飞
            "1\u5f0f\u5236\u654c",   # 1式制敌
            "1\u9635\u72c2\u98ce",   # 1阵狂风
            "1\u6ef4\u9c9c\u8840",   # 1滴鲜血
            "1\u7f15\u7075\u6c14",   # 1缕灵气
            "1\u676f\u8336",         # 1杯茶
            "1\u91cd\u5370\u8bb0",   # 1重印记
        ]
        for text in cases:
            result = _normalize_protagonist_name_drift(text, PROT)
            self.assertEqual(result, text, msg=f"corrupted: {text!r} -> {result!r}")

    def test_standalone_one_replaced(self):
        """Standalone 1 (character placeholder) must be replaced."""
        result = _normalize_protagonist_name_drift("1\u6325\u5251\u65a9\u51fa", PROT)
        self.assertEqual(result, f"{PROT}\u6325\u5251\u65a9\u51fa")

    def test_chapter_ordinal_preserved(self):
        result = _normalize_protagonist_name_drift("\u7b2c1\u7ae0", PROT)
        self.assertEqual(result, "\u7b2c1\u7ae0")

    def test_quantifier_preserved(self):
        result = _normalize_protagonist_name_drift("\u51fa\u624b1\u6b21", PROT)
        self.assertEqual(result, "\u51fa\u624b1\u6b21")

    def test_empty_protagonist_noop(self):
        result = _normalize_protagonist_name_drift("1\u5251", "")
        self.assertEqual(result, "1\u5251")


if __name__ == "__main__":
    unittest.main()
