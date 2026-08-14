"""Regression tests for the chapter quality analyzer batch + report path."""
from __future__ import annotations

from chapter_quality_analyzer import ChapterQualityAnalyzer


def _make_novel(tmp_path):
    novel = tmp_path / "novel"
    chapters = novel / "chapters"
    chapters.mkdir(parents=True)
    (novel / "Novel_architecture.txt").write_text("arch", encoding="utf-8")
    (novel / "Novel_directory.txt").write_text("dir", encoding="utf-8")
    return novel


def test_detect_existing_chapter_numbers(tmp_path):
    novel = _make_novel(tmp_path)
    chapters = novel / "chapters"
    (chapters / "chapter_1.txt").write_text("a", encoding="utf-8")
    (chapters / "chapter_3.txt").write_text("b", encoding="utf-8")
    (chapters / "chapter_10.txt").write_text("c", encoding="utf-8")
    (chapters / "notes.txt").write_text("noise", encoding="utf-8")
    a = ChapterQualityAnalyzer(str(novel))
    assert a._detect_existing_chapter_numbers() == [1, 3, 10]


def test_report_does_not_crash_on_incomplete_entries(tmp_path):
    novel = _make_novel(tmp_path)
    a = ChapterQualityAnalyzer(str(novel))
    scores = {
        1: {d: 8.0 for d in a.get_dimension_names()},
        2: {d: 9.0 for d in a.get_dimension_names()},
    }
    scores[1]['综合评分'] = 8.0
    scores[2]['综合评分'] = 9.0
    # Missing chapter leaking through: no weighted-total key.
    scores[3] = {d: 1.0 for d in a.get_dimension_names()}
    report = a.generate_markdown_report(scores)
    assert isinstance(report, str)
    assert len(report) > 0
