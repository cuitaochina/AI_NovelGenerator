# -*- coding: utf-8 -*-
"""FIX-128: Tests for the structural monologue-stem repetition detector.

The existing 2-gram detector catches token repetition but the LLM swaps
tokens (他没有 -> 他不) without fixing the structural pattern of consecutive
paragraphs opening with internal monologue. This detector measures the real
structural problem so rewrite guidance is structural, not token-level.
"""
from __future__ import annotations

from novel_generator.quality_loop_controller import detect_monologue_stem_repetition


def _pad(content: str, target_chars: int = 600) -> str:
    """Pad content with neutral prose to exceed the detector's 500-char guard.
    Real chapters are 3000+ chars; tests need padding to exercise the detector."""
    filler = "窗外月色清冷，远处传来几声犬吠，夜风穿过巷弄带走一天的燥热。"
    while len(content) < target_chars:
        content += "\n\n" + filler
    return content



def test_detector_flags_repeated_monologue_stems() -> None:
    """A chapter with 他没有 opening 6 paragraphs must be flagged."""
    content = (
        "他没有去管这些伤口，脊背抵着冰冷的土墙，右臂夹板内的碎骨隐隐作痛。\n\n"
        "他继续往前走，脚下的石板湿滑，空气中弥漫着陈年积灰的味道。\n\n"
        "他没有回头，身后是分档阁的方向，残石在胸腔深处一下一下地跳。\n\n"
        "风从矿场方向吹来，把油灯的火苗压成一线，光影在墙上摇晃。\n\n"
        "他没有说话，只是盯着眼前那半透明的幽蓝字符，字迹忽明忽暗。\n\n"
        "残石在胸腔跳动，那种跳法不像寻常的心跳，有方向，有节奏。\n\n"
        "他没有选择，岁影正在吞噬那些档案，每过一息，就有因果从天地间消失。\n\n"
        "顾砚秋走近了，两人之间的距离从三尺变成了两尺，灯光从侧面照在她脸上。\n\n"
        "他知道自己在赌，赌注是那本被岁影吞噬的册页里承载的东西。\n\n"
        "他没有退路，顾砚秋的手已经伸出，指尖几乎要碰到他的袖口。"
    )
    result = detect_monologue_stem_repetition(_pad(content))
    assert result, "repeated monologue stems not detected"
    assert result.get("他没有", 0) >= 5, f"他没有 count = {result.get('他没有')}"
    assert result.get("_total_opens", 0) >= 6


def test_detector_returns_empty_for_varied_prose() -> None:
    """A chapter with varied sentence openings must not be flagged."""
    content = (
        "刀光闪过，他侧身避开。\n\n"
        "空气中弥漫着血腥味。\n\n"
        "顾砚秋冷笑一声。\n\n"
        "残石在胸腔深处跳动。\n\n"
        "矿场方向传来沉闷的轰鸣。\n\n"
        "秦昭野握紧了拳头。\n\n"
        "他需要做出选择。\n\n"
        "风停了。\n\n"
        "远处的灯火摇曳。\n\n"
        "这一刻，他明白了什么。"
    )
    result = detect_monologue_stem_repetition(_pad(content))
    assert result == {}, f"varied prose incorrectly flagged: {result}"


def test_detector_returns_empty_for_short_content() -> None:
    """Content under 500 chars or 4 paragraphs must not be flagged."""
    short = "他没有去。\n\n他没有回。\n\n他没有说。"
    result = detect_monologue_stem_repetition(short)
    assert result == {}


def test_detector_counts_consecutive_runs() -> None:
    """Two adjacent paragraphs with the same stem must increment _consecutive_runs."""
    content = (
        "他没有动，只是盯着窗外那盏将熄的油灯。\n\n"
        "他没有说话，沉默在两人之间蔓延开来，压得空气都变得沉重。\n\n"  # consecutive run
        "风停了，整个矿场陷入一种不自然的寂静，连虫鸣都消失了。\n\n"
        "他知道结果，但那个结果让他不愿开口，只是把拳头握得更紧。\n\n"
        "他没有选择，岁影已经吞掉了大半档案，每过一息就有更多因果消失。\n\n"
        "他没有退路，顾砚秋的手已经伸出，身后是石墙，退无可退。\n\n"  # consecutive run
        "残石在胸腔深处跳动，那种跳法有方向，指向西北。"
    )
    result = detect_monologue_stem_repetition(_pad(content))
    assert result, "repetition not detected"
    assert result.get("_consecutive_runs", 0) >= 2, (
        f"consecutive runs = {result.get('_consecutive_runs')}"
    )


def test_detector_catches_she_pronoun_stems() -> None:
    """Female-pronoun monologue stems (她没有/她知道) must also be caught."""
    content = (
        "她没有回答，只是把目光投向窗外，那里的天色已经完全暗了下来。\n\n"
        "她知道答案，但那个答案说出来会让所有人都难堪，包括她自己。\n\n"
        "她没有退缩，脚步反而往前迈了半步，与他对峙的姿势没有丝毫松动。\n\n"
        "她不想解释，解释在这时候毫无意义，对方要的也不是解释。\n\n"
        "她没有动，手指扣在案卷的边缘，指节因为用力而发白。\n\n"
        "她清楚后果，但比起后果，她更在意的是那份被截留的残页。\n\n"
        "她没有说话，沉默在这间堆满卷宗的屋子里蔓延开来，压得人喘不过气。"
    )
    result = detect_monologue_stem_repetition(_pad(content))
    assert result, "female-pronoun stems not detected"
    assert result.get("_total_opens", 0) >= 6


def test_detector_threshold_not_triggered_below_3() -> None:
    """A stem opening only 2 paragraphs must not trigger (threshold is 3)."""
    content = (
        "他没有动。\n\n"
        "他没有说话。\n\n"  # only 2 occurrences of 他没有
        "风停了。\n\n"
        "残石跳动。\n\n"
        "灯火摇曳。\n\n"
        "夜深了。"
    )
    result = detect_monologue_stem_repetition(_pad(content))
    # 他没有 appears 2x (< 3 threshold), total_opens = 2 (< 6 threshold)
    assert result == {}, f"below-threshold repetition incorrectly flagged: {result}"
