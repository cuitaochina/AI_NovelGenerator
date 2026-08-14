# -*- coding: utf-8 -*-
"""Tests for ChapterContinuityValidator — Jaccard similarity repetition detection."""

import json
from pathlib import Path

import pytest

from novel_generator.validators.chapter_continuity_validator import (
    ChapterContinuityValidator,
)


def _make_chapter_record(
    tmp_path: Path, chapter_num: int, summary: str, excerpt: str = "", **extra
) -> Path:
    """Create a story_ledger chapter JSON record and return the ledger directory."""
    ledger_dir = tmp_path / "story_ledger" / "chapters"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "chapter_number": chapter_num,
        "chapter_summary": summary,
        "chapter_excerpt": excerpt or summary[:500],
        **extra,
    }
    path = ledger_dir / f"chapter_{chapter_num:06d}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return ledger_dir.parent


def _make_chapter_txt(tmp_path: Path, chapter_num: int, text: str) -> Path:
    """Create a chapters/ txt file and return the novel root."""
    ch_dir = tmp_path / "chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    path = ch_dir / f"chapter_{chapter_num}.txt"
    path.write_text(text, encoding="utf-8")
    return tmp_path


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def novel_with_prev_chapter(tmp_path: Path) -> Path:
    """Novel root with a chapter 5 ledger record containing long summary."""
    ending_text = "铁山啊铁山，你这废物竟敢背叛宗门。铁山大笑着说不可能。"
    _make_chapter_record(tmp_path, 5, ending_text)
    return tmp_path


@pytest.fixture()
def novel_with_txt_fallback(tmp_path: Path) -> Path:
    """Novel root with a chapter_3.txt but no ledger record."""
    _make_chapter_txt(tmp_path, 3, "A" * 200 + "测试文本结尾内容" + "B" * 100)
    return tmp_path


@pytest.fixture()
def novel_empty(tmp_path: Path) -> Path:
    """Empty novel root."""
    return tmp_path


# ---------------------------------------------------------------------------
# _char_bigrams
# ---------------------------------------------------------------------------


class TestCharBigrams:
    def test_basic_bigrams(self) -> None:
        v = ChapterContinuityValidator()
        bigrams = v._char_bigrams("你好世界")
        assert "你好" in bigrams
        assert "好世" in bigrams
        assert "世界" in bigrams

    def test_strips_cjk_punctuation(self) -> None:
        v = ChapterContinuityValidator()
        bigrams = v._char_bigrams("你，好。世！界")
        assert "你好" in bigrams
        assert "好世" in bigrams
        assert "世界" in bigrams

    def test_empty_string(self) -> None:
        v = ChapterContinuityValidator()
        assert v._char_bigrams("") == set()

    def test_single_char(self) -> None:
        v = ChapterContinuityValidator()
        assert v._char_bigrams("你") == set()


# ---------------------------------------------------------------------------
# _jaccard_similarity
# ---------------------------------------------------------------------------


class TestJaccardSimilarity:
    def test_identical_sets(self) -> None:
        v = ChapterContinuityValidator()
        assert v._jaccard_similarity({"a", "b"}, {"a", "b"}) == 1.0

    def test_disjoint_sets(self) -> None:
        v = ChapterContinuityValidator()
        assert v._jaccard_similarity({"a"}, {"b"}) == 0.0

    def test_partial_overlap(self) -> None:
        v = ChapterContinuityValidator()
        sim = v._jaccard_similarity({"a", "b", "c"}, {"b", "c", "d"})
        assert 0.0 < sim < 1.0
        assert abs(sim - 0.5) < 0.01

    def test_empty_both(self) -> None:
        v = ChapterContinuityValidator()
        assert v._jaccard_similarity(set(), set()) == 0.0


# ---------------------------------------------------------------------------
# _get_previous_chapter_text
# ---------------------------------------------------------------------------


class TestGetPreviousChapterText:
    def test_reads_from_ledger_json(self, novel_with_prev_chapter: Path) -> None:
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        text = v._get_previous_chapter_text(6)
        assert "铁山" in text

    def test_falls_back_to_txt(self, novel_with_txt_fallback: Path) -> None:
        v = ChapterContinuityValidator(str(novel_with_txt_fallback))
        text = v._get_previous_chapter_text(4)
        assert "测试文本结尾内容" in text

    def test_returns_empty_when_no_prev(self, novel_empty: Path) -> None:
        v = ChapterContinuityValidator(str(novel_empty))
        assert v._get_previous_chapter_text(99) == ""

    def test_returns_empty_when_no_novel_path(self) -> None:
        v = ChapterContinuityValidator()
        assert v._get_previous_chapter_text(5) == ""


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


class TestValidate:
    def test_detects_repetition(self, novel_with_prev_chapter: Path) -> None:
        """Opening text identical to previous chapter ending should be flagged."""
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        # Use the same text as the previous chapter ending
        current_text = "铁山啊铁山，你这废物竟敢背叛宗门。铁山大笑着说不可能。后续内容展开。"
        errors = v.validate(current_text, 6)
        assert len(errors) == 1
        assert "重复度" in errors[0]

    def test_no_repetition_passes(self, novel_with_prev_chapter: Path) -> None:
        """Completely different text should pass."""
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        current_text = "清晨的阳光洒在山谷之间，鸟儿在枝头欢快地歌唱。"
        errors = v.validate(current_text, 6)
        assert errors == []

    def test_chapter_1_skipped(self, novel_with_prev_chapter: Path) -> None:
        """Chapter 1 has no previous chapter, so always passes."""
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        errors = v.validate("任何文本", 1)
        assert errors == []

    def test_no_chapter_num_skipped(self, novel_with_prev_chapter: Path) -> None:
        """Without chapter_num, validation is skipped."""
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        errors = v.validate("任何文本")
        assert errors == []

    def test_no_novel_path_skipped(self) -> None:
        """Without novel_path, validation is skipped."""
        v = ChapterContinuityValidator()
        assert v.validate("任何文本", 5) == []

    def test_empty_text_passes(self, novel_with_prev_chapter: Path) -> None:
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        assert v.validate("", 6) == []

    def test_similarity_score_in_message(self, novel_with_prev_chapter: Path) -> None:
        v = ChapterContinuityValidator(str(novel_with_prev_chapter))
        current_text = "铁山啊铁山，你这废物竟敢背叛宗门。铁山大笑着说不可能。"
        errors = v.validate(current_text, 6)
        assert len(errors) == 1
        # Should contain a numeric similarity score
        assert "0." in errors[0]
