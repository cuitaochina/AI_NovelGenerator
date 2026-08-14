"""Regression test for enrich_chapter_text truncation guard.

Before the fix, enrich_chapter_text returned the LLM output unconditionally,
which could replace a good chapter with a truncated/corrupted version.
The fix only accepts enriched text that is >= 80% of the original length.
"""
from __future__ import annotations

from novel_generator import finalization as fin_module


def test_enrich_keeps_original_when_enriched_is_truncated(monkeypatch) -> None:
    """A truncated enriched response must NOT replace the original."""
    original = "正文内容" * 2000  # ~8000 chars
    truncated = "截断" * 10  # ~20 chars -- far below 80%

    monkeypatch.setattr(fin_module, "create_llm_adapter", lambda **_kw: type("A", (), {"invoke": lambda self, p: truncated})())
    monkeypatch.setattr(fin_module, "invoke_with_cleaning", lambda _adapter, _prompt: truncated)

    result = fin_module.enrich_chapter_text(
        chapter_text=original,
        word_number=10000,
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.5,
        interface_format="openai",
        max_tokens=8000,
    )
    assert result == original, "must keep original when enriched is truncated"


def test_enrich_accepts_longer_output(monkeypatch) -> None:
    """A genuinely longer enriched response must replace the original."""
    original = "正文" * 500  # ~1000 chars
    enriched = "扩写后的丰富正文" * 1500  # ~12000 chars -- 1.2x of target

    monkeypatch.setattr(fin_module, "create_llm_adapter", lambda **_kw: type("A", (), {"invoke": lambda self, p: enriched})())
    monkeypatch.setattr(fin_module, "invoke_with_cleaning", lambda _adapter, _prompt: enriched)

    result = fin_module.enrich_chapter_text(
        chapter_text=original,
        word_number=10000,
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.5,
        interface_format="openai",
        max_tokens=8000,
    )
    assert result == enriched, "must accept longer enriched text"


def test_enrich_returns_original_on_empty_response(monkeypatch) -> None:
    """An empty LLM response must return the original."""
    original = "原文内容" * 100

    monkeypatch.setattr(fin_module, "create_llm_adapter", lambda **_kw: type("A", (), {"invoke": lambda self, p: ""})())
    monkeypatch.setattr(fin_module, "invoke_with_cleaning", lambda _adapter, _prompt: "")

    result = fin_module.enrich_chapter_text(
        chapter_text=original,
        word_number=10000,
        api_key="",
        base_url="",
        model_name="test",
        temperature=0.5,
        interface_format="openai",
        max_tokens=8000,
    )
    assert result == original
