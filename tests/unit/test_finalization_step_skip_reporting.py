"""Regression test: finalization step skip reporting.

FIX-B: the silent `except ImportError: pass` pattern in finalization steps
masked quality degradation. When an optional module (memory_tree,
semantic_compressor, vocabulary_enforcer) was unavailable, the step reported
'ok' even though it did nothing. Now it raises _FinalizationStepSkipped which
_run_finalization_step records as 'skip: <reason>'.

This test verifies:
1. _FinalizationStepSkipped is caught and recorded as 'skip'.
2. Real exceptions are still recorded as 'fail'.
3. Successful steps still record as 'ok'.
"""

from __future__ import annotations

import pytest

from novel_generator.finalization import (
    _FinalizationStepSkipped,
    _run_finalization_step,
)

pytestmark = pytest.mark.unit


def test_successful_step_records_ok():
    report = {}
    _run_finalization_step(report, "good_step", lambda: None)
    assert report["good_step"] == "ok"


def test_skipped_step_records_skip_with_reason():
    def step():
        raise _FinalizationStepSkipped("module_x unavailable")

    report = {}
    _run_finalization_step(report, "skipped_step", step)
    assert report["skipped_step"].startswith("skip:")
    assert "module_x unavailable" in report["skipped_step"]


def test_failed_step_records_fail():
    def step():
        raise ValueError("something broke")

    report = {}
    _run_finalization_step(report, "bad_step", step)
    assert report["bad_step"].startswith("fail:")
    assert "something broke" in report["bad_step"]


def test_skip_distinct_from_fail():
    """A skip must not look like a fail — the quality dashboard treats
    them differently (skip = optional feature off, fail = broken)."""
    def skip_step():
        raise _FinalizationStepSkipped("optional")

    def fail_step():
        raise RuntimeError("real error")

    report = {}
    _run_finalization_step(report, "s", skip_step)
    _run_finalization_step(report, "f", fail_step)

    assert report["s"].startswith("skip:")
    assert report["f"].startswith("fail:")
    assert report["s"] != report["f"]
