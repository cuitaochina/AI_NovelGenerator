from __future__ import annotations

from typing import cast

import pytest

from novel_generator.quality_loop_controller import (
    PARSE_FAILURE_STREAK_LIMIT,
    QualityLoopController,
    QualityLoopPolicy,
    _normalize_initial_content,
    _normalize_quality_loop_inputs,
    _resolve_overall_score,
    _safe_bool,
)


def test_load_policy_supports_force_critic_logging_switch():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(
        controller,
        {"quality_policy": {"force_critic_logging_each_iteration": True}},
    )
    assert policy.force_critic_logging_each_iteration is True


def test_should_invoke_critic_when_forced_below_threshold():
    controller = cast(
        QualityLoopController,
        cast(
            object,
            type(
                "_DummyController",
                (),
                {
                    "critic_agent": object(),
                    "policy": QualityLoopPolicy(force_critic_logging_each_iteration=True),
                },
            )(),
        ),
    )
    assert QualityLoopController._should_invoke_critic(controller, overall_score=6.2, threshold=8.5)


def test_should_not_invoke_critic_without_force_below_threshold():
    controller = cast(
        QualityLoopController,
        cast(
            object,
            type(
                "_DummyController",
                (),
                {
                    "critic_agent": object(),
                    "policy": QualityLoopPolicy(force_critic_logging_each_iteration=False),
                },
            )(),
        ),
    )
    assert not QualityLoopController._should_invoke_critic(
        controller,
        overall_score=6.2,
        threshold=8.5,
    )


def test_safe_bool_parses_string_values():
    assert _safe_bool("true") is True
    assert _safe_bool("false") is False
    assert _safe_bool("0") is False
    assert _safe_bool("1") is True
    assert _safe_bool("unknown", default=True) is True


def test_load_policy_parses_boolean_switches_from_strings():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(
        controller,
        {
            "quality_policy": {
                "enable_llm_consistency_check": "false",
                "consistency_hard_gate": "0",
                "enable_timeline_check": "no",
                "timeline_hard_gate": "off",
                "enable_compression": "true",
                "force_critic_logging_each_iteration": "yes",
            }
        },
    )

    assert policy.enable_llm_consistency_check is False
    assert policy.consistency_hard_gate is False
    assert policy.enable_timeline_check is False
    assert policy.timeline_hard_gate is False
    assert policy.enable_compression is True
    assert policy.force_critic_logging_each_iteration is True


def test_normalize_quality_loop_inputs_clamps_values():
    policy = QualityLoopPolicy(
        default_quality_threshold=9.0,
        min_word_count_before_expand=3500,
        target_word_count_after_expand=4000,
    )
    threshold, min_words, target_words = _normalize_quality_loop_inputs(
        threshold=99,
        min_word_count=-1,
        target_word_count=1200,
        policy=policy,
    )

    assert threshold == 10.0
    assert min_words == 3500
    assert target_words == 3500


def test_load_policy_caps_max_iterations_for_safety():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(
        controller,
        {"quality_policy": {"max_iterations": 999}},
    )
    assert policy.max_iterations == 50


def test_load_policy_parses_parse_failure_streak_limit():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(
        controller,
        {"quality_policy": {"parse_failure_streak_limit": "7"}},
    )
    assert policy.parse_failure_streak_limit == 7


def test_load_policy_parses_final_score_floor_thresholds():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(
        controller,
        {"quality_policy": {"min_architecture_score": "8.6", "min_plot_coherence_score": "7.4"}},
    )
    assert policy.min_architecture_score == 8.6
    assert policy.min_plot_coherence_score == 7.4


def test_load_policy_uses_default_parse_failure_streak_limit():
    controller = cast(QualityLoopController, cast(object, object()))
    policy = QualityLoopController._load_policy(controller, {"quality_policy": {}})
    assert policy.parse_failure_streak_limit == PARSE_FAILURE_STREAK_LIMIT


