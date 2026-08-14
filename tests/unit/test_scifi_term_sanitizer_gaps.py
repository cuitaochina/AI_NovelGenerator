"""Regression tests for the expanded sci-fi vocabulary sanitizer (FIX-121).

The critic rejected chapters across the whole batch for immersion-breaking
sci-fi/medical/game-UI vocabulary. A systematic extraction of every critic
improvement_demand found 21 terms the critic explicitly demanded replaced
that the sanitizer did NOT cover. Each replacement below uses the classical
term the critic itself endorsed in its improvement_demand.
"""
from __future__ import annotations

import pytest

from novel_generator.quality_loop_controller import QualityLoopController


def _sanitize(content):
    return QualityLoopController._sanitize_external_track_terms(content)


# Each entry: (offending term, must-be-absent-after). The classical replacement
# is whatever the sanitizer chooses (sourced from the critic's own demands); the
# test only asserts the offending term is gone and the output is still readable.
CRITIC_FLAGGED_GAPS = [
    "信号",
    "界面",
    # 判定 removed: bare 判定 is legitimate literary vocabulary (349x in
    # canonical directory); the critic only flagged the panel-context compound
    # 来源判定 (ch5), never bare 判定. Replacing bare 判定 corrupts prose.
    "化学残留",
    "修复度",
    "增幅",
    "阈值",
    "附着机制",
    "排列密码",
    "感知精度",
    "光学特征",
    "骨骼密度",
    "地质勘录",
    "软组织",
    "核心驱动",
    "频率递增",
    "八成以上",
    "滴——",
    "材质探查中",
    "目标坐标",
    "系统修炼",
    # FIX-123: 38 more critic-flagged terms (systematic sweep of all 201
    # critic improvement_demands ch1-24, each frequency-verified <=30 in canon).
    "时间轴",
    "空间轴",
    "大脑检索",
    "混纺",
    "碳化纹路",
    "当前帧",
    "拼图法",
    "文献库",
    "共振频率",
    "消耗速率",
    "核心爆发力",
    "信息屏障",
    "光点辐射",
    "同频激发",
    "选择性清除",
    "远程操控",
    "声带黏膜",
    "声波",
    "能量值",
    "环境观测",
    "信息样本",
    "载入",
    "心率",
    "机器计算",
    "代价收益风险概率",
    "吸气几拍",
    "呼吸几拍",
    "计算路径",
    "痛阈",
    "丈量方位",
    "推算喷射角度",
    "载体状态",
    "外科手术式的抹除",
    "秩序膜",
    "掩埋残余体温",
    "系统性的抹除",
]


@pytest.mark.parametrize("term", CRITIC_FLAGGED_GAPS)
def test_critic_flagged_term_is_sanitized(term):
    content = f"旁白中出现了{term}这种出戏的词汇。"
    cleaned, n = _sanitize(content)
    assert n >= 1, f"term {term!r} must be sanitized (got 0 replacements)"
    assert term not in cleaned, f"term {term!r} still present after sanitize"


def test_replacements_keep_prose_readable():
    """No replacement may delete content or leave a gap — output length must
    stay close to input (classical term substituted in)."""
    content = "残石脉冲的温热中，共振源锁定，置信度中等，软组织深处的断骨。"
    cleaned, n = _sanitize(content)
    assert n >= 4
    # output must be readable prose, not truncated
    assert len(cleaned) >= len(content) - 4


def test_legitimate_classical_cultivation_terms_preserved():
    """The sanitizer must not rewrite genuine classical vocabulary that the
    architecture uses (灵韵/气机/经脉/识海/周天)."""
    content = "灵韵流转气机牵引，经脉识海周天搬运，气血生生不息。"
    cleaned, n = _sanitize(content)
    for term in ["灵韵", "气机", "经脉", "识海", "周天", "气血"]:
        assert term in cleaned, f"classical term {term!r} must survive sanitize"