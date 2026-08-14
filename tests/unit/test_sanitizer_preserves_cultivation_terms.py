# -*- coding: utf-8 -*-
"""Sanitizer contract: which terms are protected vs. replaced.

FIX-84 originally asserted 脉冲/共振/频率/反馈/阈值 were "canonical cultivation
vocabulary" to preserve. A re-audit of the actual critic evidence (ch4/5/10/11/12,
scores as low as 4.5 with "退钱") shows the critic explicitly and repeatedly
demands 脉冲, 共振源, 置信度, 活跃度, 频率 be REPLACED as immersion-breaking
sci-fi/quantum vocabulary. The preservation contract was wrong for those terms.

What remains protected: bare 载体 (legitimate cultivation term — the ch7 critic
only flagged the panel compound 载体状态, never bare 载体), and the invariant
that genuinely modern-tech terms (服务器/算法/生命值) are always replaced.
"""
from novel_generator.quality_loop_controller import QualityLoopController


def _sanitize(text):
    return QualityLoopController._sanitize_external_track_terms(text)[0]


class TestSanitizerPreservesCultivationTerms:
    def test_carrier_preserved_in_narrative(self):
        # bare 载体 is legitimate cultivation vocabulary; the ch7 critic only
        # flagged the panel compound 载体状态, never bare 载体.
        text = "经脉中的灵力载体趋于饱和。"
        assert "载体" in _sanitize(text)

    def test_pulse_is_replaced_not_preserved(self):
        # FIX-84 incorrectly asserted 脉冲 was canonical. The critic (ch10,
        # score 4.5) explicitly demands 脉冲 be replaced as sci-fi jargon.
        text = "残石脉冲的温热沿着经脉传导。"
        out = _sanitize(text)
        assert "脉冲" not in out

    def test_resonance_source_is_replaced_not_preserved(self):
        # The critic (ch4/5/10) explicitly demands 共振源/共振 replaced.
        text = "共振源活跃度持续上升。"
        out = _sanitize(text)
        assert "共振源" not in out

    def test_unambiguous_tech_still_replaced(self):
        # Unambiguous modern-tech terms are still rewritten to xianxia terms.
        text = "服务器与算法协作，生命值下降。"
        out = _sanitize(text)
        assert "服务器" not in out
        assert "算法" not in out
        assert "生命值" not in out

    def test_no_double_rewriting_carrier(self):
        # 载体 must not be double-rewritten to a non-canonical term.
        text = "经脉中的灵力载体趋于饱和。"
        assert "载体" in _sanitize(text)
