# -*- coding: utf-8 -*-
"""Tests for _fix_missing_beats targeted ending-segment rewrite + the split helper.

The fix moved from whole-chapter rewrite (which dropped the mid-chapter
confrontation -> 文本断层) to rewriting only the ending segment. The split
must keep the head verbatim; the beat-fix candidate loop now splices a
rewritten tail back onto the head.
"""
from __future__ import annotations

from typing import cast

from novel_generator.quality_loop_controller import QualityLoopController


def test_split_ending_keeps_head_verbatim_and_short_tail():
    text = "起。" * 400 + "承转合段落。主角退让，刻入因果逆乱气息。"
    head, tail = QualityLoopController._split_ending_segment(text, ratio=0.7)
    # head must be a verbatim prefix of the input
    assert text.startswith(head)
    assert head + tail == text or head + "\n" + tail == text
    # tail is the minority
    assert len(tail) < len(head)


def test_split_ending_paragraph_boundary_preferred():
    text = "段落一内容。" + "句。" * 300 + "\n\n段落二高潮解决，因果逆乱落地。" + "句。" * 50
    head, tail = QualityLoopController._split_ending_segment(text, ratio=0.7)
    assert text.startswith(head)
    # split should land on the blank-line boundary when present
    assert "\n" in head


def test_split_ending_short_content_returns_empty_tail():
    short = "只有几句话，无法切分。"
    head, tail = QualityLoopController._split_ending_segment(short)
    assert head == short
    assert tail == ""


def test_split_ending_clamps_ratio():
    text = "句。" * 2000
    head, tail = QualityLoopController._split_ending_segment(text, ratio=0.99)
    # ratio clamped to 0.85 -> head is at most ~85%
    assert len(head) <= int(len(text) * 0.86) + 5
    head2, tail2 = QualityLoopController._split_ending_segment(text, ratio=0.1)
    # ratio floored at 0.5 -> head at least ~50%
    assert len(head2) >= int(len(text) * 0.49)


def test_fix_missing_beats_targeted_preserves_head_when_beats_land(tmp_path):
    """The targeted rewrite must keep the head verbatim and only swap the
    ending. Verify the returned chapter still begins with the original head."""
    bp_dir = tmp_path / "chapter_blueprints"
    bp_dir.mkdir(parents=True)
    (bp_dir / "chapter_7.txt").write_text(
        "## 4. 伏笔与信息差\n本章植入伏笔：古碑残留“因果逆乱”气息。\n"
        "## 6. 剧情精要\n高潮：反派切断主角探查。\n收尾：主角退让但将“因果逆乱”刻入神魂。\n",
        encoding="utf-8",
    )
    # head is the chapter bulk (confrontation setup); tail is the ending
    # segment that dropped the beat. Total must clear the 1200-char split
    # threshold and head must stay under ~70% so the split keeps it verbatim.
    head = "前文对峙铺垫。" * 90
    drifted_tail = "顾砚秋说蜡没去干净，主角空手离开。" * 34
    drifted = head + "\n\n" + drifted_tail

    returned_tail = "主角退让，但在双手合拢瞬间将因果逆乱气息刻入神魂，离开。"

    ctl = cast(QualityLoopController, cast(object, type("_C", (), {
        "novel_path": str(tmp_path),
        "_current_chapter": 0,
        "_current_rewrite_content": "",
    })()))

    def _stub_invoke(prompt):
        return returned_tail

    ctl._invoke_rewrite = _stub_invoke  # type: ignore[attr-defined]
    out = QualityLoopController._fix_missing_beats(ctl, drifted, 7)
    assert "因果逆乱" in out
    # the head must survive untouched in the result
    assert out.startswith(head)


def test_fix_missing_beats_targeted_falls_back_for_short_chapter(tmp_path):
    """Short chapters can't be split -> whole-chapter rewrite path."""
    bp_dir = tmp_path / "chapter_blueprints"
    bp_dir.mkdir(parents=True)
    (bp_dir / "chapter_7.txt").write_text(
        "## 6. 剧情精要\n收尾：将“因果逆乱”刻入神魂。\n", encoding="utf-8",
    )
    short_drifted = "很短的一章，什么收获都没有。"  # < 1200 chars, no split
    full_rewrite = "主角将因果逆乱气息刻入神魂后离开。"

    ctl = cast(QualityLoopController, cast(object, type("_C", (), {
        "novel_path": str(tmp_path),
        "_current_chapter": 0,
        "_current_rewrite_content": "",
    })()))
    captured = []
    def _stub(prompt):
        captured.append(prompt)
        return full_rewrite
    ctl._invoke_rewrite = _stub  # type: ignore[attr-defined]
    out = QualityLoopController._fix_missing_beats(ctl, short_drifted, 7)
    assert "因果逆乱" in out
    # short-chapter path asks for the FULL chapter, not just the tail
    assert any("完整章节正文" in c for c in captured)
