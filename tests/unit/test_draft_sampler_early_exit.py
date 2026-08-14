# -*- coding: utf-8 -*-
"""R40-B: early-ceiling exit in best-of-N.

Once a draft sample reaches the quality threshold (default 8.5), it is
ceiling-level by definition; generating the remaining samples cannot beat
"already at ceiling" and only burns time/tokens. This makes high N safe in
practice: the worst case is "the first N-1 samples missed ceiling, the Nth
found it" (full N generated), the best case is "sample 1 hit ceiling"
(1/N generated).

Contract preserved: the return is always (best_draft_text, scores_list).
The only behavioral change is that fewer LLM calls may be made when a
ceiling draft appears early.
"""
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

from novel_generator import draft_sampler as ds  # noqa: E402


def _make_fake_generate(calls, drafts):
    """Build a fake generate_chapter_draft that records call order and
    returns the next pre-baked draft each time it's invoked."""
    state = {"i": 0}

    def fake(**kwargs):
        idx = state["i"]
        calls.append(idx)
        state["i"] += 1
        return drafts[idx]

    return fake


def _make_fake_scorer(scores):
    """Build a fake scorer whose score_content returns a scores dict where
    ALL weighted dims share the target value, so the clamped ceiling metric
    (calculate_weighted_score) and the unclamped selection metric agree and
    the test fires the early-exit at exactly the intended score."""
    state = {"i": 0}
    # 情感张力 写作质量 角色一致性 剧情连贯性 系统机制 设定遵循度 架构遵循度 字数达标率
    _DIMS = ("\u60c5\u611f\u5f20\u529b", "\u5199\u4f5c\u8d28\u91cf",
             "\u89d2\u8272\u4e00\u81f4\u6027", "\u5267\u60c5\u8fde\u8d2f\u6027",
             "\u7cfb\u7edf\u673a\u5236", "\u8bbe\u5b9a\u9075\u5faa\u5ea6",
             "\u67b6\u6784\u9075\u5faa\u5ea6", "\u5b57\u6570\u8fbe\u6807\u7387")

    class FakeScorer:
        def score_content(self, text, architecture_context=None, blueprint_context=None):
            idx = state["i"]
            state["i"] += 1
            return {dim: scores[idx] for dim in _DIMS}

    return FakeScorer()


def test_early_exit_when_ceiling_hit():
    """Sample 1 scores 8.6 (>= 8.5) -> must stop after 1 call, not generate
    all N. Verifies the early-ceiling path short-circuits the loop."""
    calls = []
    drafts = ["draft_ceiling", "draft_unused_2", "draft_unused_3"]
    fake_gen = _make_fake_generate(calls, drafts)
    fake_scorer = _make_fake_scorer([8.6, 7.0, 7.5])
    # Patch the imports the function does internally.
    import novel_generator.chapter as chapter_mod
    import chapter_quality_analyzer as cqa_mod
    orig_gen = chapter_mod.generate_chapter_draft
    orig_scorer = cqa_mod.LLMSemanticScorer
    chapter_mod.generate_chapter_draft = fake_gen
    cqa_mod.LLMSemanticScorer = lambda cfg: fake_scorer
    try:
        best, scores = ds.generate_chapter_draft_best_of_n(
            3, {}, {"quality_policy": {"default_quality_threshold": 8.5}},
            "wxhyj", 1,
        )
    finally:
        chapter_mod.generate_chapter_draft = orig_gen
        cqa_mod.LLMSemanticScorer = orig_scorer
    assert best == "draft_ceiling", f"expected ceiling draft, got {best!r}"
    assert len(calls) == 1, f"early exit must stop after 1 sample, got {len(calls)} calls"
    assert abs(scores[0] - 8.6) < 0.01, f"expected ~8.6, got {scores[0]}"


def test_full_n_when_no_ceiling():
    """Control: when no sample reaches 8.5, all N must be generated and the
    best returned. Proves the early-exit did not silently disable selection."""
    calls = []
    drafts = ["a", "b", "c"]
    fake_gen = _make_fake_generate(calls, drafts)
    fake_scorer = _make_fake_scorer([7.5, 8.2, 7.9])  # all below 8.5
    import novel_generator.chapter as chapter_mod
    import chapter_quality_analyzer as cqa_mod
    orig_gen = chapter_mod.generate_chapter_draft
    orig_scorer = cqa_mod.LLMSemanticScorer
    chapter_mod.generate_chapter_draft = fake_gen
    cqa_mod.LLMSemanticScorer = lambda cfg: fake_scorer
    try:
        best, scores = ds.generate_chapter_draft_best_of_n(
            3, {}, {"quality_policy": {"default_quality_threshold": 8.5}},
            "wxhyj", 1,
        )
    finally:
        chapter_mod.generate_chapter_draft = orig_gen
        cqa_mod.LLMSemanticScorer = orig_scorer
    assert len(calls) == 3, f"no ceiling -> must generate all N, got {len(calls)}"
    assert best == "b", f"expected best sample 'b', got {best!r}"


def test_custom_threshold_respected():
    """A lower ceiling threshold (8.0) must trigger early exit when a draft
    hits 8.2 -- proves the threshold is read from config, not hardcoded."""
    calls = []
    drafts = ["a", "b"]
    fake_gen = _make_fake_generate(calls, drafts)
    fake_scorer = _make_fake_scorer([8.2, 9.0])
    import novel_generator.chapter as chapter_mod
    import chapter_quality_analyzer as cqa_mod
    orig_gen = chapter_mod.generate_chapter_draft
    orig_scorer = cqa_mod.LLMSemanticScorer
    chapter_mod.generate_chapter_draft = fake_gen
    cqa_mod.LLMSemanticScorer = lambda cfg: fake_scorer
    try:
        best, scores = ds.generate_chapter_draft_best_of_n(
            2, {}, {"quality_policy": {"default_quality_threshold": 8.0}},
            "wxhyj", 1,
        )
    finally:
        chapter_mod.generate_chapter_draft = orig_gen
        cqa_mod.LLMSemanticScorer = orig_scorer
    assert len(calls) == 1, f"threshold 8.0 + 8.2 -> early exit, got {len(calls)}"
    assert best == "a"


if __name__ == "__main__":
    import unittest

    unittest.main(verbosity=2)
