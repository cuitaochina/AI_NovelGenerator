# -*- coding: utf-8 -*-
"""Round-18 regression: style_polisher must accept a quality_target and inject
it into the prompt so polishing is target-directed (toward proven good voice)
instead of a blind generic rewrite.

Evidence: A/B on flat prose via real GLM -- blind 5.0 vs exemplar 6.07 (+1.07,
all three quality dimensions up). Qualitatively the exemplar-directed output
applied the same techniques the exemplars teach (somatic feedback, active
verbs, sensory landings) while blind polish only swapped vocabulary.

This test guards the wiring without LLM calls (structural verification only).
"""
import inspect

import pytest

from novel_generator.style_polisher import polish_chapter_style


class _CaptureAdapter:
    """Records the prompt and returns a canned response."""

    def __init__(self):
        self.prompt = None

    def invoke(self, prompt):
        self.prompt = prompt
        return "polished"


@pytest.mark.unit
def test_quality_target_param_exists():
    sig = inspect.signature(polish_chapter_style)
    assert "quality_target" in sig.parameters


@pytest.mark.unit
def test_quality_target_injected_into_prompt():
    target = "【质量标杆】这段是好文本的范例。" * 3
    adapter = _CaptureAdapter()
    polish_chapter_style("平淡的句子。", adapter, quality_target=target)
    assert target[:30] in adapter.prompt, "quality_target not in prompt"


@pytest.mark.unit
def test_quality_target_omitted_not_injected():
    """Control: when quality_target is omitted, it must not appear."""
    adapter = _CaptureAdapter()
    polish_chapter_style("平淡的句子。", adapter)
    assert "质量标杆" not in adapter.prompt


@pytest.mark.unit
def test_callsite_wired():
    """quality_loop_controller must pass STYLE_EXEMPLARS as quality_target."""
    import pathlib

    qlc = pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "quality_loop_controller.py"
    src = qlc.read_text(encoding="utf-8")
    assert "quality_target=_STYLE_EXEMPLARS" in src, "call site not wired"
    assert (
        "from prompts.style_exemplars import STYLE_EXEMPLARS as _STYLE_EXEMPLARS"
        in src
    ), "import not wired"
