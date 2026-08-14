# -*- coding: utf-8 -*-
"""FIX 35: a hard-gate-blocked chapter must abort finalization.

Root cause: quality_loop_controller sets status="hard_gate_blocked" when the
final score floors fail (rule_conflict / llm_consistency), but the P1-D
abort-finalization check in _run_quality_loop_with_reporting only matched
"hard_rejected" and "llm_auth_failure". A hard-gated chapter therefore
returned its content, got finalized, and its broken state propagated to
downstream chapters (front-matter summary, character state, vector store).

Contract: when status == "hard_gate_blocked", _run_quality_loop_with_reporting
must return "" so both callers (single-chapter + batch) skip finalization.
"""

from types import SimpleNamespace
from unittest.mock import patch

import ui.generation_handlers as gh


class _FakeVar:
    """Mimics a CustomTkinter StringVar."""

    def __init__(self, value: str = ""):
        self._value = value

    def get(self) -> str:
        return self._value


def _make_self(quality_loop_llm_name: str = "ql_test"):
    return SimpleNamespace(
        quality_loop_llm_var=_FakeVar(quality_loop_llm_name),
        critique_llm_var=_FakeVar(""),
        loaded_config={
            "llm_configs": {
                "ql_test": {
                    "interface_format": "openai",
                    "api_key": "sk-test",
                    "base_url": "http://localhost",
                    "model_name": "test-model",
                    "temperature": 0.7,
                    "max_tokens": 4000,
                    "timeout": 60,
                    "quality_policy": {"default_quality_threshold": 8.5},
                },
            },
            "choose_configs": {},
        },
        filepath_var=_FakeVar("/tmp/novel"),
        sync_pipeline_state=lambda **kw: None,
        _refresh_failure_class_panel=lambda **kw: None,
        _refresh_blueprint_checklist=lambda: None,
        safe_log_quality_score_event=lambda payload: None,
    )


class _FakeController:
    def __init__(self, *args, **kwargs):
        pass

    def execute_quality_loop(self, **kwargs):
        return {
            "content": "optimized body",
            "final_score": 5.0,
            "iterations": 3,
            "status": "hard_gate_blocked",
            "hard_gate_blocked": True,
            "hard_gate_reasons": [
                "hard_gate_rule_conflict",
                "hard_gate_llm_consistency",
            ],
            "failure_class": "consistency",
            "final_dimension_scores": {},
            "parse_failure_guard_engaged": False,
            "logs": [],
        }


def test_hard_gate_blocked_returns_empty_string_to_abort_finalization():
    """A hard-gate-blocked chapter must signal skip-finalization via empty string."""
    self_obj = _make_self()
    logged = []
    _ts = lambda msg: logged.append(msg)

    with patch(
        "novel_generator.quality_loop_controller.QualityLoopController",
        _FakeController,
    ):
        result = gh._run_quality_loop_with_reporting(
            self_obj,
            chapter_num=10,
            draft_text="draft body long enough to pass length checks " * 5,
            word_number=3000,
            _ts=_ts,
        )

    # The contract: empty string signals the caller to skip finalization.
    assert result == "", (
        f"hard_gate_blocked must return empty string to abort finalization, got: {result!r}"
    )
    assert any("跳过" in m for m in logged), (
        f"expected a skip-finalization log line, got: {logged}"
    )


def test_hard_rejected_still_aborts_finalization():
    """Regression guard: the pre-existing hard_rejected path must keep working."""
    self_obj = _make_self()

    class _HardRejectedController(_FakeController):
        def execute_quality_loop(self, **kwargs):
            return {
                "content": "body",
                "final_score": 2.0,
                "iterations": 4,
                "status": "hard_rejected",
                "hard_gate_blocked": True,
                "hard_gate_reasons": ["hard_gate_word_count_severe_underrun"],
                "failure_class": "length",
                "final_dimension_scores": {},
                "parse_failure_guard_engaged": False,
                "logs": [],
            }

    with patch(
        "novel_generator.quality_loop_controller.QualityLoopController",
        _HardRejectedController,
    ):
        result = gh._run_quality_loop_with_reporting(
            self_obj,
            chapter_num=5,
            draft_text="draft body " * 5,
            word_number=3000,
            _ts=lambda msg: None,
        )

    assert result == ""


def test_quality_loop_skipped_when_no_llm_configured():
    """Sanity: no quality-loop LLM configured -> returns draft unchanged."""
    self_obj = _make_self(quality_loop_llm_name="")
    result = gh._run_quality_loop_with_reporting(
        self_obj,
        chapter_num=1,
        draft_text="original draft",
        word_number=3000,
        _ts=lambda msg: None,
    )
    assert result == "original draft"
