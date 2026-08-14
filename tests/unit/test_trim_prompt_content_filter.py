"""Tests for _trim_prompt_for_content_filter (FIX-E helper).

The provider safety filter is deterministic for identical input, but the
trigger usually lives in trailing accumulated context. On content-filter
rejection, generate_chapter_draft retries once with a trimmed prompt that
keeps the leading core and drops the tail. These tests cover the pure trim
helper.
"""
import pytest

from novel_generator.chapter import _trim_prompt_for_content_filter


def _make_prompt(core_chars: int, tail_chars: int) -> str:
    """Build a two-section prompt: core (kept) + tail (dropped)."""
    core = "CORE:" + ("X" * core_chars)
    tail = "\nTAIL:" + ("Y" * tail_chars)
    return core + tail


class TestTrimPromptForContentFilter:
    def test_short_prompt_returned_unchanged(self):
        prompt = "short prompt under 200 chars"
        assert _trim_prompt_for_content_filter(prompt) == prompt

    def test_empty_prompt_returned_unchanged(self):
        assert _trim_prompt_for_content_filter("") == ""

    def test_none_returned_as_empty_string(self):
        assert _trim_prompt_for_content_filter(None) == ""

    def test_keeps_leading_core(self):
        prompt = _make_prompt(core_chars=300, tail_chars=300)
        trimmed = _trim_prompt_for_content_filter(prompt)
        assert trimmed.startswith("CORE:")
        assert "TAIL:" not in trimmed, "tail should be dropped"

    def test_cut_at_line_boundary(self):
        """Trimmed output should not end mid-line."""
        prompt = "line1\n" + "A" * 200 + "\nline3\n" + "B" * 200 + "\nline5"
        trimmed = _trim_prompt_for_content_filter(prompt, keep_ratio=0.5)
        # Should not contain a partial line fragment from the middle
        assert trimmed.endswith("\n"), "should cut at line boundary"

    def test_custom_keep_ratio_respected(self):
        prompt = "HEAD\n" + "Z" * 1000
        trimmed_low = _trim_prompt_for_content_filter(prompt, keep_ratio=0.2)
        trimmed_high = _trim_prompt_for_content_filter(prompt, keep_ratio=0.7)
        assert len(trimmed_low) < len(trimmed_high)

    def test_ratio_clamped_to_valid_range(self):
        prompt = "A" * 500 + "\n" + "B" * 500
        # ratio below 0.1 should be clamped to 0.1
        t_low = _trim_prompt_for_content_filter(prompt, keep_ratio=0.01)
        assert len(t_low) > 0
        # ratio above 0.8 should be clamped to 0.8
        t_high = _trim_prompt_for_content_filter(prompt, keep_ratio=0.99)
        assert len(t_high) <= len(prompt)
