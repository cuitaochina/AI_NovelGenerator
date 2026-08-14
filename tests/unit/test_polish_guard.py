# -*- coding: utf-8 -*-
"""Regression test: _polish_content must reject destructive rewrites.

Polishing is supposed to be conservative (prompt rule 5: 绝不改变剧情).
When the LLM paraphrases the whole chapter instead of editing (change_rate
>= 0.75), the original content must be preserved. This prevents a weaker
rewriter (e.g. GLM) from degrading a stronger drafter's prose (e.g.
DeepSeek) during the quality loop's polish step.

Mirrors test_targeted_optimize_guard.py (Round-17) for the polish path
(Round-18).
"""
from unittest.mock import patch

import pytest

from novel_generator.quality_loop_controller import QualityLoopController


def _make_controller():
    cfg = {
        "interface_format": "openai",
        "api_key": "test",
        "base_url": "http://localhost",
        "model_name": "test",
        "temperature": 0.3,
        "max_tokens": 4000,
        "timeout": 60,
    }
    return QualityLoopController(
        novel_path=".",
        llm_config=cfg,
        critic_llm_config=None,
        polish_llm_config=None,
    )


@pytest.mark.unit
def test_polish_high_change_rate_preserves_original():
    """A full rewrite by the polisher must be rejected; keep the draft."""
    controller = _make_controller()
    original = "秦昭野在黑暗中攥紧残片，断腿的剧痛沿着脊椎蔓延。" * 10
    # Completely different character set -> high change_rate
    polished = "ABCDEFG abcdef ghijkl mnopqr stuvwx yz0123 45678 9!@# $" * 10

    with patch.object(controller, "_invoke_rewrite", return_value=polished):
        result = controller._polish_content(content=original)

    assert result == original, "Destructive polish should preserve original draft"


@pytest.mark.unit
def test_polish_low_change_rate_accepts_polished():
    """A conservative polish that edits a clause must be accepted."""
    controller = _make_controller()
    original = "秦昭野在黑暗中攥紧残片，断腿的剧痛沿着脊椎蔓延。他咬着袖口，不敢出声。"
    # Conservative edit: rework one descriptor, keep the rest
    polished = "秦昭野在黑暗中攥紧残片，断腿的剧痛顺着脊柱一路烧到颅顶。他咬着袖口，不敢出声。"

    with patch.object(controller, "_invoke_rewrite", return_value=polished):
        result = controller._polish_content(content=original)

    assert result == polished, "Conservative polish should be accepted"