def test_resolve_overall_score_falls_back_to_dimension_average():
    score = _resolve_overall_score(
        {
            "综合评分": "invalid",
            "剧情连贯性": 8.0,
            "角色一致性": 9.0,
            "写作质量": 7.0,
            "架构遵循度": 8.0,
            "设定遵循度": 9.0,
            "情感张力": 8.0,
            "系统机制": 7.0,
        }
    )
    assert score == 8.0


def test_normalize_initial_content_handles_none_and_trims():
    assert _normalize_initial_content(None) == ""
    assert _normalize_initial_content("  abc  ") == "abc"


def test_execute_quality_loop_returns_invalid_input_for_empty_content():
    dummy = cast(
        QualityLoopController,
        cast(
            object,
            type(
                "_DummyController",
                (),
                {
                    "policy": QualityLoopPolicy(),
                    "novel_path": ".",
                },
            )(),
        ),
    )

    result = QualityLoopController.execute_quality_loop(
        dummy,
        initial_content="   ",
        chapter_num=1,
    )

    assert result["status"] == "invalid_input"
    assert result["iterations"] == 0
    assert result["final_score"] == 0.0
    assert result["parse_failure_guard_engaged"] is False


def test_evaluate_final_score_floors_blocks_low_architecture_and_coherence():
    controller = cast(QualityLoopController, object.__new__(QualityLoopController))
    controller.policy = QualityLoopPolicy(min_architecture_score=8.5, min_plot_coherence_score=8.2)

    reasons, final_dimension_scores = QualityLoopController._evaluate_final_score_floors(
        controller,
        {"架构遵循度": 7.8, "剧情连贯性": 8.0, "写作质量": 9.1},
    )

    assert reasons == [
        "hard_gate_architecture_floor:7.80<8.50",
        "hard_gate_plot_coherence_floor:8.00<8.20",
    ]
    assert final_dimension_scores == {"架构遵循度": 7.8, "剧情连贯性": 8.0}


class _StaticAnalyzer:
    def __init__(self, scores):
        self._scores = scores

    def analyze_content(self, _content, chapter_num=0):
        return dict(self._scores)


class _RejectingCritic:
    def critique_chapter(self, *_args, **_kwargs):
        return {
            "rating": "Reject",
            "score": 4.2,
            "toxic_comment": "开头有点钝，爆点不够狠。",
            "improvement_demand": "把冲突和钩子再往前提。",
            "parse_failed": False,
        }


