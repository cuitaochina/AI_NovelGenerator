# -*- coding: utf-8 -*-
"""FIX 36: quality-loop rewrites must carry the architecture guardrail brief.

Root cause: the draft path prepends build_runtime_guardrail_brief(...) to the
architecture context, but _rewrite_chapter and _targeted_optimize never inject
it. So every rewrite can freely violate the architecture core mechanics
(cost-first leveling, no-free-respec), which produces the exact rule_conflict
hard gate that traps chapters in a loop they cannot escape.

Contract: when a guardrail brief is available, the prompt sent to the LLM in
both _rewrite_chapter and _targeted_optimize must contain the brief sentinel.
"""

import os

import pytest


_SENTINEL = "FIX36_SENTINEL_GUARDRAIL_RULE"


def _write_guardrail_architecture(novel_path):
    arch = (
        "## 0. Test Novel Title\n"
        "## 1. Creation Iron Law\n"
        "   " + _SENTINEL + " cost-first, victory must bind real loss.\n"
        "## 4. Artifact Naming\n"
        "   classical register, ban HUD terms.\n"
        "## 88. Core Setting\n"
        "   nine-tier cultivation system.\n"
        "## 141. Closing\n"
        "   wrap up.\n"
    )
    with open(os.path.join(novel_path, "Novel_architecture.txt"), "w", encoding="utf-8") as f:
        f.write(arch)


class _CapturingAdapter:
    def __init__(self):
        self.last_prompt = ""

    def invoke(self, prompt, *args, **kwargs):
        self.last_prompt = prompt
        return '{"revised_text": "rewritten body", "change_log": ["change"], "self_check": ["fixed"]}'


def _make_controller(novel_path):
    from novel_generator.quality_loop_controller import QualityLoopController

    return QualityLoopController(
        novel_path=novel_path,
        llm_config={
            "interface_format": "openai",
            "api_key": "sk-test",
            "base_url": "http://localhost",
            "model_name": "test-model",
            "temperature": 0.7,
            "max_tokens": 4000,
            "timeout": 60,
        },
    )


def test_rewrite_chapter_prompt_contains_guardrail_brief(tmp_path):
    _write_guardrail_architecture(str(tmp_path))
    ctrl = _make_controller(str(tmp_path))
    ctrl._current_chapter = 1
    ctrl._current_iteration = 1
    adapter = _CapturingAdapter()
    ctrl.llm_adapter = adapter

    ctrl._rewrite_chapter(
        content="chapter body " * 50,
        plan="improve prose",
        min_limit=2000,
        target=3000,
        max_limit=4000,
    )

    assert _SENTINEL in adapter.last_prompt, (
        "rewrite prompt must contain the architecture guardrail brief; "
        "without it rewrites can violate core mechanics and trigger rule_conflict"
    )


def test_targeted_optimize_prompt_contains_guardrail_brief(tmp_path):
    _write_guardrail_architecture(str(tmp_path))
    ctrl = _make_controller(str(tmp_path))
    ctrl._current_chapter = 1
    ctrl._current_iteration = 1
    adapter = _CapturingAdapter()
    ctrl.llm_adapter = adapter

    ctrl._targeted_optimize(
        content="chapter body " * 50,
        plan="improve plot dimension",
        weak_dimensions=["plot"],
    )

    assert _SENTINEL in adapter.last_prompt, (
        "targeted_optimize prompt must contain the architecture guardrail brief"
    )
