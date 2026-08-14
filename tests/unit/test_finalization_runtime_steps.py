# -*- coding: utf-8 -*-
"""FIX-125/127/126: Runtime regression test for finalization steps.

Originally reported:
    memory_tree(NameError: name 'chapter_body' is not defined)
    semantic_compressor(NameError: name 'story_ledger_dir' is not defined)

The NameErrors are fixed in current source. This test runs finalize_chapter
end-to-end and asserts (a) both steps report ok, (b) the arc leaf file is
written, (c) the story_ledger pack file is written (not just step-ok),
(d) world_state.json is populated (FIX-127 - was left as {} for 24 chapters).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.fixture
def fake_project(tmp_path: Path) -> Path:
    chapters = tmp_path / "chapters"
    chapters.mkdir()
    (chapters / "chapter_1.txt").write_text(
        "第一章 测试章节\n\n这是测试正文内容。残石在胸腔深处跳动。",
        encoding="utf-8",
    )
    (tmp_path / "global_summary.txt").write_text("前文摘要", encoding="utf-8")
    (tmp_path / "character_state.txt").write_text("角色状态", encoding="utf-8")
    return tmp_path


class _FakeAdapter:
    def invoke(self, prompt: str) -> str:
        if "摘要" in prompt or "总结" in prompt:
            return "生成的全局摘要：主角进入矿场并发现残石。"
        if "角色" in prompt or "状态" in prompt:
            return "主角：秦昭野，状态：受伤但稳定。"
        if "压缩" in prompt or "JSON" in prompt:
            return '{"plot_compressed":"主角入矿场发现残石。","active_hooks":[],"character_changes":{},"timeline_anchor":"day1","key_dialogues":[],"emotional_tone":"紧张","cliffhanger":null}'
        if "World State" in prompt or "state" in prompt.lower():
            return "{}"
        return "压缩后的章节摘要。"


def test_finalize_chapter_persists_all_state_artifacts(
    fake_project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """End-to-end: memory_tree + semantic_compressor steps succeed AND write
    their files; world_state.json is populated (FIX-127)."""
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
        filepath=str(fake_project),
        embedding_api_key="fake",
        embedding_url="http://fake",
        embedding_interface_format="openai",
        embedding_model_name="fake-embed",
        interface_format="openai",
        max_tokens=1000,
        timeout=30,
    )

    # Step-level assertions (the original NameError regression checks)
    assert report.get("memory_tree") == "ok", (
        f"memory_tree failed: {report.get('memory_tree')}"
    )
    assert report.get("semantic_compressor") == "ok", (
        f"semantic_compressor failed: {report.get('semantic_compressor')}"
    )

    # File-level persistence (FIX-127/126: step-ok must mean file written)
    arc_file = fake_project / "memory_tree" / "arc_00000.json"
    assert arc_file.exists(), "memory_tree did not persist arc_00000.json"
    arc_data = json.loads(arc_file.read_text(encoding="utf-8"))
    assert "1" in arc_data.get("chapters", {}), "memory_tree leaf for chapter 1 missing"

    pack_file = (
        fake_project / "story_ledger" / "chapters" / "chapter_000001_pack.json"
    )
    assert pack_file.exists(), (
        "semantic_compressor reported ok but did not write the story_ledger pack"
    )
    pack_data = json.loads(pack_file.read_text(encoding="utf-8"))
    assert pack_data.get("chapter_number") == 1
    assert pack_data.get("plot_compressed"), "pack plot_compressed is empty"

    # FIX-127: world_state.json must be populated, not left as {}
    ws_file = fake_project / "world_state.json"
    assert ws_file.exists(), "world_state.json not created during finalization"
    ws_data = json.loads(ws_file.read_text(encoding="utf-8"))
    assert ws_data != {}, (
        "world_state.json is empty {} after finalization - FIX-127 regression"
    )
    assert "protagonist" in ws_data, "world_state protagonist block missing"
