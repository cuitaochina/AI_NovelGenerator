"""Regression test: the >=5000-word scene-generation path must be reachable.

Previously generate_chapter_draft referenced an undefined name ``chapter_summary``
when calling generate_chapter_by_scenes, raising NameError on EVERY >=5000-word
chapter and silently degrading to single-pass generation.
"""
from __future__ import annotations

from novel_generator import chapter as chapter_module


class _RecordingAdapter:
    def __init__(self):
        self.prompts = []

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return "场景正文内容" * 30


def test_5000_word_chapter_uses_scene_generation(monkeypatch, tmp_path):
    project = tmp_path / "novel"
    (project / "chapters").mkdir(parents=True)
    blueprint = "铺垫：开场。发展：推进。高潮：对峙。收尾：悬念。"
    monkeypatch.setattr(chapter_module, "load_chapter_info", lambda _fp, _n: {"chapter_title": "测试章", "chapter_summary": blueprint, "next_chapter_summary": "", "word_count_target": ""})
    adapter = _RecordingAdapter()
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kw: adapter)
    monkeypatch.setattr(chapter_module, "build_chapter_prompt", lambda **_kw: "BASE_PROMPT")
    monkeypatch.setattr(chapter_module, "_detect_text_garbled", lambda _s: False)
    import types as _types, sys as _sys
    title_stub = _types.ModuleType("chapter_title_utils")
    title_stub.clean_chapter_title = lambda s: s
    title_stub.add_chapter_title_if_missing = lambda content, num, title: content
    _sys.modules["chapter_title_utils"] = title_stub
    calls = []
    original = chapter_module.generate_chapter_by_scenes
    def _spy(**kwargs):
        calls.append(kwargs)
        return original(**kwargs)
    monkeypatch.setattr(chapter_module, "generate_chapter_by_scenes", _spy)
    chapter_module.generate_chapter_draft(api_key="k", base_url="u", model_name="m", filepath=str(project), novel_number=1, word_number=5000, temperature=0.7, user_guidance="", characters_involved="", key_items="", scene_location="", time_constraint="", embedding_api_key="", embedding_url="", embedding_interface_format="openai", embedding_model_name="e", auto_optimize=False)
    assert len(calls) == 1, "scene-based generation must be invoked for >=5000 words"
    assert calls[0]["blueprint_summary"] == blueprint, "blueprint_summary must flow from chapter_info"
    assert len(adapter.prompts) >= 1
