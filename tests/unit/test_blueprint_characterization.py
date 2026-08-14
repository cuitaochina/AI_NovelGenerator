"""Characterization tests for novel_generator/blueprint.py pure-text methods.

These tests capture the **current behavior** of stateless text-processing
methods on StrictChapterGenerator as a golden-master safety net. They are
intentionally written before any refactor of blueprint.py (5438 lines) so
that extracting methods to separate modules can be verified against these
fixtures.

Test principle:
  - Each test exercises ONE method with concrete input → expected output.
  - No LLM calls; create_llm_adapter is monkeypatched to a stub.
  - If a future refactor changes behavior, the test must be updated
    *intentionally*, not silently.

Related plan: docs/archive/root_reports/BLUEPRINT_REFACTOR_PLAN.md
"""

from __future__ import annotations

import hashlib
from typing import Any

import pytest

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# Fixtures: StrictChapterGenerator instance without real LLM adapter.
# ---------------------------------------------------------------------------


class _StubLLMAdapter:
    """Stateless stub — records calls, returns empty string by default."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self.args = args
        self.kwargs = kwargs
        self.calls: list[str] = []

    def invoke(self, prompt: str) -> str:  # type: ignore[override]
        self.calls.append(prompt)
        return ""


@pytest.fixture
def generator(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Return a StrictChapterGenerator with stubbed LLM adapter."""
    from novel_generator import blueprint as bp_module

    monkeypatch.setattr(bp_module, "create_llm_adapter", lambda **_kw: _StubLLMAdapter())

    # __init__ signature: (interface_format, api_key, base_url, llm_model, ...)
    return bp_module.StrictChapterGenerator(
        interface_format="deepseek",
        api_key="test-key",
        base_url="http://localhost",
        llm_model="test-model",
    )


# ---------------------------------------------------------------------------
# 1. _hash_text — deterministic SHA-256 of UTF-8 encoded text.
# ---------------------------------------------------------------------------


class TestHashText:
    def test_hash_text_matches_sha256_of_utf8(self, generator: Any) -> None:
        text = "秦昭野"
        expected = hashlib.sha256(text.encode("utf-8")).hexdigest()
        assert generator._hash_text(text) == expected

    def test_hash_text_empty_string_returns_sha256_of_empty(self, generator: Any) -> None:
        # Note: implementation uses `text or ""` so None also maps to empty.
        assert generator._hash_text("") == hashlib.sha256(b"").hexdigest()
        assert generator._hash_text(None) == hashlib.sha256(b"").hexdigest()  # type: ignore[arg-type]

    def test_hash_text_is_deterministic(self, generator: Any) -> None:
        # Same input → same output across calls.
        a = generator._hash_text("废脉")
        b = generator._hash_text("废脉")
        assert a == b
        assert a != generator._hash_text("引炁")


# ---------------------------------------------------------------------------
# 2. _extract_directory_chapter_numbers — extract "第N章" numbers.
# ---------------------------------------------------------------------------


class TestExtractDirectoryChapterNumbers:
    def test_extract_simple_directory(self, generator: Any) -> None:
        # NOTE: regex requires separator (-–—:：) between 章 and title, OR nothing after 章.
        # "第1章 标题" (bare space) does NOT match — characterization insight.
        text = "第1章 - 寒塬废脉\n第2章 - 引炁初期\n第3章 - 锻骨境"
        assert generator._extract_directory_chapter_numbers(text) == [1, 2, 3]

    def test_extract_with_markdown_headers(self, generator: Any) -> None:
        text = "## 第1章 - 标题\nbody\n### 第2章：另一个标题"
        assert generator._extract_directory_chapter_numbers(text) == [1, 2]

    def test_extract_bare_chapter_headers(self, generator: Any) -> None:
        # "第N章" alone (no title) matches both primary and fallback regexes.
        text = "第1章\n第2章"
        assert generator._extract_directory_chapter_numbers(text) == [1, 2]

    def test_extract_bare_space_title_does_not_match(self, generator: Any) -> None:
        # Characterization: "第1章 标题" (space + title, no separator) does NOT match.
        text = "第1章 寒塬废脉"
        assert generator._extract_directory_chapter_numbers(text) == []

    def test_extract_empty_returns_empty_list(self, generator: Any) -> None:
        assert generator._extract_directory_chapter_numbers("") == []
        assert generator._extract_directory_chapter_numbers(None) == []  # type: ignore[arg-type]

    def test_extract_strips_whitespace_in_chapter_number(self, generator: Any) -> None:
        text = "第 10 章 - 标题"
        assert generator._extract_directory_chapter_numbers(text) == [10]


# ---------------------------------------------------------------------------
# 3. _iter_chapter_blocks — parse content into (num, start, end) tuples.
# ---------------------------------------------------------------------------


