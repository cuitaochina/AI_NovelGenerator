"""Verify the dedicated long-prose rewrite seam (_invoke_rewrite).

The quality loop must regenerate full chapters on a model that reliably
returns long output (DeepSeek), while scoring/diagnosis stays on the main
adapter (GLM, cross-model review). _invoke_rewrite is the seam the five
full-chapter regeneration call sites route through.
"""
from __future__ import annotations

from typing import cast

from novel_generator.quality_loop_controller import QualityLoopController


class _FakeAdapter:
    def __init__(self, name: str):
        self.name = name
        self.temperature = 0.7
        self.invoked: list[str] = []

    def invoke(self, prompt: str) -> str:
        self.invoked.append(prompt)
        return f"[{self.name}]"


def _make_controller(llm_adapter, rewrite_adapter=None, boost=0.0):
    return cast(
        QualityLoopController,
        cast(
            object,
            type(
                "_Ctl",
                (),
                {
                    "llm_adapter": llm_adapter,
                    "rewrite_adapter": rewrite_adapter,
                    "_retry_temperature_boost": boost,
                },
            )(),
        ),
    )


def test_invoke_rewrite_uses_rewrite_adapter_when_set():
    main = _FakeAdapter("glm")
    deep = _FakeAdapter("deepseek")
    ctl = _make_controller(main, rewrite_adapter=deep)
    out = QualityLoopController._invoke_rewrite(ctl, "hi")
    assert out == "[deepseek]"
    assert deep.invoked == ["hi"]
    assert main.invoked == []  # scoring adapter untouched


def test_invoke_rewrite_falls_back_to_main_when_no_rewrite_adapter():
    main = _FakeAdapter("glm")
    ctl = _make_controller(main, rewrite_adapter=None)
    out = QualityLoopController._invoke_rewrite(ctl, "hi")
    assert out == "[glm]"
    assert main.invoked == ["hi"]


def test_invoke_rewrite_temperature_boost_applied_then_restored():
    main = _FakeAdapter("glm")
    deep = _FakeAdapter("deepseek")
    ctl = _make_controller(main, rewrite_adapter=deep, boost=0.3)
    QualityLoopController._invoke_rewrite(ctl, "hi")
    # boosted during the call, restored afterwards
    assert deep.temperature == 0.7
    assert main.temperature == 0.7  # main never touched


def test_invoke_with_boost_still_uses_main_adapter_unchanged():
    # The scoring/diagnosis seam must remain on the main adapter (regression
    # guard: _invoke_with_boost signature/body is reflection-tested elsewhere).
    main = _FakeAdapter("glm")
    deep = _FakeAdapter("deepseek")
    ctl = _make_controller(main, rewrite_adapter=deep)
    out = QualityLoopController._invoke_with_boost(ctl, "hi")
    assert out == "[glm]"
    assert main.invoked == ["hi"]
    assert deep.invoked == []
