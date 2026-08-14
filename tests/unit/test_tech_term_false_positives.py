# -*- coding: utf-8 -*-
"""FIX-83: _detect_external_track_tech_terms banned overly-broad terms that are
legitimate cultivation vocabulary, causing false positives in 10/14 chapters.

Terms like 频率/共振/脉冲/反馈/阈值/载体/置信度/活跃度 are standard xianxia
cultivation words (灵力频率, 经脉共振, 真气脉冲, 气息反馈). When 3+ co-occurred
(as they naturally do in cultivation prose), the quality loop capped the score
at 6.0 and forced rewrites that could never "fix" legitimate vocabulary,
burning iterations and suppressing quality scores.

Fix: keep only unambiguous tech/RPG-UI terms; drop cultivation-ambiguous ones.
"""
from novel_generator.quality_loop_controller import QualityLoopController


class _Stub:
    _detect_external_track_tech_terms = QualityLoopController._detect_external_track_tech_terms


class TestTechTermDetectionNoFalsePositives:
    def _detect(self, text):
        return _Stub()._detect_external_track_tech_terms(text)

    def test_cultivation_resonance_not_flagged(self):
        text = "残石脉冲的温热沿着经脉传导，共振源活跃度持续上升，灵力频率与心脉同步。"
        assert "脉冲" not in self._detect(text)
        assert "共振" not in self._detect(text)
        assert "频率" not in self._detect(text)

    def test_cultivation_feedback_threshold_not_flagged(self):
        text = "他感受到丹田的反馈，真气运转已达临界阈值，经脉中的灵力载体趋于饱和。"
        viols = self._detect(text)
        for term in ("反馈", "阈值", "载体"):
            assert term not in viols, f"{term} falsely flagged"

    def test_unambiguous_tech_terms_still_flagged(self):
        text = "服务器返回了数据包，客户端缓存了算法结果，生命值已更新。"
        viols = self._detect(text)
        for term in ("服务器", "数据包", "缓存", "生命值"):
            assert term in viols, f"{term} should be flagged"

    def test_three_cultivation_terms_do_not_trip_hard_cap(self):
        # Previously, 3+ broad terms co-occurring capped score at 6.0.
        text = "脉冲与共振同频，反馈回路稳定，阈值已破。" * 2
        assert len(self._detect(text)) < 3

    def test_panel_lines_with_real_format_skipped(self):
        # The novel uses 天书残石· panel headers, not 【系统】.
        text = "天书残石·脉冲态\n感应等级：三阶（共振源锁定中）\n警告：共振源活跃度持续上升\n秦昭野感受着残石的脉冲。"
        # The narrative line should not be tripped by the panel vocab bleeding.
        viols = self._detect(text)
        # At minimum, the legitimate narrative usage must not be flagged.
        assert "脉冲" not in viols or len(viols) < 3
