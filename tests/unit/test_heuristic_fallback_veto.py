"""
FIX-46: heuristic-fallback veto miscalibration.

When LLM scoring fails and the analyzer falls back to keyword heuristics,
the veto dimensions are computed by crude keyword counters that rarely reach
the 6.0 veto threshold. This forces calculate_weighted_score to return
min(score, 5.0), making every fallback-scored chapter impossible to pass
the quality loop. The veto threshold was calibrated for LLM-level scoring.
"""
import tempfile
from pathlib import Path

from chapter_quality_analyzer import ChapterQualityAnalyzer, calculate_weighted_score


_READABLE_CHAPTER = (
    "林墨站在悬崖边缘，寒风卷起他的衣角。他握紧了手中的玉简，指节发白。"
    "身后传来脚步声，他没有回头。他知道来者是谁。"
    "因为师尊曾说过，这条路只能一个人走。"
    "所以他握紧了剑，然而心中却没有恐惧。"
    "突然，一道剑光破空而来。于是他侧身闪避，接着反手一剑。"
)


def _make_fallback_analyzer(tmp_path):
    arch = tmp_path / "Novel_architecture.txt"
    arch.write_text("这是一个仙侠小说。世界观设定包含修仙体系。", encoding="utf-8")
    return ChapterQualityAnalyzer(str(tmp_path), llm_config={})


def test_heuristic_fallback_does_not_force_veto_floor(tmp_path):
    analyzer = _make_fallback_analyzer(tmp_path)
    scores = analyzer.analyze_content(_READABLE_CHAPTER, use_llm=False, target_word_count=500)
    weighted = calculate_weighted_score(scores)
    assert weighted > 5.0, (
        "Heuristic fallback forced readable chapter to 5.0 veto floor: " + repr(weighted)
    )


def test_borderline_structural_dim_does_not_flat_lock_to_5():
    """A single noisy/borderline structural dimension (e.g. 5.8, just under
    the 6.0 normal threshold) must NOT veto the whole chapter to a flat 5.0.

    Root cause: the old veto returned min(score, 5.0) for ANY critical dim
    < 6.0. The LLM scorer is noisy on structural dims, so a chapter whose
    prose scored 9.x could be locked to 5.0 by one dim flickering to 5.8,
    making the quality loop unable to converge (user ch10 case). The fix
    reserves the hard veto for catastrophic dims (<4.5 for LLM) and applies
    a proportional penalty in the borderline band instead.
    """
    scores = {
        "情感张力": 9.2, "写作质量": 9.6, "角色一致性": 9.8,
        "剧情连贯性": 8.5, "系统机制": 9.5, "设定遵循度": 9.0,
        "架构遵循度": 5.8, "字数达标率": 9.0,
        "评分模式": "LLM语义评分（加权）", "_llm_parse_failed": False,
    }
    weighted = calculate_weighted_score(scores)
    assert weighted > 5.0, "borderline dim flat-locked to 5.0: " + repr(weighted)
    assert weighted < 9.0, "borderline penalty did not lower score: " + repr(weighted)


def test_multiple_borderline_dims_accumulate_penalty():
    """Two borderline structural dims should penalize more than one, but the
    chapter must still not be discarded as 5.0 garbage when prose is strong."""
    scores = {
        "情感张力": 9.0, "写作质量": 9.0, "角色一致性": 5.8,
        "剧情连贯性": 5.8, "系统机制": 9.0, "设定遵循度": 9.0,
        "架构遵循度": 9.0, "字数达标率": 9.0,
        "评分模式": "LLM语义评分（加权）", "_llm_parse_failed": False,
    }
    one = calculate_weighted_score({**scores, "剧情连贯性": 9.0})
    two = calculate_weighted_score(scores)
    assert two < one, "second borderline dim should add penalty"
    assert two >= 5.0, "penalty floor is 5.0: " + repr(two)


def test_llm_scoring_still_applies_veto_normally():
    llm_scores = {
        "情感张力": 9.0,
        "写作质量": 8.5,
        "角色一致性": 4.0,
        "剧情连贯性": 8.0,
        "系统机制": 8.0,
        "设定遵循度": 8.0,
        "架构遵循度": 8.0,
        "字数达标率": 9.0,
        "评分模式": "LLM语义评分（加权）",
        "_llm_parse_failed": False,
    }
    weighted = calculate_weighted_score(llm_scores)
    assert weighted <= 5.0, "Genuine LLM veto must still apply: " + repr(weighted)
