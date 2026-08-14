# -*- coding: utf-8 -*-
"""Regression test: modern medical/corporate terms flagged by the DeepSeek-era
critic must be detected and deterministically cleaned.

These terms were absent from both _MODERN_VOCAB_WORDS and
_MODERN_VOCAB_REPLACEMENTS, allowing them to slip into final chapter text.
"""
import pytest

from novel_generator.quality_loop_controller import (
    clean_modern_vocabulary,
    detect_modern_vocabulary,
)

# Terms the critic explicitly rejected in Round-13 DeepSeek output.
ROUND13_FLAGGED_TERMS = ["基础代谢", "生理自检", "清零"]


@pytest.mark.unit
@pytest.mark.parametrize("term", ROUND13_FLAGGED_TERMS)
def test_round13_terms_detected(term):
    """Each flagged term must appear in detect_modern_vocabulary output."""
    sample = f"废脉{term}低下，这让他很痛苦。"
    detected = detect_modern_vocabulary(sample)
    assert term in detected, f"'{term}' not detected"


@pytest.mark.unit
@pytest.mark.parametrize("term", ROUND13_FLAGGED_TERMS)
def test_round13_terms_cleaned(term):
    """Each flagged term must be replaced by clean_modern_vocabulary."""
    sample = f"他的{term}已经不行了。"
    cleaned, replaced = clean_modern_vocabulary(sample)
    assert term in replaced, f"'{term}' not in replaced dict"
    assert term not in cleaned, f"'{term}' still present after cleaning"


@pytest.mark.unit
def test_round13_full_sentence_cleaned():
    """A realistic sentence with multiple flagged terms is fully cleaned."""
    sample = (
        "废脉基础代谢低下，骨骼密度已降到危险的程度。"
        "他用极短的时间完成了生理自检。利用价值就清零了。"
    )
    cleaned, replaced = clean_modern_vocabulary(sample)
    for term in ["基础代谢", "生理自检", "清零", "骨骼密度"]:
        assert term not in cleaned, f"'{term}' survived cleaning"
    assert len(replaced) >= 4
