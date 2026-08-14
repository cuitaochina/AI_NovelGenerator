# -*- coding: utf-8 -*-
"""FIX-PLATEAU: score-plateau early-exit.

Root cause: the loop's three existing early-exits all miss oscillation INSIDE
the 0.3 regression band (e.g. 8.28 -> 8.03 -> 8.28, each step < 0.3 so the
regression gate at "overall_score < best_score - 0.3" never fires). Such a
chapter burns the full max_iterations thrashing on a ceiling it can never
cross, wasting minutes of LLM time for an identical best-version result.

Contract: when best_score hits no new peak for 3 consecutive iterations, the
loop accepts the best version and stops. The output is identical to running
to max_iterations (best version preserved) — only the wasted iterations are
removed. This never accepts a worse version.
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
import novel_generator.quality_loop_controller as _qlc
_qlc.MULTI_CRITIC_AVAILABLE = False
from novel_generator.quality_loop_controller import QualityLoopController


class _PlateauAnalyzer:
    """Climbs once then oscillates at a fixed ceiling under the threshold.

    Sequence: 8.0, 8.28, 8.28, 8.28, ... (peaks at iter1, never beats it).
    Deltas are 0 (flat) but scores never drop below best_score-0.3, so the
    regression gate never fires. Plateau is the only detector that can end
    this loop early.
    """
    _calls = 0

    def analyze_content(self, content, chapter_num=0):
        _PlateauAnalyzer._calls += 1
        score = 8.28 if _PlateauAnalyzer._calls >= 2 else 8.0
        return {
            "剧情连贯性": score, "角色一致性": score, "写作质量": score,
            "架构遵循度": score, "设定遵循度": score, "字数达标率": score,
            "情感张力": score, "系统机制": score, "字数": 5000,
            "综合评分": score, "_llm_parse_failed": False,
        }


class _StubAdapter:
    def invoke(self, prompt):
        body = "第1章 测试\n\n" + ("重写后的正文内容。" * 700)
        return json.dumps(
            {"change_log": ["x"], "self_check": ["y"], "revised_text": body},
            ensure_ascii=False,
        )


def _build_controller(tmp):
    cfg = {
        "interface_format": "openai", "api_key": "sk", "base_url": "x",
        "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
        "timeout": 60, "default_quality_threshold": 8.5, "max_iterations": 10,
        "quality_policy": {
            "stagnation_threshold": 0.01,
            "stagnation_count_limit": 100,
            "enable_llm_consistency_check": False,
            "consistency_hard_gate": False,
            "enable_timeline_check": False,
        },
    }
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _PlateauAnalyzer()
    ctrl.critic_agent = None
    ctrl.llm_adapter = _StubAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_plateau_exits_before_max_iterations():
    """best_score stuck at a ceiling must exit via plateau (< max iterations)
    while preserving the best version."""
    _PlateauAnalyzer._calls = 0
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=10
    )
    # Plateau must fire well before max_iterations (10+ scorings).
    assert _PlateauAnalyzer._calls <= 6, (
        f"Plateau did not fire early: analyzer called "
        f"{_PlateauAnalyzer._calls} times (expected <=6). Loop ran to "
        f"max_iterations instead of detecting the score plateau."
    )
    final_score = result.get("final_score", 0.0)
    assert final_score == 8.28, (
        f"Best version not preserved: expected 8.28, got {final_score}"
    )


if __name__ == "__main__":
    test_plateau_exits_before_max_iterations()
    print("PASS: FIX-PLATEAU plateau early-exit works")