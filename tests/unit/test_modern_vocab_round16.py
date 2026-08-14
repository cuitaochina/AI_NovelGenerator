# -*- coding: utf-8 -*-
"""Regression test: label-style psychology/medical terms must be detected
and cleaned. These break immersion in classical/cultivation fiction.
"""
import pytest

from novel_generator.quality_loop_controller import (
    clean_modern_vocabulary,
    detect_modern_vocabulary,
)

# Terms found by systematic scan across 12 chapters (Round-16).
ROUND16_FLAGGED_TERMS = [
    "肾上腺素",
    "多巴胺",
    "内啡肽",
    "应激反应",
    "生理反应",
    "恐惧过度",
    "条件反射",
]


@pytest.mark.unit
@pytest.mark.parametrize("term", ROUND16_FLAGGED_TERMS)
def test_round16_terms_detected(term):
    sample = f"他的{term}让他失去控制。"
    detected = detect_modern_vocabulary(sample)
    assert term in detected, f"'{term}' not detected"


@pytest.mark.unit
@pytest.mark.parametrize("term", ROUND16_FLAGGED_TERMS)
def test_round16_terms_cleaned(term):
    sample = f"这是{term}的表现。"
    cleaned, replaced = clean_modern_vocabulary(sample)
    assert term in replaced, f"'{term}' not in replaced dict"
    assert term not in cleaned, f"'{term}' survived cleaning"
