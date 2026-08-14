"""Regression tests for scene-based chapter generation (>=5000 word chapters).

Covers two data-integrity fixes:
- Bug A: a failed scene LLM call must not silently return a truncated chapter;
  it must raise so the caller degrades to single-pass generation.
- Bug B: _build_scene_prompt must preserve late quality modules (head+tail)
  instead of slicing only the first 12000 chars and dropping epic/cultural rules.
"""
from __future__ import annotations

import pytest

from novel_generator import chapter as chapter_module


class _ScriptedAdapter:
    """LLM adapter stub that returns scripted responses per scene index."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = responses
        self._call = 0

    def invoke(self, _prompt: str) -> str:
        if self._call >= len(self._responses):
            raise AssertionError("adapter invoked more times than scripted")
        resp = self._responses[self._call]
        self._call += 1
        if isinstance(resp, Exception):
            raise resp
        return resp


def _blueprint_with_markers() -> str:
    return (
        "铺垫：清晨主角醒来。"
        "发展：主角进入森林。"
        "高潮：主角遭遇强敌。"
        "收尾：主角险胜并留下悬念。"
    )


def test_scene_failure_raises_instead_of_returning_truncated_chapter(monkeypatch) -> None:
    """A failing scene must raise so the caller falls back to single generation.

    Previously the loop `break`-ed and returned only the scenes that succeeded,
    silently producing a truncated chapter saved as a draft.
    """
    monkeypatch.setattr(
        chapter_module,
        "_split_blueprint_into_scenes",
        lambda bp, mx: [
            {"label": "s1", "instruction": "i1", "content": "c1"},
            {"label": "s2", "instruction": "i2", "content": "c2"},
            {"label": "s3", "instruction": "i3", "content": "c3"},
        ],
    )
    adapter = _ScriptedAdapter(["场景一正文" * 20, RuntimeError("scene 2 boom")])
    with pytest.raises(RuntimeError, match="scene 2 boom"):
        chapter_module.generate_chapter_by_scenes(
            chapter_prompt="BASE",
            blueprint_summary=_blueprint_with_markers(),
            llm_adapter=adapter,
            max_scenes=3,
            scene_target_words=500,
        )


def test_empty_scene_output_treated_as_failure(monkeypatch) -> None:
    """An empty/too-short scene response must be treated as a failure and raise."""
    monkeypatch.setattr(
        chapter_module,
        "_split_blueprint_into_scenes",
        lambda bp, mx: [
            {"label": "s1", "instruction": "i1", "content": "c1"},
            {"label": "s2", "instruction": "i2", "content": "c2"},
        ],
    )
    adapter = _ScriptedAdapter(["场景一正文" * 20, "   "])
    with pytest.raises(RuntimeError):
        chapter_module.generate_chapter_by_scenes(
            chapter_prompt="BASE",
            blueprint_summary=_blueprint_with_markers(),
            llm_adapter=adapter,
            max_scenes=2,
            scene_target_words=500,
        )


def test_all_scenes_succeed_stitches_full_chapter(monkeypatch) -> None:
    """When all scenes succeed, the full stitched chapter is returned."""
    monkeypatch.setattr(
        chapter_module,
        "_split_blueprint_into_scenes",
        lambda bp, mx: [
            {"label": "s1", "instruction": "i1", "content": "c1"},
            {"label": "s2", "instruction": "i2", "content": "c2"},
        ],
    )
    adapter = _ScriptedAdapter(["场景一的正文内容" * 20, "场景二的正文内容" * 20])
    result = chapter_module.generate_chapter_by_scenes(
        chapter_prompt="BASE",
        blueprint_summary=_blueprint_with_markers(),
        llm_adapter=adapter,
        max_scenes=2,
        scene_target_words=500,
    )
    assert "场景一" in result
    assert "场景二" in result
    assert len(result) > 100


def test_build_scene_prompt_preserves_tail_quality_modules() -> None:
    """_build_scene_prompt must keep BOTH head and tail of a long base_prompt.

    Previously it sliced base_prompt[:12000], dropping late quality modules
    (epic rules, cultural depth, AI blacklist) that live at the template tail.
    """
    head_marker = "HEAD_CORE_SETTINGS"
    tail_marker = "TAIL_EPIC_QUALITY_RULES"
    # Build a base_prompt longer than the budget with markers at both ends.
    filler = "x" * 20000
    base_prompt = f"{head_marker}\n{filler}\n{tail_marker}\n"
    scene = {"label": "s1", "instruction": "i1", "content": "c1"}
    prompt = chapter_module._build_scene_prompt(
        base_prompt=base_prompt,
        scene=scene,
        idx=0,
        total=2,
        previous_ending="",
        target_words=500,
    )
    assert head_marker in prompt, "head core settings must survive truncation"
    assert tail_marker in prompt, "tail quality modules must survive truncation"


def test_build_scene_prompt_short_base_kept_intact() -> None:
    """A short base_prompt must be passed through without slicing markers."""
    base_prompt = "SHORT_BASE_PROMPT"
    scene = {"label": "s1", "instruction": "i1", "content": "c1"}
    prompt = chapter_module._build_scene_prompt(
        base_prompt=base_prompt,
        scene=scene,
        idx=0,
        total=2,
        previous_ending="",
        target_words=500,
    )
    assert "SHORT_BASE_PROMPT" in prompt
    assert "中段上下文已省略" not in prompt
