# -*- coding: utf-8 -*-
"""FIX-126: Tests for the vocabulary-purity finalization step.

The quality-loop sanitizer runs per-iteration, but chapters can ship with
residual tech terms when (a) the loop is skipped, (b) the final compress/
expand LLM step reintroduces terms, or (c) the chapter predates the
sanitizer vocabulary. The finalization step _step5c_tech_vocab is the
last-chance scrubber before the chapter is committed to Chapters/.
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def fake_project_with_dirty_chapter(tmp_path: Path) -> Path:
    """A project whose chapter_1.txt contains tech terms the sanitizer
    should replace (时间轴, 秩序膜, 光点辐射 are all in the FIX-123 table)."""
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    dirty_body = (
        "第一章 测试\n\n"
        "他启动时间轴校准，道心裂痕边缘的秩序膜发出警告。"
        "光点辐射持续了不到一息。"
    )
    (chapters / "chapter_1.txt").write_text(dirty_body, encoding="utf-8")
    (tmp_path / "global_summary.txt").write_text("前文摘要", encoding="utf-8")
    (tmp_path / "character_state.txt").write_text("角色状态", encoding="utf-8")
    return tmp_path


class _FakeAdapter:
    def invoke(self, prompt: str) -> str:
        if "摘要" in prompt or "总结" in prompt:
            return "生成的全局摘要。"
        if "角色" in prompt or "状态" in prompt:
            return "主角状态。"
        return "压缩摘要。"


def test_finalization_vocabulary_purity_step_cleans_tech_terms(
    fake_project_with_dirty_chapter: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The vocabulary_purity step must replace tech terms in the committed
    chapter file when finalize_chapter runs."""
    import novel_generator.finalization as fin

    monkeypatch.setattr(fin, "create_llm_adapter", lambda **kw: _FakeAdapter())
    monkeypatch.setattr(fin, "create_embedding_adapter", lambda **kw: None)
    monkeypatch.setattr(
        fin, "invoke_with_cleaning", lambda adapter, prompt, **kw: adapter.invoke(prompt)
    )
    monkeypatch.setattr(fin, "update_vector_store", lambda *a, **kw: None)

    report = fin.finalize_chapter(
        novel_number=1,
        word_number=3000,
        api_key="fake",
        base_url="http://fake",
        model_name="fake-model",
        temperature=0.3,
        filepath=str(fake_project_with_dirty_chapter),
        embedding_api_key="fake",
        embedding_url="http://fake",
        embedding_interface_format="openai",
        embedding_model_name="fake-embed",
        interface_format="openai",
        max_tokens=1000,
        timeout=30,
    )

    assert "vocabulary_purity" in report, "vocabulary_purity step did not run"
    assert report["vocabulary_purity"] == "ok", (
        f"vocabulary_purity step failed: {report['vocabulary_purity']}"
    )

    committed = (
        fake_project_with_dirty_chapter / "chapters" / "chapter_1.txt"
    ).read_text(encoding="utf-8")
    assert "时间轴" not in committed, "时间轴 not sanitized in committed chapter"
    assert "秩序膜" not in committed, "秩序膜 not sanitized in committed chapter"
    assert "光点辐射" not in committed, "光点辐射 not sanitized in committed chapter"
    # Replacements should be present
    assert "岁月载记" in committed or "法度之膜" in committed, (
        "expected replacement term present after sanitization"
    )


def test_finalization_vocabulary_purity_step_clean_chapter_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A chapter with no tech terms must pass through unchanged (the step
    still reports 'ok' but rewrites nothing)."""
    import novel_generator.finalization as fin

    chapters = tmp_path / "chapters"
    chapters.mkdir()
    clean_body = "第一章 测试\n\n他催动神识，灵韵流转经脉，气息共鸣。"
    (chapters / "chapter_1.txt").write_text(clean_body, encoding="utf-8")
    (tmp_path / "global_summary.txt").write_text("摘要", encoding="utf-8")
    (tmp_path / "character_state.txt").write_text("状态", encoding="utf-8")

    monkeypatch.setattr(fin, "create_llm_adapter", lambda **kw: _FakeAdapter())
    monkeypatch.setattr(fin, "create_embedding_adapter", lambda **kw: None)
    monkeypatch.setattr(
        fin, "invoke_with_cleaning", lambda adapter, prompt, **kw: adapter.invoke(prompt)
    )
    monkeypatch.setattr(fin, "update_vector_store", lambda *a, **kw: None)

    report = fin.finalize_chapter(
        novel_number=1,
        word_number=3000,
        api_key="fake",
        base_url="http://fake",
        model_name="fake-model",
        temperature=0.3,
        filepath=str(tmp_path),
        embedding_api_key="fake",
        embedding_url="http://fake",
        embedding_interface_format="openai",
        embedding_model_name="fake-embed",
        interface_format="openai",
        max_tokens=1000,
        timeout=30,
    )

    assert report.get("vocabulary_purity") == "ok"
    committed = (chapters / "chapter_1.txt").read_text(encoding="utf-8")
    assert committed == clean_body, "clean chapter was modified"
