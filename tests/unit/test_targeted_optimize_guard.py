# -*- coding: utf-8 -*-
"""Regression test: _targeted_optimize must reject destructive rewrites.

When the LLM paraphrases instead of editing surgically (change_rate >= 0.75),
the original content must be preserved. This prevents a weaker rewriter
(e.g. GLM) from degrading a stronger drafter's prose (e.g. DeepSeek) during
the quality loop's optimization step.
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
def test_high_change_rate_preserves_original():
    controller = _make_controller()
    original = "秦昭野在黑暗中攥紧残片，断腿的剧痛沿着脊椎蔓延。" * 10
    # Completely different character set -> high change_rate
    revised = "ABCDEFG abcdef ghijkl mnopqr stuvwx yz0123 45678 9!@# $" * 10

    with patch.object(controller, "_extract_revised_text", return_value=revised), \
         patch.object(controller, "_invoke_rewrite", return_value=revised):
        result = controller._targeted_optimize(
            content=original,
            plan="fix dialogue",
            weak_dimensions=["dialogue"],
        )

    assert result == original, "Destructive rewrite should preserve original"


@pytest.mark.unit
def test_low_change_rate_accepts_revision():
    controller = _make_controller()
    original = "秦昭野在黑暗中攥紧残片，断腿的剧痛沿着脊椎蔓延。他咬着袖口，不敢出声。"
    # Surgical edit: change one clause, keep the rest
    revised = "秦昭野在黑暗中攥紧残片，断腿的剧痛顺着脊柱一路烧到颅顶。他咬着袖口，不敢出声。"

    with patch.object(controller, "_extract_revised_text", return_value=revised), \
         patch.object(controller, "_invoke_rewrite", return_value=revised):
        result = controller._targeted_optimize(
            content=original,
            plan="fix pain description",
            weak_dimensions=["writing_quality"],
        )

    assert result == revised, "Surgical edit should be accepted"
