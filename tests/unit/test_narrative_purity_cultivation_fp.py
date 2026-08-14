# -*- coding: utf-8 -*-
"""FIX-85: narrative_purity_validator banned cultivation-ambiguous terms that are
legitimate xianxia vocabulary, mirroring the same false-positive class as
FIX-83/84.

Terms 共振源/活跃度/置信度/变量/应答模式/持续回响模式 are cultivation-narrative
vocabulary, not HUD/system contamination. "变量" in particular is a common
narrative word ("关键变量" = key factor). These caused 68 false-positive
violations across 7 chapters, capping quality scores and forcing rewrites that
could not "fix" legitimate prose.
"""
from novel_generator.validators.narrative_purity_validator import (
    validate_narrative_purity,
)


def _passed(text):
    return validate_narrative_purity(text).get("passed", True)


def _viol_terms(text):
    res = validate_narrative_purity(text)
    return [v for v in res.get("violations", [])]


class TestNarrativePurityNoCultivationFalsePositives:
    def test_resonance_source_not_flagged(self):
        text = "残石感应到远处的共振源，灵力频率随之同步震荡。" * 3
        res = validate_narrative_purity(text)
        assert "共振源" not in str(res.get("violations", []))

    def test_activity_confidence_not_flagged(self):
        text = "丹田灵气的活跃度持续攀升，他对突破的置信度也随之大增。" * 3
        assert "活跃度" not in str(_viol_terms(text))
        assert "置信度" not in str(_viol_terms(text))

    def test_variable_as_narrative_word_not_flagged(self):
        # "变量" used as a narrative word (key factor/unknown), not code.
        text = "葛彪是否有靠山，是一个关键变量，决定了借刀的方向。" * 3
        assert "变量" not in str(_viol_terms(text))

    def test_unambiguous_tech_still_flagged(self):
        text = "旁白里出现了服务器与数据库，带宽不足导致下载失败。" * 3
        viols = str(_viol_terms(text))
        assert "服务器" in viols or "数据库" in viols

    def test_numeric_pollution_still_flagged(self):
        # Genuine game-style numeric pollution still caught.
        text = "他的生命值120点，灵气值80点，共鸣度50点。" * 3
        viols = str(_viol_terms(text))
        assert "生命值" in viols or "灵气值" in viols
