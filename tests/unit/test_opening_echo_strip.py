# -*- coding: utf-8 -*-
"""Tests for strip_opening_echo: removes verbatim prev-chapter-ending echo
from a new chapter's opening. A recurring web-fiction tic where the LLM
re-states the previous chapter's last sentences as the new chapter's
opening, despite prompt rules forbidding it (8.5% of chapters in a real
run, concentrated in the golden opening chapters 1->2->3->4).
"""
import pytest

from novel_generator.tic_fixer import strip_opening_echo


@pytest.mark.unit
def test_no_echo_returns_unchanged():
    body = "秦昭野推开门，冷风灌入。一封血书静静躺在门槛上。"
    prev = "老黄转身离去，背影消失在风雪中。"
    out, stats = strip_opening_echo(body, prev)
    assert out == body
    assert stats["echo_len"] == 0


@pytest.mark.unit
def test_strips_leading_verbatim_echo_real_sample():
    """Real sample: ch2 opening echoed ch1's closing paragraph verbatim."""
    prev_ending = (
        "少女跟在他身后，目光始终没有离开他的背影。"
        "两人的身影渐渐消失在通道深处。"
        "溶洞重新恢复了寂静，只有灵泉上方那层淡淡的雾气，还在缓缓流动，像是在诉说着什么。"
    )
    new_body = (
        "溶洞重新恢复了寂静，只有灵泉上方那层淡淡的雾气，还在缓缓流动，像是在诉说着什么。"
        "\n\n秦昭野盘膝坐在泉边，缓缓睁开眼，目光越过那层流动的薄雾。"
    )
    out, stats = strip_opening_echo(new_body, prev_ending)
    assert "溶洞重新恢复了寂静" not in out
    assert out.startswith("秦昭野盘膝坐在泉边")
    assert stats["echo_len"] >= 25


@pytest.mark.unit
def test_strips_echo_then_preserves_rest():
    prev_ending = (
        "夜色渐深，矿牢重归死寂。唯有秦昭野的呼吸声，如同战鼓般，"
        "一下，一下，敲击着未来的大门。"
    )
    new_body = (
        "夜色渐深，矿牢重归死寂。唯有秦昭野的呼吸声，如同战鼓般，"
        "一下，一下，敲击着未来的大门。那声音在狭窄的甬道里回荡，"
        "起初微弱，却随着他胸腔的起伏逐渐变得沉稳有力。"
    )
    out, stats = strip_opening_echo(new_body, prev_ending)
    assert out.startswith("那声音在狭窄的甬道里回荡")
    assert stats["echo_len"] >= 25


@pytest.mark.unit
def test_preserves_chapter_title_line():
    """Title line (第X章) must survive untouched; only the body echo is stripped."""
    prev_ending = (
        "边荒的黎明，终于到来了。溶洞重新恢复了寂静，"
        "只有灵泉上方的雾气还在缓缓流动着。"
    )
    content = (
        "第2章 废脉与天书\n\n"
        "边荒的黎明，终于到来了。溶洞重新恢复了寂静，"
        "只有灵泉上方的雾气还在缓缓流动着。"
        "\n\n秦昭野盘膝坐在泉边，缓缓睁开眼。"
    )
    out, stats = strip_opening_echo(content, prev_ending)
    assert out.startswith("第2章 废脉与天书")
    body_only = out.split("\n", 1)[-1]
    assert "边荒的黎明，终于到来了" not in body_only
    assert stats["echo_len"] >= 25


@pytest.mark.unit
def test_short_coincidental_match_not_stripped():
    """A short coincidental overlap (e.g. a character name) must not trigger."""
    prev_ending = "秦昭野望着远方，心中百感交集。" * 5
    new_body = "秦昭野推开石门，一道金光扑面而来。" * 3
    out, stats = strip_opening_echo(new_body, prev_ending)
    assert out == new_body
    assert stats["echo_len"] == 0


@pytest.mark.unit
def test_empty_or_short_inputs_noop():
    assert strip_opening_echo("", "anything")[0] == ""
    assert strip_opening_echo("anything", "")[0] == "anything"
    short = "短"
    assert strip_opening_echo(short, "x" * 100)[0] == short
