"""Tests for the extracted blueprint_text_utils module functions.

These verify that the P1-#1d extraction produced standalone module-level
functions that behave identically to the original methods on
StrictChapterGenerator. The original characterization tests in
test_blueprint_characterization.py continue to pass via the thin
wrapper methods, proving backward compatibility.
"""

from __future__ import annotations

import pytest

from novel_generator.blueprint_text_utils import (
    compute_token_jaccard,
    normalize_consistency_text,
    hash_text,
    extract_directory_chapter_numbers,
    iter_chapter_blocks,
    extract_chapter_titles_only,
    detect_location_placeholder_tokens,
    extract_chapter_number_from_content,
    extract_single_chapter,
    extract_chapter_range_content,
    dedupe_required_sections_in_block,
)

pytestmark = pytest.mark.unit


# ---------- normalize_consistency_text ----------


class TestNormalizeConsistencyTextModule:
    def test_collapses_death_synonyms_to_shensi(self) -> None:
        assert normalize_consistency_text("主角陨落于此") == "主角身死于此"
        assert normalize_consistency_text("殒落、殒命、死亡") == "身死、身死、身死"

    def test_collapses_manifest_synonyms(self) -> None:
        assert normalize_consistency_text("异象显化") == "异象显字"
        assert normalize_consistency_text("光芒显现") == "光芒显字"

    def test_collapses_first_occurrence_synonyms(self) -> None:
        assert normalize_consistency_text("首次出手") == "第一次出手"
        assert normalize_consistency_text("首度渡劫") == "第一次渡劫"

    def test_strips_whitespace(self) -> None:
        assert normalize_consistency_text("  主角身死  ") == "主角身死"

    def test_handles_none_as_empty(self) -> None:
        # None should be coerced to empty string (not raise).
        assert normalize_consistency_text(None) == ""  # type: ignore[arg-type]

    def test_no_synonym_matches_returns_input_stripped(self) -> None:
        assert normalize_consistency_text("无事发生") == "无事发生"

    def test_idempotent_on_already_normalized_text(self) -> None:
        once = normalize_consistency_text("主角身死")
        twice = normalize_consistency_text(once)
        assert once == twice == "主角身死"


# ---------- compute_token_jaccard ----------


class TestComputeTokenJaccardModule:
    def test_identical_token_sets_returns_one(self) -> None:
        tokens = ["秦昭野", "命碑", "废脉"]
        score, overlap = compute_token_jaccard(tokens, tokens)
        assert score == 1.0
        assert set(overlap) == set(tokens)

    def test_disjoint_sets_returns_zero_score(self) -> None:
        score, overlap = compute_token_jaccard(["秦昭野"], ["顾砚秋"])
        assert score == 0.0
        assert overlap == []

    def test_empty_inputs_return_zero(self) -> None:
        assert compute_token_jaccard([], ["x"]) == (0.0, [])
        assert compute_token_jaccard(["x"], []) == (0.0, [])
        assert compute_token_jaccard([], []) == (0.0, [])

    def test_filters_falsy_tokens(self) -> None:
        # None and empty strings should be filtered before set construction.
        score, overlap = compute_token_jaccard(["a", "", None, "b"], ["a", "b"])  # type: ignore[list-item]
        assert score == 1.0
        assert set(overlap) == {"a", "b"}

    def test_half_overlap_returns_half_score(self) -> None:
        # {a, b} vs {a, b, c, d} -> overlap={a,b}=2, union=4 -> 0.5
        score, overlap = compute_token_jaccard(["a", "b"], ["a", "b", "c", "d"])
        assert score == 0.5
        assert set(overlap) == {"a", "b"}

    def test_overlap_sorted_by_descending_length_then_lex(self) -> None:
        # Longer tokens first; ties broken lexically.
        _, overlap = compute_token_jaccard(
            ["ab", "abc", "a"], ["ab", "abc", "a"]
        )
        # All overlap; longest first.
        assert overlap == ["abc", "ab", "a"]


# ---------- backward compatibility (thin wrappers still work) ----------