def _build_minimal_controller_for_execute(scores, *, force_logging=False):
    controller = cast(QualityLoopController, object.__new__(QualityLoopController))
    controller.policy = QualityLoopPolicy(
        max_iterations=0,
        default_quality_threshold=8.5,
        force_critic_logging_each_iteration=force_logging,
        enable_compression=False,
        enable_llm_consistency_check=False,
        consistency_hard_gate=False,
        enable_timeline_check=False,
        timeline_hard_gate=False,
    )
    controller.novel_path = "."
    controller.analyzer = _StaticAnalyzer(scores)
    controller.critic_agent = _RejectingCritic()
    controller.consistency_checker = None
    controller.timeline_manager = None
    controller.problem_learner = None
    controller.character_lifecycle_validator = None
    controller.chapter_continuity_validator = None
    controller.cultivation_state_guard = None
    controller.character_uniqueness_validator = None
    controller.voice_tracker = None
    controller.density_checker = None
    controller.safety_filter = None
    controller.pattern_detector = None
    controller.hook_tracker = None
    controller.thread_tracker = None
    controller.enable_llm_consistency_check = False
    controller.consistency_hard_gate = False
    controller.continuity_hard_gate = False
    controller.cultivation_hard_gate = False
    controller.enable_timeline_check = False
    controller.timeline_hard_gate = False
    controller.word_count_hard_gate = False
    controller.romance_hard_gate = False
    controller.critic_hard_gate = True
    controller._canonical_system_term = None
    controller._log_llm_conversation = lambda *a, **kw: None
    controller._run_llm_consistency_review = lambda content, chapter_num=0: ""
    controller.llm_adapter = None
    controller.polish_adapter = None
    controller._sanitize_external_track_terms = lambda content: (content, 0)
    controller._detect_external_track_tech_terms = lambda content: []
    controller.iteration_logs = []
    controller._tried_dimensions = []
    controller._retry_temperature_boost = 0.0
    controller._current_chapter = 0
    controller._current_iteration = 0
    controller._current_attempt_label = "test"
    controller._last_round_score_info = {}
    controller._emit_progress = lambda *args, **kwargs: None
    controller._normalize_system_terms = lambda content: (content, "", 0)
    controller._sanitize_external_track_terms = lambda content: (content, 0)
    controller._detect_external_track_tech_terms = lambda _content: []
    controller._check_logic_guard_issues = lambda _content: []
    controller._evaluate_final_score_floors = lambda _scores: ([], {})
    controller._post_loop_updates = lambda *args, **kwargs: None
    controller._compress_content = lambda *args, **kwargs: ""
    controller._expand_content = lambda *args, **kwargs: ""
    controller._targeted_optimize = lambda *args, **kwargs: ""
    controller._polish_content = lambda *args, **kwargs: ""
    controller._rewrite_chapter = lambda *args, **kwargs: pytest.fail("unexpected rewrite")
    return controller


def test_execute_quality_loop_does_not_hard_lock_to_6_on_critic_reject_after_threshold():
    controller = _build_minimal_controller_for_execute(
        {
            "综合评分": 8.8,
            "情节推进": 8.8,
            "人物塑造": 8.6,
            "文笔质量": 8.7,
            "开头吸引力": 8.9,
            "字数": 5000,
        }
    )

    result = QualityLoopController.execute_quality_loop(
        controller,
        initial_content="这是一个已经达标的章节。",
        chapter_num=1,
        threshold=8.5,
        min_word_count=1000,
        target_word_count=2000,
        skip_expand=True,
    )

    # FIX-55: critic rejection must block finalize-on-pass. The chapter
    # should NOT be finalized as "success" when the critic firmly rejects.
    assert result["status"] != "success", (
        "critic-rejected chapter must not be finalized as success"
    )
    # The raw score should still be 8.8 (critic_floor_clamp must not fire
    # because critic_score 4.2 > clamp_threshold 4.0)
    assert result["logs"][-1]["raw_score"] == 8.8
    assert result["logs"][-1]["critic_score"] == 4.2
    assert "critic_reject" in result["logs"][-1]["trigger_reasons"]
    assert "毒舌读者拒收" in result["logs"][-1]["critic_feedback"]


def test_generate_improvement_plan_prioritizes_toxic_feedback():
    controller = cast(QualityLoopController, object.__new__(QualityLoopController))
    controller._tried_dimensions = []
    controller._last_round_score_info = {}
    controller.consistency_checker = None
    controller.density_checker = None
    controller.voice_tracker = None
    controller.timeline_manager = None
    controller.thread_tracker = None
    controller.hook_tracker = None
    controller.pattern_detector = None
    controller.safety_filter = None
    controller.llm_adapter = type(
        "_StubAdapter",
        (),
        {"invoke": staticmethod(lambda prompt: prompt)},
    )()

    plan = QualityLoopController._generate_improvement_plan(
        controller,
        {
            "综合评分": 8.8,
            "文笔质量": 7.2,
            "毒舌反馈": "【毒舌读者拒收】评分4.2。整改要求：把冲突和钩子再往前提。",
        },
        "章节正文",
        chapter_num=1,
    )

    assert "S级紧急修正令" in plan
    assert "毒舌读者拒收" in plan
    assert "把冲突和钩子再往前提" in plan
