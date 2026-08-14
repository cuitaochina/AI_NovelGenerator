from __future__ import annotations

from pathlib import Path

from novel_generator import chapter as chapter_module


def test_generate_chapter_draft_sanitizes_contaminated_draft_before_early_save(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr(
        chapter_module,
        "load_chapter_info",
        lambda _filepath, _novel_number: {"chapter_title": "第9章 绯红月下的猎手", "next_chapter_summary": ""},
    )
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kwargs: object())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda *_args, **_kwargs: (
            "第9章 绯红月下的猎手\n\n"
            "第XX章 命线的断点\n\n"
            "秦昭野拖着沉重的脚步向森林深处走去。"
        ),
    )
    monkeypatch.setattr(chapter_module, "_log_generation_to_file", lambda *_args, **_kwargs: None, raising=False)
    monkeypatch.setattr(chapter_module, "_build_runtime_guardrail_prefix", lambda _filepath: "", raising=False)
    monkeypatch.setattr(chapter_module, "fix_chapter_title", lambda text: text, raising=False)

    class _DummyTimelineManager:
        def __init__(self, _filepath: str) -> None:
            pass

        def get_timeline_snapshot(self) -> str:
            return ""

    monkeypatch.setattr(chapter_module, "TimelineManager", _DummyTimelineManager)

    result = chapter_module.generate_chapter_draft(
        api_key="",
        base_url="",
        model_name="",
        filepath=str(tmp_path),
        novel_number=9,
        word_number=1200,
        temperature=0.7,
        user_guidance="",
        characters_involved="",
        key_items="",
        scene_location="",
        time_constraint="",
        embedding_api_key="",
        embedding_url="",
        embedding_interface_format="openai",
        embedding_model_name="dummy",
        interface_format="openai",
        max_tokens=256,
        timeout=5,
        custom_prompt_text="直接输出正文",
        custom_prompt_is_complete=True,
        auto_optimize=False,
    )

    expected = (
        "第9章 绯红月下的猎手\n\n"
        "秦昭野拖着沉重的脚步向森林深处走去。"
    )
    saved = (tmp_path / "chapters" / "chapter_9.txt").read_text(encoding="utf-8")

    assert result == expected
    assert saved == expected


def test_generate_chapter_draft_sanitizes_wrong_subtitle_contamination(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """第5章场景：错误子标题污染（如'第一章 逆命的代价'出现在非第一章）"""
    monkeypatch.setattr(
        chapter_module,
        "load_chapter_info",
        lambda _filepath, _novel_number: {"chapter_title": "第5章 某标题", "next_chapter_summary": ""},
    )
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kwargs: object())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda *_args, **_kwargs: (
            "第5章 某标题\n\n"
            "第一章 逆命的代价\n\n"
            "秦昭野站在城墙上，望着远方的硝烟。"
        ),
    )
    monkeypatch.setattr(chapter_module, "_log_generation_to_file", lambda *_args, **_kwargs: None, raising=False)
    monkeypatch.setattr(chapter_module, "_build_runtime_guardrail_prefix", lambda _filepath: "", raising=False)
    monkeypatch.setattr(chapter_module, "fix_chapter_title", lambda text: text, raising=False)

    class _DummyTimelineManager:
        def __init__(self, _filepath: str) -> None:
            pass

        def get_timeline_snapshot(self) -> str:
            return ""

    monkeypatch.setattr(chapter_module, "TimelineManager", _DummyTimelineManager)

    result = chapter_module.generate_chapter_draft(
        api_key="",
        base_url="",
        model_name="",
        filepath=str(tmp_path),
        novel_number=5,
        word_number=1200,
        temperature=0.7,
        user_guidance="",
        characters_involved="",
        key_items="",
        scene_location="",
        time_constraint="",
        embedding_api_key="",
        embedding_url="",
        embedding_interface_format="openai",
        embedding_model_name="dummy",
        interface_format="openai",
        max_tokens=256,
        timeout=5,
        custom_prompt_text="直接输出正文",
        custom_prompt_is_complete=True,
        auto_optimize=False,
    )

    expected = (
        "第5章 某标题\n\n"
        "秦昭野站在城墙上，望着远方的硝烟。"
    )
    saved = (tmp_path / "chapters" / "chapter_5.txt").read_text(encoding="utf-8")

    assert result == expected
    assert saved == expected


