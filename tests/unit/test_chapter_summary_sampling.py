"""Regression tests for summarize_recent_chapters continuity sampling.

Before the fix, combined_text[-4000:] only kept the tail of the most recent
chapter, losing all earlier-chapter continuity. The fix samples evenly across
all chapters (head+tail per chapter) so the summary covers every chapter.
"""
from __future__ import annotations

from pathlib import Path

from novel_generator import chapter as chapter_module


def _chapter_text(marker: str, size: int = 3000) -> str:
    """Build a chapter body where the marker is at both head and tail."""
    body = "x" * size
    return f"{marker}_HEAD\n{body}\n{marker}_TAIL"


def test_summary_samples_all_chapters_not_just_tail(monkeypatch) -> None:
    """The sampling must keep content markers from ALL input chapters.

    With 3 chapters of ~3000 chars each (9000 total > 4000 budget), the old
    [-4000:] slice would only contain ch3's tail. The fix samples head+tail
    from each chapter, so all three markers must appear in the prompt.
    """
    captured_prompt: list[str] = []

    class _StubAdapter:
        def invoke(self, prompt: str) -> str:
            captured_prompt.append(prompt)
            return "当前章节摘要: 测试摘要"

    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kw: _StubAdapter())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda _adapter, prompt, **_kw: _StubAdapter().invoke(prompt),
    )

    chapters = [_chapter_text("CH1"), _chapter_text("CH2"), _chapter_text("CH3")]
    chapter_module.summarize_recent_chapters(
        interface_format="openai",
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.3,
        max_tokens=2048,
        chapters_text_list=chapters,
        novel_number=4,
        chapter_info={},
        next_chapter_info={},
    )

    assert len(captured_prompt) == 1
    prompt_text = captured_prompt[0]
    # All three chapter markers must appear — proves even sampling works.
    assert "CH1_HEAD" in prompt_text, "ch1 head must be sampled"
    assert "CH2_HEAD" in prompt_text, "ch2 head must be sampled"
    assert "CH3_HEAD" in prompt_text, "ch3 head must be sampled"
    assert "CH1_TAIL" in prompt_text, "ch1 tail must be sampled"
    assert "CH2_TAIL" in prompt_text, "ch2 tail must be sampled"
    assert "CH3_TAIL" in prompt_text, "ch3 tail must be sampled"


def test_summary_single_chapter_falls_back_to_tail(monkeypatch) -> None:
    """With a single chapter, tail-slice fallback is acceptable."""
    captured_prompt: list[str] = []

    class _StubAdapter:
        def invoke(self, prompt: str) -> str:
            captured_prompt.append(prompt)
            return "章节摘要: 摘要"

    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kw: _StubAdapter())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda _adapter, prompt, **_kw: _StubAdapter().invoke(prompt),
    )

    big_chapter = "START_MARKER\n" + "y" * 6000 + "\nEND_MARKER"
    chapter_module.summarize_recent_chapters(
        interface_format="openai",
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.3,
        max_tokens=2048,
        chapters_text_list=[big_chapter],
        novel_number=2,
        chapter_info={},
        next_chapter_info={},
    )

    assert len(captured_prompt) == 1
    prompt_text = captured_prompt[0]
    # Single chapter: tail-slice keeps END_MARKER but may drop START_MARKER.
    assert "END_MARKER" in prompt_text


def test_summary_empty_chapters_returns_empty(monkeypatch) -> None:
    """All-empty chapter list must return empty string, not crash."""
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kw: object())
    result = chapter_module.summarize_recent_chapters(
        interface_format="openai",
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.3,
        max_tokens=2048,
        chapters_text_list=["", "", ""],
        novel_number=4,
        chapter_info={},
        next_chapter_info={},
    )
    assert result == ""
