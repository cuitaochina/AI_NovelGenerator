"""FIX: enrich_chapter_text has no upper-bound guard against word-count bloat.

The enrichment prompt asks the LLM to expand toward word_number chars, but the
LLM can return 2-3.5x the target (padding, hallucinated content). The existing
guard only rejects shrinkage (<80% of original). An upper bound is needed so
bloated enrichment is rejected and the original (coherent) text is kept.
"""
from __future__ import annotations

from novel_generator import finalization as fin_module


def _mock(monkeypatch, enriched: str):
    monkeypatch.setattr(
        fin_module, "create_llm_adapter",
        lambda **_kw: type("A", (), {"invoke": lambda self, p: enriched})(),
    )
    monkeypatch.setattr(fin_module, "invoke_with_cleaning", lambda _a, _p: enriched)


def test_enrich_rejects_severe_bloat(monkeypatch) -> None:
    """Enriched text at 2.5x target must be rejected; keep the original."""
    original = "正文" * 500          # ~1000 chars
    bloated = "水" * 25000           # 25000 chars -- 2.5x of target 10000
    _mock(monkeypatch, bloated)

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
    assert result == original, "must keep original when enriched is severely bloated"


def test_enrich_accepts_moderate_overshoot(monkeypatch) -> None:
    """Enriched text at 1.4x target is acceptable; should replace the original."""
    original = "正文" * 500          # ~1000 chars
    enriched = "扩写后的丰富正文" * 1500  # ~12000 chars -- 1.2x of target 10000
    _mock(monkeypatch, enriched)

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
    assert result == enriched, "must accept enriched text within moderate overshoot"
