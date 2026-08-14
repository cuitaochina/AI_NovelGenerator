# -*- coding: utf-8 -*-
"""FIX-54: a critic-rejected version must not become best_content / be finalized.

Scenario: the analyzer scores every version ABOVE threshold, so the critic is
consulted in gating mode. The critic firmly rejects (rating=Reject, score below
critic_warning_floor). The rewritten version must NOT be promoted to
best_content or returned as final_content - the initial draft must be preserved
as the only critic-accepted version.

Root cause (pre-fix): the best-version promotion (overall_score > best_score)
and flat-score promotion both ignored critic_pass, so a critic-rejected rewrite
could become best_content and be returned as final_content.
"""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.quality_loop_controller import QualityLoopController


class _HighScoreAnalyzer:
    def analyze_content(self, content, chapter_num=0):
        return {"剧情连贯性": 9.2, "角色一致性": 9.0, "写作质量": 9.1,
                "架构遵循度": 9.0, "设定遵循度": 9.0, "字数达标率": 9.0,
                "情感张力": 9.0, "系统机制": 9.0, "字数": 5000,
                "综合评分": 9.1, "_llm_parse_failed": False}


class _FirmRejectCritic:
    def critique_chapter(self, content, **kw):
        return {"rating": "Reject", "score": 3.0, "toxic_comment": "OOC",
                "improvement_demand": "fix", "parse_failed": False}


class _RewriteAdapter:
    def invoke(self, prompt):
        import json
        body = "第1章 测试\n\n" + ("优质重写后的正文内容。" * 700)
        return json.dumps({"change_log": ["x"], "self_check": ["y"],
                           "revised_text": body}, ensure_ascii=False)


def _build_controller(tmp):
    cfg = {"interface_format": "openai", "api_key": "sk", "base_url": "x",
           "model_name": "m", "temperature": 0.7, "max_tokens": 4000,
           "timeout": 60, "default_quality_threshold": 8.5, "max_iterations": 2}
    ctrl = QualityLoopController(tmp, cfg)
    ctrl.analyzer = _HighScoreAnalyzer()
    ctrl.critic_agent = _FirmRejectCritic()
    ctrl.llm_adapter = _RewriteAdapter()
    ctrl.consistency_checker = None
    ctrl.hook_tracker = None
    ctrl.timeline_manager = None
    ctrl.thread_tracker = None
    ctrl.pattern_detector = None
    ctrl.stats_monitor = None
    ctrl.problem_learner = None
    return ctrl


def test_critic_rejected_version_not_finalized():
    """The critic-rejected rewrite must not become the finalized content."""
    tmp = tempfile.mkdtemp()
    ctrl = _build_controller(tmp)
    initial = "第1章 测试\n\n" + ("正文内容测试。" * 900)
    result = ctrl.execute_quality_loop(
        initial, chapter_num=1, threshold=8.5, max_iterations_override=2
    )
    content = result.get("content", "")
    assert "优质重写后的正文内容" not in content, (
        "critic-rejected rewrite was promoted to best_content and returned as "
        "final content; promotion must respect critic_pass"
    )
    assert content.strip() == initial.strip(), (
        "final content should be the initial draft (only accepted version), "
        "not the critic-rejected rewrite"
    )
