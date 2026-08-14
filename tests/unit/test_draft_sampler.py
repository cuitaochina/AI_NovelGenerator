"""R40 contract tests: best-of-N draft selection (pure selection logic).

The integration path (generate_chapter_draft_best_of_n) is exercised end-to-end
via the ch96 harness; these tests lock in the deterministic selection core with
no LLM dependency.
"""

from __future__ import annotations

import math

from novel_generator.draft_sampler import select_best_of_n


def test_picks_highest_score():
    best_idx, norm = select_best_of_n([7.1, 8.4, 7.7])
    assert best_idx == 1
    assert norm == [7.1, 8.4, 7.7]


def test_handles_none_as_worst():
    # None scores rank below everything; a real score must win.
    best_idx, _ = select_best_of_n([None, 6.0, None])
    assert best_idx == 1


def test_all_none_returns_index_zero():
    # Deterministic fallback, never raises.
    best_idx, norm = select_best_of_n([None, None, None])
    assert best_idx == 0
    assert all(math.isinf(v) and v < 0 for v in norm)


def test_empty_input_is_safe():
    best_idx, norm = select_best_of_n([])
    assert best_idx == 0
    assert norm == []


def test_tie_picks_earliest():
    # Deterministic on ties: first max wins.
    best_idx, _ = select_best_of_n([8.0, 8.0, 7.9])
    assert best_idx == 0


def test_single_element():
    best_idx, _ = select_best_of_n([5.5])
    assert best_idx == 0



def test_resolve_best_of_n_reads_draft_sample_count():
    """draft_sample_count from the draft config's quality_policy gates
    best-of-N. Default (unset) -> n=1 (off, single-shot)."""
    from novel_generator.draft_sampler import resolve_best_of_n_settings

    cfg = {
        "llm_configs": {
            "DeepSeek-V4-Pro": {"quality_policy": {"draft_sample_count": 3}},
        },
    }
    n, scorer = resolve_best_of_n_settings(cfg, "DeepSeek-V4-Pro")
    assert n == 3
    # no quality_loop_llm set -> scorer is None (caller treats as off-safe)
    assert scorer is None


def test_resolve_best_of_n_defaults_off_when_unset():
    """When draft_sample_count is absent, n=1 so the single-shot path runs
    (the existing behavior the whole pipeline was built and validated on)."""
    from novel_generator.draft_sampler import resolve_best_of_n_settings

    cfg = {"llm_configs": {"DeepSeek-V4-Pro": {"quality_policy": {}}}}
    n, _ = resolve_best_of_n_settings(cfg, "DeepSeek-V4-Pro")
    assert n == 1


def test_resolve_best_of_n_scorer_routed_to_quality_loop_llm():
    """The scorer reuses the quality_loop_llm config so best-of-N judges
    drafts with the same model the quality loop already trusts."""
    from novel_generator.draft_sampler import resolve_best_of_n_settings

    cfg = {
        "llm_configs": {
            "DeepSeek-V4-Pro": {"quality_policy": {"draft_sample_count": 2}},
            "GLM-5.2": {"model_name": "glm-5.2"},
        },
        "choose_configs": {"quality_loop_llm": "GLM-5.2"},
    }
    n, scorer = resolve_best_of_n_settings(cfg, "DeepSeek-V4-Pro")
    assert n == 2
    assert scorer is not None
    assert scorer["model_name"] == "glm-5.2"



def test_selection_weighted_score_no_catastrophic_clamp():
    """The unclamped selection score must NOT collapse when one critical
    dimension is low. A draft with 架构遵循度=3.0 but strong craft (情感张力=8,
    写作质量=7.5, 角色一致性=8) should score ~7.5, not min(3.0, 5.0)=3.0.

    This is the fix for best-of-N discrimination: the clamped score made all
    drafts with low adherence score identically ~3.5, destroying selection.
    """
    from novel_generator.draft_sampler import _selection_weighted_score

    scores = {
        "情感张力": 8.0,      # 30% weight
        "写作质量": 7.5,      # 25%
        "角色一致性": 8.0,    # 25%
        "剧情连贯性": 7.0,    # 5%
        "系统机制": 7.0,      # 5%
        "设定遵循度": 7.0,    # 5%
        "架构遵循度": 3.0,    # 5% — LOW, but only 5% weight
        "字数达标率": 8.0,    # 0%
    }
    ws = _selection_weighted_score(scores)
    # unclamped: 0.3*8 + 0.25*7.5 + 0.25*8 + 0.05*7*3 + 0.05*3 = ~7.65
    assert ws is not None
    assert ws > 7.0, f"low-adherence draft with strong craft must score >7.0, got {ws}"
    assert ws < 8.0  # not inflated either


def test_selection_weighted_score_none_safe():
    from novel_generator.draft_sampler import _selection_weighted_score
    assert _selection_weighted_score(None) is None
    assert _selection_weighted_score({}) is None


def test_selection_weighted_score_discriminates_craft():
    """Two drafts with identical adherence but different craft quality must
    get different selection scores (the whole point of best-of-N)."""
    from novel_generator.draft_sampler import _selection_weighted_score

    base = {"架构遵循度": 3.0, "剧情连贯性": 6.0, "系统机制": 6.0,
            "设定遵循度": 6.0, "字数达标率": 7.0}
    weaker = dict(base, 情感张力=5.0, 写作质量=5.5, 角色一致性=5.0)
    stronger = dict(base, 情感张力=8.0, 写作质量=7.5, 角色一致性=8.0)
    ws_weak = _selection_weighted_score(weaker)
    ws_strong = _selection_weighted_score(stronger)
    assert ws_strong > ws_weak + 1.0, (
        f"craft difference must produce >1.0 score gap for discrimination, "
        f"got {ws_weak} vs {ws_strong}"
    )