class TestIterChapterBlocks:
    def test_iter_two_chapters_returns_tuples(self, generator: Any) -> None:
        # Use dash separator (matches primary regex).
        content = "第1章 - 标题一\n内容一\n第2章 - 标题二\n内容二"
        blocks = generator._iter_chapter_blocks(content)
        assert len(blocks) == 2
        assert blocks[0][0] == 1  # chapter num
        assert blocks[1][0] == 2
        # Each block's (start, end) should slice into content.
        for num, start, end in blocks:
            assert 0 <= start < end <= len(content)

    def test_iter_empty_returns_empty_list(self, generator: Any) -> None:
        assert generator._iter_chapter_blocks("") == []
        assert generator._iter_chapter_blocks("无章节标记的文本") == []

    def test_iter_last_block_extends_to_end_of_content(self, generator: Any) -> None:
        content = "第1章\n尾段"
        blocks = generator._iter_chapter_blocks(content)
        assert len(blocks) == 1
        _, _, end = blocks[0]
        assert end == len(content)


# ---------------------------------------------------------------------------
# 4. _extract_chapter_titles_only — extract title lines.
# ---------------------------------------------------------------------------


class TestExtractChapterTitlesOnly:
    def test_extract_returns_titles_with_prefix(self, generator: Any) -> None:
        content = "第1章 寒塬废脉\n第2章 引炁初期\n第3章 锻骨境"
        result = generator._extract_chapter_titles_only(content, max_chapters=10)
        # Behavior: returns with leading explanatory line, then titles joined by newline.
        assert "已生成章节的标题列表" in result
        assert "第1章" in result
        assert "第2章" in result

    def test_extract_empty_returns_empty_string(self, generator: Any) -> None:
        assert generator._extract_chapter_titles_only("") == ""

    def test_extract_respects_max_chapters(self, generator: Any) -> None:
        # Build content with 20 chapters; cap at 5.
        lines = [f"第{i}章 标题{i}" for i in range(1, 21)]
        content = "\n".join(lines)
        result = generator._extract_chapter_titles_only(content, max_chapters=5)
        # Count "第N章" occurrences in result.
        import re

        matches = re.findall(r"第\d+章", result)
        assert len(matches) <= 5


# ---------------------------------------------------------------------------
# 5. _detect_location_placeholder_tokens — detect placeholder markers.
# ---------------------------------------------------------------------------


class TestDetectLocationPlaceholderTokens:
    def test_detect_returns_empty_for_real_location(self, generator: Any) -> None:
        assert generator._detect_location_placeholder_tokens("北荒寒塬 · 矿场") == []

    def test_detect_returns_empty_for_empty_input(self, generator: Any) -> None:
        assert generator._detect_location_placeholder_tokens("") == []
        assert generator._detect_location_placeholder_tokens(None) == []  # type: ignore[arg-type]

    def test_detect_finds_x_volume_marker(self, generator: Any) -> None:
        result = generator._detect_location_placeholder_tokens("第X卷")
        assert "第X卷" in result

    def test_detect_finds_tbd_marker(self, generator: Any) -> None:
        result = generator._detect_location_placeholder_tokens("TBD")
        assert "TBD/TODO" in result

    def test_detect_finds_chinese_tbd(self, generator: Any) -> None:
        result = generator._detect_location_placeholder_tokens("卷名待定")
        assert "卷名待定" in result


# ---------------------------------------------------------------------------
# 6. _normalize_consistency_text — synonym collapsing.
# ---------------------------------------------------------------------------


class TestNormalizeConsistencyText:
    def test_normalize_collapses_death_synonyms_to_shensi(self, generator: Any) -> None:
        # 陨落/殒落/殒命/死亡 → 身死
        assert "身死" in generator._normalize_consistency_text("敌人陨落于战场")
        assert "身死" in generator._normalize_consistency_text("殒命")
        assert "陨落" not in generator._normalize_consistency_text("陨落")

    def test_normalize_collapses_manifest_synonyms(self, generator: Any) -> None:
        assert "显字" in generator._normalize_consistency_text("法器显化")
        assert "显化" not in generator._normalize_consistency_text("显化")

    def test_normalize_collapses_first_occurrence_synonyms(self, generator: Any) -> None:
        assert "第一次" in generator._normalize_consistency_text("首次出现")
        assert "首次" not in generator._normalize_consistency_text("首次")

    def test_normalize_strips_whitespace(self, generator: Any) -> None:
        assert generator._normalize_consistency_text("  文本  ") == "文本"

    def test_normalize_handles_none_as_empty(self, generator: Any) -> None:
        assert generator._normalize_consistency_text(None) == ""  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 7. _compute_token_jaccard — set similarity with overlap list.
# ---------------------------------------------------------------------------


