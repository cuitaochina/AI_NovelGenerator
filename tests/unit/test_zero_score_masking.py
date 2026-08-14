"""回归测试：calculate_weighted_score 不得将合法的 0.0 分数静默提升为 7.0。

历史缺陷：scores.get(dim, 7.0) or 7.0 的 or 子句会将 0.0（合法最低分）
当作 falsy 值，静默替换为 7.0。后果：
1. 情感张力(权重0.30)评 0 分时，综合分被抬高约 2.1 分。
2. 架构遵循度评 0 分时，不触发一票否决，废稿通过质量门。
"""
import pytest

from chapter_quality_analyzer import calculate_weighted_score


def _normal_scores():
    return {
        "情感张力": 8.0,
        "写作质量": 8.0,
        "角色一致性": 8.0,
        "剧情连贯性": 8.0,
        "系统机制": 8.0,
        "设定遵循度": 8.0,
        "架构遵循度": 8.0,
        "字数达标率": 8.0,
    }


def test_zero_on_critical_dimension_triggers_veto():
    scores = _normal_scores()
    scores["架构遵循度"] = 0.0
    result = calculate_weighted_score(scores)
    # 架构遵循度 0 < veto_threshold(6.0) -> return min(0.0, 5.0) = 0.0
    assert result == 0.0, f"veto 未触发，0分被静默提升: {result}"


def test_zero_on_emotional_tension_properly_lowers_score():
    scores = _normal_scores()
    scores["情感张力"] = 0.0
    result = calculate_weighted_score(scores)
    # 0.0 * 0.30 + 8.0 * (0.25+0.25+0.05*4) = 0 + 8*0.70 = 5.6
    assert result == 5.6, f"情感张力0分未正确拉低综合分: {result}"


def test_all_zero_scores_returns_zero():
    scores = {dim: 0.0 for dim in [
        "情感张力", "写作质量", "角色一致性", "剧情连贯性",
        "系统机制", "设定遵循度", "架构遵循度", "字数达标率",
    ]}
    result = calculate_weighted_score(scores)
    assert result == 0.0, f"全零分应返回0: {result}"


def test_normal_scores_unchanged():
    scores = _normal_scores()
    result = calculate_weighted_score(scores)
    # 8.0 * 1.0 = 8.0
    assert result == 8.0, f"正常分不应受影响: {result}"


def test_none_value_falls_back_to_default():
    scores = _normal_scores()
    scores["情感张力"] = None
    result = calculate_weighted_score(scores)
    # None -> default 7.0, 7.0*0.30 + 8*0.70 = 2.1+5.6 = 7.7
    assert result == 7.7, f"None值应回退到默认7.0: {result}"