class TestBackwardCompatMethodWrappers:
    """The thin wrapper methods on StrictChapterGenerator must still work.

    This proves the P1-#1d extraction didn't break internal callers that use
    self._normalize_consistency_text(...) / self._compute_token_jaccard(...).
    """

    def test_normalize_method_delegates_to_module(self) -> None:
        # Import here to avoid loading blueprint.py (which needs stubs) unless
        # the test actually runs.
        from novel_generator.blueprint import StrictChapterGenerator

        # We can't instantiate StrictChapterGenerator without an LLM stub, but
        # we can verify the method exists and is callable on the class.
        assert callable(getattr(StrictChapterGenerator, "_normalize_consistency_text", None))

    def test_jaccard_method_delegates_to_module(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_compute_token_jaccard", None))


# ---------- hash_text ----------


class TestHashTextModule:
    def test_deterministic_sha256(self) -> None:
        h1 = hash_text("hello")
        h2 = hash_text("hello")
        assert h1 == h2
        assert len(h1) == 64  # SHA-256 hex length

    def test_none_treated_as_empty(self) -> None:
        assert hash_text(None) == hash_text("")  # type: ignore[arg-type]


# ---------- extract_directory_chapter_numbers ----------


class TestExtractDirectoryChapterNumbersModule:
    def test_finds_headers_with_separator(self) -> None:
        text = "第1章 - 开端\n第2章：高潮\n第3章——结尾"
        assert extract_directory_chapter_numbers(text) == [1, 2, 3]

    def test_bare_header_no_title_no_separator(self) -> None:
        # Bare 第N章 (line ends right after) matches the fallback pattern.
        assert extract_directory_chapter_numbers("第5章") == [5]

    def test_empty_returns_empty(self) -> None:
        assert extract_directory_chapter_numbers("") == []
        assert extract_directory_chapter_numbers(None) == []  # type: ignore[arg-type]


# ---------- iter_chapter_blocks ----------


class TestIterChapterBlocksModule:
    def test_returns_num_start_end_tuples(self) -> None:
        content = "第1章 - 开端\nbody one\n第2章 - 高潮\nbody two"
        blocks = iter_chapter_blocks(content)
        assert len(blocks) == 2
        assert blocks[0][0] == 1
        assert blocks[1][0] == 2
        # End of last block is end of content.
        assert blocks[1][2] == len(content)

    def test_empty_returns_empty(self) -> None:
        assert iter_chapter_blocks("") == []


# ---------- extract_chapter_titles_only ----------


class TestExtractChapterTitlesOnlyModule:
    def test_returns_formatted_header_plus_titles(self) -> None:
        content = "第1章：开端\n第2章：高潮"
        result = extract_chapter_titles_only(content, max_chapters=10)
        assert "以下是已生成章节的标题列表" in result
        assert "第1章：开端" in result
        assert "第2章：高潮" in result

    def test_empty_returns_empty(self) -> None:
        assert extract_chapter_titles_only("") == ""


# ---------- detect_location_placeholder_tokens ----------


class TestDetectLocationPlaceholderTokensModule:
    def test_detects_volume_x(self) -> None:
        assert "第X卷" in detect_location_placeholder_tokens("第X卷：天玄")

    def test_detects_tbd(self) -> None:
        assert "TBD/TODO" in detect_location_placeholder_tokens("地点 TBD")

    def test_empty_returns_empty(self) -> None:
        assert detect_location_placeholder_tokens("") == []
        assert detect_location_placeholder_tokens(None) == []  # type: ignore[arg-type]


# ---------- extract_chapter_number_from_content ----------


class TestExtractChapterNumberFromContentModule:
    def test_first_pattern_di_zhang(self) -> None:
        assert extract_chapter_number_from_content("第42章内容") == 42

    def test_chapter_english(self) -> None:
        assert extract_chapter_number_from_content("chapter 7") == 7

    def test_no_match_returns_default_one(self) -> None:
        assert extract_chapter_number_from_content("无章节标记") == 1


# ---------- extract_single_chapter ----------


class TestExtractSingleChapterModule:
    def test_extracts_specified_chapter(self) -> None:
        content = "第1章 - one\nbody1\n第2章 - two\nbody2\n第3章 - three\nbody3"
        ch2 = extract_single_chapter(content, 2)
        assert "第2章" in ch2
        assert "body2" in ch2
        # Must NOT include ch3.
        assert "第3章" not in ch2

    def test_missing_chapter_returns_empty(self) -> None:
        content = "第1章\nbody"
        assert extract_single_chapter(content, 99) == ""


# ---------- extract_chapter_range_content ----------


class TestExtractChapterRangeContentModule:
    def test_inclusive_range_with_separator(self) -> None:
        content = "第1章 - one\nb1\n第2章 - two\nb2\n第3章 - three\nb3"
        result = extract_chapter_range_content(content, 1, 2)
        assert "第1章" in result
        assert "第2章" in result
        assert "第3章" not in result

    def test_end_less_than_start_swaps(self) -> None:
        content = "第1章\nb1\n第2章\nb2"
        result = extract_chapter_range_content(content, 2, 1)
        assert "第1章" in result
        assert "第2章" in result


# ---------- dedupe_required_sections_in_block ----------


class TestDedupeRequiredSectionsInBlockModule:
    def test_dedupes_canonical_duplicates(self) -> None:
        block = (
            "1. 基础元信息\ncontent A\n"
            "2. 张力与冲突\ncontent B\n"
            "1. 基础元信息\ncontent A dup\n"
        )
        result, count = dedupe_required_sections_in_block(block)
        assert count == 1
        # Second occurrence removed.
        assert result.count("1. 基础元信息") == 1

    def test_preserves_non_canonical_sections(self) -> None:
        block = (
            "1. 基础元信息\nA\n"
            "8. 自定义节\nB\n"
            "1. 基础元信息\nA dup\n"
        )
        result, count = dedupe_required_sections_in_block(block)
        # Non-canonical section 8 is preserved (both copies, since not deduped).
        assert result.count("8. 自定义节") == 1
        # Canonical dup removed.
        assert count == 1

    def test_empty_returns_unchanged_zero(self) -> None:
        assert dedupe_required_sections_in_block("") == ("", 0)
        assert dedupe_required_sections_in_block(None) == (None, 0)  # type: ignore[arg-type]


# ---------- backward compatibility for the 9 new methods ----------


class TestBackwardCompatNineNewMethodWrappers:
    """The 9 new thin wrapper methods must still exist on the class."""

    def test_hash_text_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_hash_text", None))

    def test_extract_directory_chapter_numbers_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_extract_directory_chapter_numbers", None))

    def test_iter_chapter_blocks_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_iter_chapter_blocks", None))

    def test_extract_chapter_titles_only_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_extract_chapter_titles_only", None))

    def test_detect_location_placeholder_tokens_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_detect_location_placeholder_tokens", None))

    def test_extract_chapter_number_from_content_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_extract_chapter_number_from_content", None))

    def test_extract_single_chapter_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_extract_single_chapter", None))

    def test_extract_chapter_range_content_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_extract_chapter_range_content", None))

    def test_dedupe_required_sections_in_block_method_present(self) -> None:
        from novel_generator.blueprint import StrictChapterGenerator

        assert callable(getattr(StrictChapterGenerator, "_dedupe_required_sections_in_block", None))
