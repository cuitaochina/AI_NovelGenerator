"""Regression tests for chapter_quality_analyzer scoring accuracy fixes.

Tests cover:
1. Novel-specific concept extraction (not just generic xianxia defaults)
2. Cultivation rank extraction from ## section format
3. Word count over-target penalty
4. Emotional tension vocabulary expansion
"""

import pytest
from unittest.mock import MagicMock, patch
from chapter_quality_analyzer import ChapterQualityAnalyzer


class TestWordCountPenalty:
    """Fix: over-target chapters should be penalized, not always score 10.0."""

    def test_exact_target_scores_ten(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        assert a.analyze_word_count_achievement("x" * 6000, 6000) == 10.0

    def test_slightly_over_target_scores_ten(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        result = a.analyze_word_count_achievement("x" * 6500, 6000)
        assert result == 10.0

    def test_1_5x_over_target_capped_at_seven(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        result = a.analyze_word_count_achievement("x" * 9500, 6000)
        assert result == 7.0

    def test_2x_over_target_capped_at_five(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        result = a.analyze_word_count_achievement("x" * 13000, 6000)
        assert result == 5.0

    def test_extreme_bloat_capped_at_five(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        result = a.analyze_word_count_achievement("x" * 17000, 6000)
        assert result == 5.0


class TestEmotionalTensionVocabulary:
    """Fix: atmospheric tension words should boost emotional tension score."""

    def test_atmospheric_words_boost_score(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        # Text with only atmospheric tension words (no explicit conflict words)
        text = (
            "压迫窒息寒意警惕沉默僵持压抑试探博弈杀机绝境致命"
            "胁迫死亡逼迫颤抖绷紧"
        )
        score = a.analyze_emotional_tension(text)
        assert score > 5.0, f"Atmospheric words should boost score above baseline, got {score}"

    def test_empty_text_returns_baseline(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        score = a.analyze_emotional_tension("")
        assert score == 5.0


class TestConceptExtraction:
    """Fix: novel-specific terms should be extracted, not just generic xianxia defaults."""

    ARCHITECTURE_WITH_NOVEL_TERMS = """# Architecture

## 2. 作品核心命题

**废脉**重生、**天书**机缘、**命轨**系统

## 3. 世界观框架

**边荒**寒塬、**矿场**苦役

## 4. 修行与战力系统

### 4.1 通用九境

九境执行细案：
1. 引炁（入门建链）
2. 锻骨（躯壳重构）
3. 开府（内府成域）
4. 结丹（核心固化）
5. 化婴（意志具象）

## 5. 角色系统

主角：秦昭野
"""

    GENERIC_ONLY = [
        "修炼", "灵力", "境界", "功法", "金丹", "元婴", "化神",
        "灵气", "修真", "仙法", "道法", "法术", "真元", "经脉",
        "丹田", "突破", "晋级", "渡劫", "飞升", "神通", "法宝",
        "丹药", "道脉", "巫脉", "魔脉", "释脉", "儒脉",
    ]

    def test_novel_specific_concepts_extracted(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        a.architecture_content = self.ARCHITECTURE_WITH_NOVEL_TERMS
        concepts = a._extract_concepts_from_architecture()
        novel_specific = [c for c in concepts if c not in self.GENERIC_ONLY]
        # Should find at least some novel-specific terms
        assert len(novel_specific) > 0, f"No novel-specific concepts extracted: {concepts}"
        # Key terms must be present
        for term in ["废脉", "天书", "命轨", "引炁", "锻骨"]:
            assert term in concepts, f"'{term}' missing from extracted concepts: {novel_specific}"

    def test_cultivation_ranks_include_novel_realms(self):
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        a.architecture_content = self.ARCHITECTURE_WITH_NOVEL_TERMS
        ranks = a._extract_cultivation_ranks()
        for realm in ["引炁", "锻骨", "开府", "结丹", "化婴"]:
            assert realm in ranks, f"'{realm}' missing from cultivation ranks: {ranks}"

    def test_no_double_escape_in_regex(self):
        """Ensure regex patterns use single backslash in raw strings."""
        import re
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        a.architecture_content = self.ARCHITECTURE_WITH_NOVEL_TERMS
        # This should not crash and should find matches
        concepts = a._extract_concepts_from_architecture()
        assert "引炁" in concepts


class TestSettingAdherenceWithNovelTerms:
    """Integration: setting adherence should score higher with novel-specific terms."""

    def test_novel_term_content_scores_higher_than_generic(self):
        arch = TestConceptExtraction.ARCHITECTURE_WITH_NOVEL_TERMS
        a = ChapterQualityAnalyzer.__new__(ChapterQualityAnalyzer)
        a.architecture_content = arch
        a.core_concepts = a._extract_concepts_from_architecture()
        a.cultivation_ranks = a._extract_cultivation_ranks()

        # Content that uses novel-specific terms
        novel_content = "秦昭野在边荒废脉重生，手握天书残片，感应命轨流转。"
        score_novel = a.analyze_setting_adherence(novel_content)

        # Content with no matching terms at all
        generic_content = "今天天气不错，出去散步。"
        score_generic = a.analyze_setting_adherence(generic_content)

        assert score_novel > score_generic, (
            f"Novel-term content ({score_novel}) should score higher "
            f"than generic content ({score_generic})"
        )
