# -*- coding: utf-8 -*-
"""FIX 94/95: diegetic system panels expressed through classical vocabulary
are legitimate xianxia system-novel narrative, not HUD contamination."""
import sys
sys.path.insert(0, ".")

from novel_generator.validators.narrative_purity_validator import (
    validate_narrative_purity,
)
from novel_generator.quality_loop_controller import detect_modern_vocabulary


def _result(text):
    return validate_narrative_purity(text)


def test_ch10_diegetic_panel_passes():
    """The actual panel from chapter 10 must pass purity."""
    panel = (
        "残石在胸腔深处跳。\n"
        "眼前浮现出半透明的幽蓝字符——\n"
        "天书残石·脉冲态\n"
        "感应等级：三阶（共振源锁定中）\n"
        "当前状态：持续脉冲·应答模式\n"
        "目标方位：西北偏北·距您约四百二十丈\n"
        "共振源特征：与废市残页同源·年代待确认\n"
        "警告：共振源活跃度持续上升·建议尽快接触\n"
        "秦昭野盯着那几行字看了两息。"
    )
    r = _result(panel)
    assert r["passed"], f"Expected pass, got: {r['violations']}"


def test_modern_game_ui_still_caught():
    """Truly modern game-UI terms must still be flagged."""
    r = _result("生命值百分之十一，进度条加载中，数据流传输。")
    assert not r["passed"], "Modern game-UI terms should be caught"


def test_classical_bearing_in_detector():
    """detect_modern_vocabulary must not flag classical bearing/distance."""
    v = detect_modern_vocabulary("目标方位：西北偏北·距您约四百二十丈")
    assert "目标方位" not in v
    assert "距您约" not in v


def test_modern_percent_still_in_detector():
    """detect_modern_vocabulary must still catch modern game terms."""
    v = detect_modern_vocabulary("生命值百分比加载中进度条")
    assert len(v) > 0, "Modern game terms should be detected"


def test_critic_prompt_allows_system_panels():
    """The critic prompt must allow classical-unit system descriptions."""
    from novel_generator.critique_agent import PoisonousReaderAgent
    prompt = PoisonousReaderAgent.CRITIC_PROMPT
    assert "一旦在旁白中发现违规词，直接【拒收】" not in prompt
    assert "古典单位" in prompt or "丈" in prompt
