# -*- coding: utf-8 -*-
"""FIX-95: a chapter whose BEST version passed cleanly must not be blocked by
conflicts that only appear in later, discarded iterations.

Root cause: when the quality loop exhausted max_iterations, the post-loop code
gated the chapter on the LAST iteration's trigger_reasons (``last_reasons``).
But ``final_content`` is ``best_content`` -- the highest-scoring version --
which may come from an earlier iteration that the non-deterministic LLM
consistency reviewer passed cleanly. A chapter whose finalized content had no
conflict was therefore marked ``hard_gate_blocked`` because a later, discarded
(regressed) rewrite happened to flag a different conflict, and the P1-D defense
in generation_handlers.py skipped finalization.

Contract: the post-loop hard gate must evaluate the trigger_reasons of the
iteration that PRODUCED best_content, not the last iteration's.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _PeakThenRegressAnalyzer:
    """First call peaks (6.8); every later call regresses (5.5)."""
    _counter = 0

    def analyze_content(self, content, chapter_num=0):
        _PeakThenRegressAnalyzer._counter += 1
        base = 6.8 if _PeakThenRegressAnalyzer._counter == 1 else 5.5
        return {
            "\u5267\u60c5\u8fde\u8d2f\u6027": base,
            "\u89d2\u8272\u4e00\u81f4\u6027": base,
            "\u5199\u4f5c\u8d28\u91cf": base,
            "\u67b6\u6784\u9075\u5faa\u5ea6": base,
            "\u8bbe\u5b9a\u9075\u5faa\u5ea6": base,
            "\u5b57\u6570\u8fbe\u6807\u7387": base,
            "\u60c5\u611f\u5f20\u529b": base,
            "\u7cfb\u7edf\u673a\u5236": base,
            "\u5b57\u6570": 5000,
            "\u7efc\u5408\u8bc4\u5206": base,
            "_llm_parse_failed": False,
        }


class _CleanThenConflictChecker:
    """Clean on the first consistency check; conflict on every check after."""
    _counter = 0

    def check_consistency(self, content, chapter_num):
        _CleanThenConflictChecker._counter += 1
        if _CleanThenConflictChecker._counter == 1:
            return []
        return [
            {
                "severity": "high",
                "rule": "test_conflict",
                "message": "regression-iteration conflict",
            }
        ]

    def update_facts(self, content, chapter_num):
        pass


class _StubAdapter:
    def invoke(self, prompt):
        body = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + (
            "\u91cd\u5199\u540e\u7684\u6b63\u6587\u5185\u5bb9\u3002" * 700
        )
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai",
        "api_key": "sk",
        "base_url": "x",
        "model_name": "m",
        "temperature": 0.7,
        "max_tokens": 4000,
        "timeout": 60,
        "default_quality_threshold": 8.5,
        "max_iterations": 1,
        "quality_policy": {
            "consistency_hard_gate": True,
            "enable_llm_consistency_check": False,
            "enable_timeline_check": False,
            "enable_compression": False,
            "force_critic_logging_each_iteration": False,
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _PeakThenRegressAnalyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = _CleanThenConflictChecker()
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_best_version_clean_not_blocked_by_later_conflict():
    """The finalized content is the clean best version; a conflict found only
    in a later, discarded (regressed) iteration must not block finalization."""
    _PeakThenRegressAnalyzer._counter = 0
    _CleanThenConflictChecker._counter = 0
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n" + (
        "\u6b63\u6587\u5185\u5bb9\u6d4b\u8bd5\u3002" * 900
    )
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=1
    )
    status = result.get("status", "")
    final_score = result.get("final_score", 0.0)
    logs = result.get("logs", [])

    # Sanity: the best version (iter 0) was clean and the last iteration
    # logged a consistency conflict that the loop discarded via regression.
    assert len(logs) >= 2, f"expected >=2 iterations, got {len(logs)}: {logs}"
    first_reasons = logs[0].get("trigger_reasons", [])
    last_reasons = logs[-1].get("trigger_reasons", [])
    assert not any(r.startswith("hard_gate_") for r in first_reasons), (
        f"iter 0 (best version) should be clean, got {first_reasons}"
    )
    assert any(r.startswith("hard_gate_") for r in last_reasons), (
        f"last iteration should flag a conflict, got {last_reasons}"
    )

    # FIX-95: gate on the best version's reasons, which are clean.
    assert not result.get("hard_gate_blocked", False), (
        f"Chapter finalized the clean best version but was blocked by the "
        f"last (discarded) iteration's conflict -- status={status!r}, "
        f"final_score={final_score}, hard_gate_reasons="
        f"{result.get('hard_gate_reasons')}"
    )
    assert status != "hard_gate_blocked", (
        f"Clean best version must finalize, got status={status!r}"
    )