def test_generate_chapter_draft_sanitizes_editorial_comment_leak(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """第10章场景：编辑批注泄漏（'这份稿子...'或'这份稿件...'）"""
    monkeypatch.setattr(
        chapter_module,
        "load_chapter_info",
        lambda _filepath, _novel_number: {"chapter_title": "第10章 某标题", "next_chapter_summary": ""},
    )
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kwargs: object())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda *_args, **_kwargs: (
            "第10章 某标题\n\n"
            "这份稿子的底子很好，但还需要润色。\n\n"
            "这份稿件的细节处理不错。\n\n"
            "林挽霜轻轻合上书卷，叹息一声。"
        ),
    )
    monkeypatch.setattr(chapter_module, "_log_generation_to_file", lambda *_args, **_kwargs: None, raising=False)
    monkeypatch.setattr(chapter_module, "_build_runtime_guardrail_prefix", lambda _filepath: "", raising=False)
    monkeypatch.setattr(chapter_module, "fix_chapter_title", lambda text: text, raising=False)

    class _DummyTimelineManager:
        def __init__(self, _filepath: str) -> None:
            pass

        def get_timeline_snapshot(self) -> str:
            return ""

    monkeypatch.setattr(chapter_module, "TimelineManager", _DummyTimelineManager)

    result = chapter_module.generate_chapter_draft(
        api_key="",
        base_url="",
        model_name="",
        filepath=str(tmp_path),
        novel_number=10,
        word_number=1200,
        temperature=0.7,
        user_guidance="",
        characters_involved="",
        key_items="",
        scene_location="",
        time_constraint="",
        embedding_api_key="",
        embedding_url="",
        embedding_interface_format="openai",
        embedding_model_name="dummy",
        interface_format="openai",
        max_tokens=256,
        timeout=5,
        custom_prompt_text="直接输出正文",
        custom_prompt_is_complete=True,
        auto_optimize=False,
    )

    expected = (
        "第10章 某标题\n\n"
        "林挽霜轻轻合上书卷，叹息一声。"
    )
    saved = (tmp_path / "chapters" / "chapter_10.txt").read_text(encoding="utf-8")

    assert result == expected
    assert saved == expected


def test_generate_chapter_draft_sanitizes_cross_chapter_title_contamination(
    monkeypatch,
    tmp_path: Path,
) -> None:
    """第20章场景：串章标题污染（非首行出现其他章节标题）"""
    monkeypatch.setattr(
        chapter_module,
        "load_chapter_info",
        lambda _filepath, _novel_number: {"chapter_title": "第20章 某标题", "next_chapter_summary": ""},
    )
    monkeypatch.setattr(chapter_module, "create_llm_adapter", lambda **_kwargs: object())
    monkeypatch.setattr(
        chapter_module,
        "invoke_with_cleaning",
        lambda *_args, **_kwargs: (
            "第20章 某标题\n\n"
            "第一章：薪尽火冷\n\n"
            "第三章 命运的交汇\n\n"
            "苏云澜剑锋一转，直指苍穹。"
        ),
    )
    monkeypatch.setattr(chapter_module, "_log_generation_to_file", lambda *_args, **_kwargs: None, raising=False)
    monkeypatch.setattr(chapter_module, "_build_runtime_guardrail_prefix", lambda _filepath: "", raising=False)
    monkeypatch.setattr(chapter_module, "fix_chapter_title", lambda text: text, raising=False)

    class _DummyTimelineManager:
        def __init__(self, _filepath: str) -> None:
            pass

        def get_timeline_snapshot(self) -> str:
            return ""

    monkeypatch.setattr(chapter_module, "TimelineManager", _DummyTimelineManager)

    result = chapter_module.generate_chapter_draft(
        api_key="",
        base_url="",
        model_name="",
        filepath=str(tmp_path),
        novel_number=20,
        word_number=1200,
        temperature=0.7,
        user_guidance="",
        characters_involved="",
        key_items="",
        scene_location="",
        time_constraint="",
        embedding_api_key="",
        embedding_url="",
        embedding_interface_format="openai",
        embedding_model_name="dummy",
        interface_format="openai",
        max_tokens=256,
        timeout=5,
        custom_prompt_text="直接输出正文",
        custom_prompt_is_complete=True,
        auto_optimize=False,
    )

    expected = (
        "第20章 某标题\n\n"
        "苏云澜剑锋一转，直指苍穹。"
    )
    saved = (tmp_path / "chapters" / "chapter_20.txt").read_text(encoding="utf-8")

    assert result == expected
    assert saved == expected
