# -*- coding: utf-8 -*-
"""FIX 37: the polish stage must enforce the same constraints as rewrite/optimize.

_root cause: _polish_content injects literary style guides but NOT
NARRATIVE_PURITY_INSTRUCTION and NOT the architecture guardrail brief. Since
polish runs on every targeted-optimize iteration (line 2279), it can
re-introduce HUD/panel vocabulary and architecture violations that the
preceding targeted_optimize just removed - undoing the purity work.

Contract: _polish_content prompt must contain both the narrative-purity
sentinel and the architecture guardrail sentinel.
"""

import os


_SENTINEL_PURITY = "FIX37_SENTINEL_PURITY_BAN"
_SENTINEL_GUARDRAIL = "FIX37_SENTINEL_GUARDRAIL_RULE"


def _write_guardrail_architecture(novel_path):
    arch = (
        "## 0. Test Novel Title\n"
        "## 1. Creation Iron Law\n"
        "   " + _SENTINEL_GUARDRAIL + " cost-first rule.\n"
        "## 4. Artifact Naming\n"
        "   classical register.\n"
        "## 88. Core Setting\n"
        "   nine-tier system.\n"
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
        return prompt  # return the prompt itself as "polished" output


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


def test_polish_prompt_contains_guardrail_brief(tmp_path):
    _write_guardrail_architecture(str(tmp_path))
    ctrl = _make_controller(str(tmp_path))
    adapter = _CapturingAdapter()
    ctrl.llm_adapter = adapter

    ctrl._polish_content("chapter body " * 20)

    assert _SENTINEL_GUARDRAIL in adapter.last_prompt, (
        "polish prompt must contain the architecture guardrail brief"
    )


def test_polish_prompt_enforces_narrative_purity(tmp_path, monkeypatch):
    """Polish must not undo purity constraints enforced by rewrite/optimize."""
    _write_guardrail_architecture(str(tmp_path))
    ctrl = _make_controller(str(tmp_path))
    adapter = _CapturingAdapter()
    ctrl.llm_adapter = adapter

    # Inject a purity instruction containing our sentinel so we can verify
    # the controller passes NARRATIVE_PURITY_INSTRUCTION into the polish prompt.
    from novel_generator import quality_loop_controller as qlc

    monkeypatch.setattr(
        qlc, "NARRATIVE_PURITY_INSTRUCTION", _SENTINEL_PURITY
    )

    ctrl._polish_content("chapter body " * 20)

    assert _SENTINEL_PURITY in adapter.last_prompt, (
        "polish prompt must contain NARRATIVE_PURITY_INSTRUCTION so it does "
        "not re-introduce HUD/panel vocabulary that targeted_optimize removed"
    )
