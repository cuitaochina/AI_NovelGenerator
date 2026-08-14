# -*- coding: utf-8 -*-
"""Round-17 regression: modern financial/gambling vocab (136.4 category) must
be detected AND cleaned, and gated as a backstop by the purity validator.

Evidenced by the synergy ch95 draft leak:
  "左臂是收账的抵押品，他触发了抵押清偿，还下注了。"
These are modern financial/gambling concepts with unambiguous classical
rewrites (押注/索债/抵当之物/抵当偿清), so they belong in both the
deterministic-clean path and the purity gate.
"""
import importlib.util
import pathlib

import pytest

from novel_generator.quality_loop_controller import (
    clean_modern_vocabulary,
    detect_modern_vocabulary,
)

_spec = importlib.util.spec_from_file_location(
    "npv_round17",
    str(pathlib.Path(__file__).resolve().parents[2]
        / "novel_generator" / "validators" / "narrative_purity_validator.py"),
)
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)

ROUND17_TERMS = ["收账", "抵押品", "抵押清偿"]  # 下注 is ambiguous (classical 倾注/寄注 vs modern gamble), left to the LLM rewrite path.


@pytest.mark.unit
@pytest.mark.parametrize("term", ROUND17_TERMS)
def test_round17_terms_detected(term):
    sample = f"他{term}了，付出代价。"
    detected = detect_modern_vocabulary(sample)
    assert term in detected, f"'{term}' not detected"


@pytest.mark.unit
def test_round17_terms_cleaned():
    sample = "左臂是收账的抵押品，他触发了抵押清偿。"
    cleaned, replaced = clean_modern_vocabulary(sample)
    for term in ROUND17_TERMS:
        assert term in replaced, f"'{term}' not in replaced dict"
        assert term not in cleaned, f"'{term}' survived cleaning"
    # Classical rewrites must be present and read naturally.
    assert "索债" in cleaned and "抵当" in cleaned


@pytest.mark.unit
def test_round17_validator_flags_raw_leak():
    # System-1 backstop: raw leak (pre-clean) must be flagged.
    leak = "左臂是收账的抵押品，触发了抵押清偿。"
    r = npv.validate_narrative_purity(leak)
    assert not r["passed"], r["violations"]
    assert r["violations"]  # at least one violation recorded


@pytest.mark.unit
def test_round17_classical_rewrite_not_false_positive():
    # The classical replacements must NOT trip the validator.
    classical = "他押注于这一剑，索债既久，以抵当之物偿清旧欠。"
    r = npv.validate_narrative_purity(classical)
    assert r["passed"], r["violations"]
