# -*- coding: utf-8 -*-
"""Regression: destructive-rewrite guards used a set-based change-rate proxy
that misjudged structure-preserving optimizations as 'destructive'. A good
targeted edit that rewords descriptions (many different characters) scored
change_rate 0.86 on the set proxy even though it preserved all plot anchors
and SequenceMatcher similarity was 0.95 -- so the guard REJECTED it and the
quality loop could never lift a draft (final == best-of-N, 0% change each
iteration). _text_change_rate uses LCS-based similarity so structure-preserving
edits score low change."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


class TextChangeRateRegression(unittest.TestCase):
    def _rate(self, a, b):
        from novel_generator.quality_loop_controller import QualityLoopController
        return QualityLoopController._text_change_rate(a, b)

    def test_structure_preserving_optimization_scores_low_change(self):
        """A reworded-but-same-plot edit must NOT trip the >=0.75 destructive
        guard. This is the regression: the old set proxy gave 0.86 here."""
        original = (
            "秦昭野蹲在档案库前，指尖拂过那些纸张完好文字却凭空蒸发的页面。"
            "他皱眉，用暗网情报交叉比对，快速构建出近期蓄意破坏的假说。"
            "顾砚秋站在书架外，借着气窗天光，将两份残档并排摊开。"
        )
        # same plot, reworded descriptions (what a good targeted edit does)
        revised = (
            "秦昭野半跪在皇家档案库的青砖地上，指腹缓缓滑过那叠纸页——纸质完好如初，"
            "其上的墨字却像被无形之物舔净，荡然无存。他眉头紧锁，调取暗网中三股势力的"
            "近期动向逐一比对，迅速拼出一幅'近日人为损毁'的推断图景。"
            "顾砚秋立于三排书架之外，就着气窗漏下的一线天光，把两份不同年份的残卷"
            "平平展展地铺开。"
        )
        rate = self._rate(original, revised)
        self.assertLess(
            rate, 0.6,
            f"structure-preserving edit must score < 0.6 change (got {rate:.3f}); "
            f"the old set proxy would have given ~0.8 and wrongly rejected it",
        )

    def test_genuine_destructive_rewrite_scores_high_change(self):
        """A completely different text (lost plot) must still score high so the
        guard still catches real damage."""
        original = "秦昭野在档案库查案，顾砚秋用考据学击穿他的假说，封库令危机降临。"
        revised = "这是一个完全无关的故事，讲一只猫在屋顶上追蝴蝶，阳光很好。"
        rate = self._rate(original, revised)
        self.assertGreater(rate, 0.6, f"destructive rewrite must score > 0.6 (got {rate:.3f})")

    def test_identical_text_zero_change(self):
        rate = self._rate("完全相同的一段文字内容用于测试", "完全相同的一段文字内容用于测试")
        self.assertEqual(rate, 0.0)

    def test_empty_original_zero_change(self):
        self.assertEqual(self._rate("", "anything"), 0.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