class TestComputeTokenJaccard:
    def test_jaccard_identical_token_sets_returns_one(self, generator: Any) -> None:
        tokens = ["秦昭野", "废脉", "金丹"]
        score, overlap = generator._compute_token_jaccard(tokens, tokens)
        assert score == 1.0
        assert sorted(overlap) == sorted(tokens)

    def test_jaccard_disjoint_returns_zero(self, generator: Any) -> None:
        a = ["甲", "乙"]
        b = ["丙", "丁"]
        score, overlap = generator._compute_token_jaccard(a, b)
        assert score == 0.0
        assert overlap == []

    def test_jaccard_empty_inputs_return_zero(self, generator: Any) -> None:
        score, overlap = generator._compute_token_jaccard([], ["甲"])
        assert score == 0.0
        assert overlap == []
        score, overlap = generator._compute_token_jaccard(["甲"], [])
        assert score == 0.0

    def test_jaccard_half_overlap_returns_half(self, generator: Any) -> None:
        # {a,b} vs {a,b,c,d}: overlap=2, union=4, score=0.5
        a = ["a", "b"]
        b = ["a", "b", "c", "d"]
        score, overlap = generator._compute_token_jaccard(a, b)
        assert score == 0.5
        assert sorted(overlap) == ["a", "b"]


# ---------------------------------------------------------------------------
# 8. _extract_chapter_number_from_content — fallback to 1 when no match.
# ---------------------------------------------------------------------------


class TestExtractChapterNumberFromContent:
    def test_extract_chinese_chapter_format(self, generator: Any) -> None:
        assert generator._extract_chapter_number_from_content("第42章 岁影噬档") == 42

    def test_extract_with_whitespace(self, generator: Any) -> None:
        assert generator._extract_chapter_number_from_content("第 7 章 标题") == 7

    def test_extract_english_chapter_format(self, generator: Any) -> None:
        assert generator._extract_chapter_number_from_content("Chapter 13: Title") == 13

    def test_extract_bracketed_format(self, generator: Any) -> None:
        assert generator._extract_chapter_number_from_content("【第5章】标题") == 5

    def test_extract_no_match_returns_default_one(self, generator: Any) -> None:
        # Documented behavior: returns 1 when no pattern matches.
        assert generator._extract_chapter_number_from_content("无章节标记") == 1
        assert generator._extract_chapter_number_from_content("") == 1


# ---------------------------------------------------------------------------
# 9 + 10. _extract_single_chapter + _extract_chapter_range_content — slice content.
# ---------------------------------------------------------------------------


class TestExtractChapterSlices:
    def _sample_content(self) -> str:
        # Use dash separator to match primary regex.
        return (
            "第1章 - 标题一\n内容一一\n内容一二\n"
            "第2章 - 标题二\n内容二一\n"
            "第3章 - 标题三\n内容三一\n"
        )

    def test_extract_single_chapter_returns_block(self, generator: Any) -> None:
        result = generator._extract_single_chapter(self._sample_content(), 2)
        assert "第2章" in result
        assert "内容二一" in result
        assert "第1章" not in result
        assert "第3章" not in result

    def test_extract_single_chapter_missing_returns_empty(self, generator: Any) -> None:
        assert generator._extract_single_chapter(self._sample_content(), 99) == ""
        assert generator._extract_single_chapter("", 1) == ""

    def test_extract_range_inclusive_both_ends(self, generator: Any) -> None:
        result = generator._extract_chapter_range_content(self._sample_content(), 1, 2)
        assert "第1章" in result
        assert "第2章" in result
        assert "第3章" not in result

    def test_extract_range_swapped_args_works(self, generator: Any) -> None:
        # Documented: end < start → swap.
        result = generator._extract_chapter_range_content(self._sample_content(), 3, 1)
        assert "第1章" in result
        assert "第2章" in result
        assert "第3章" in result

    def test_extract_range_empty_content_returns_empty(self, generator: Any) -> None:
        assert generator._extract_chapter_range_content("", 1, 5) == ""


# ---------------------------------------------------------------------------
# 11. _dedupe_required_sections_in_block — collapse duplicate section headers.
# ---------------------------------------------------------------------------


class TestDedupeRequiredSectionsInBlock:
    def test_dedupe_no_duplicates_returns_unchanged(self, generator: Any) -> None:
        block = "## 1. 基础元信息\n内容\n## 2. 张力与冲突\n内容"
        result, count = generator._dedupe_required_sections_in_block(block)
        assert count == 0
        assert result == block

    def test_dedupe_removes_second_occurrence_of_same_section(self, generator: Any) -> None:
        block = (
            "## 1. 基础元信息\n第一份\n"
            "## 2. 张力与冲突\n内容\n"
            "## 1. 基础元信息\n重复份\n"
        )
        result, count = generator._dedupe_required_sections_in_block(block)
        assert count == 1
        # First occurrence kept; second removed.
        assert result.count("## 1. 基础元信息") == 1

    def test_dedupe_empty_block_returns_empty_zero(self, generator: Any) -> None:
        result, count = generator._dedupe_required_sections_in_block("")
        assert result == ""
        assert count == 0

    def test_dedupe_keeps_non_canonical_section_numbers(self, generator: Any) -> None:
        # Section 8 doesn't exist in canonical required list — should be kept as-is.
        block = "## 1. 基础元信息\n## 8. 自定义节\n## 8. 自定义节\n"
        result, count = generator._dedupe_required_sections_in_block(block)
        # Non-canonical sections aren't deduplicated.
        assert count == 0
        assert result.count("## 8. 自定义节") == 2
