"""回归测试：style_polisher 超长章节润色不得静默丢失尾部内容。

历史缺陷：polish_chapter_style 默认 max_input_chars=12000，章节超过该长度时
仅润色前段并直接返回，导致尾部内容被静默丢弃。调用方长度校验
(len(polished) >= len(original)*0.7) 无法发现这种丢失。
"""
import pytest

from novel_generator.style_polisher import polish_chapter_style


class _FakeAdapter:
    """记录收到的 prompt 并按规则返回润色后的正文。"""

    def __init__(self, echo_prefix="润色后"):
        self.echo_prefix = echo_prefix
        self.received_body = ""
        self.calls = 0

    def invoke(self, prompt):
        self.calls += 1
        marker = "【原文】"
        idx = prompt.find(marker)
        body = prompt[idx + len(marker):] if idx >= 0 else prompt
        self.received_body = body
        return self.echo_prefix + body


def _build_chapter(total_chars: int) -> str:
    title = "第1章 测试章节\n"
    body_unit = "他拔剑而起，剑光如匹练横空，斩向那道虚影。"
    needed = total_chars - len(title)
    reps = needed // len(body_unit) + 1
    return title + (body_unit * reps)[:needed]


def test_short_chapter_passes_through_unchanged_behavior():
    adapter = _FakeAdapter()
    chapter = _build_chapter(2000)
    result = polish_chapter_style(chapter, adapter)
    assert result is not None
    assert adapter.calls == 1
    assert "第1章" in adapter.received_body


def test_long_chapter_tail_is_preserved():
    adapter = _FakeAdapter()
    chapter = _build_chapter(15000)
    tail_marker = "尾部唯一标记内容X"
    chapter_with_tail = chapter + tail_marker

    result = polish_chapter_style(chapter_with_tail, adapter, max_input_chars=12000)

    assert result is not None
    assert tail_marker in result, "润色后尾部内容丢失"
    assert tail_marker not in adapter.received_body
    assert len(result) >= len(chapter_with_tail) * 0.9


def test_failure_returns_none_and_keeps_tail_logic_safe():
    class _BoomAdapter:
        calls = 0

        def invoke(self, prompt):
            self.calls += 1
            raise RuntimeError("LLM down")

    adapter = _BoomAdapter()
    chapter = _build_chapter(2000)
    assert polish_chapter_style(chapter, adapter) is None
    assert adapter.calls == 1


def test_empty_input_returns_none():
    assert polish_chapter_style("", _FakeAdapter()) is None
    assert polish_chapter_style("   \n  ", _FakeAdapter()) is None
