# -*- coding: utf-8 -*-
"""FIX-RPG-PANEL-3: Regression test for ch28-style panel block removal.

Root cause this guards against:
  _sanitize_external_track_terms has a line-prefix sweep that catches
  ch25-style standalone panel lines (经验值+30, 鉴史系统·X). It cannot
  enumerate every label inside ch28's panel grammar: the LLM
  hallucinated a full 残石禁统 system with ~50 distinct module and
  data labels (溯源模组自动激活, 检测到宿主记忆断损, 断损等级：不可逆,
  匹配度：97.3%, 躯壳耐久度：↓19%, 符契术·补阙定墨印（第一道）,
  食文山魈·塌缩完成, ...). On ch28's final content the line-prefix
  sweep left 51/70 validator violations intact. ch28 was finalized
  at 7.22 with 17 "叮——" sound effects, 10 percentage values, and
  dozens of 残石禁统 module/data rows -- exactly the 蒙混过关 failure
  the user is rejecting.

The fix:
  _strip_rpg_panel_blocks detects panel BLOCKS structurally (sound
  effects / system-module headers / spell-cast bars) and removes
  every subsequent line until prose resumes. Verified: ch28 final
  (70 validator violations -> 0), ch1-27 (zero false-positive
  removals).
"""
from novel_generator.quality_loop_controller import QualityLoopController
from novel_generator.validators.narrative_purity_validator import (
    validate_narrative_purity,
)


CH28_PANEL_BLOCK = (
    "第28章 史脊生苔·断层之影\n\n"
    "秦昭野靠在砖墙上，胸腔里的残石冷漠地搏动。\n\n"
    "识海深处，残石表面忽然浮起一行极淡的刻文。\n\n"
    "叮——\n\n"
    "残石禁统·溯源模组自动激活\n"
    "检测到宿主记忆断损：1处（人物关联·玉牌赠予者）\n"
    "断损等级：不可逆\n"
    "渊源扫描……失败。目标已被从因果脉络中完整剜除。\n"
    "建议：无\n"
    "系统提示：该断损非物理性遗忘，系外力裁切。\n\n"
    "刻文在识海中停留两息，黯淡下去。\n\n"
    "秦昭野咬住后槽牙，把那行刻文咽回肚子里。\n"
)


def test_strip_removes_ch28_panel_block() -> None:
    cleaned, count = QualityLoopController._strip_rpg_panel_blocks(CH28_PANEL_BLOCK)
    assert count > 0
    assert "叮——" not in cleaned
    assert "残石禁统·溯源模组自动激活" not in cleaned
    assert "检测到宿主记忆断损" not in cleaned
    assert "断损等级：不可逆" not in cleaned
    assert "系统提示：" not in cleaned


def test_strip_preserves_surrounding_prose() -> None:
    cleaned, _ = QualityLoopController._strip_rpg_panel_blocks(CH28_PANEL_BLOCK)
    assert "秦昭野靠在砖墙上" in cleaned
    assert "识海深处，残石表面忽然浮起一行极淡的刻文" in cleaned
    assert "刻文在识海中停留两息" in cleaned
    assert "秦昭野咬住后槽牙" in cleaned


def test_strip_no_false_positives_on_clean_prose() -> None:
    clean_prose = (
        "第1章 重生边荒\n\n"
        "他睁开眼，发现自己回到了少年时代。\n\n"
        "胸腔里的残石还在按三息一跳的节律搏动，冷漠、精确。\n\n"
        "那是他的命脉，也是他重生最大的秘密。\n"
    )
    cleaned, count = QualityLoopController._strip_rpg_panel_blocks(clean_prose)
    assert count == 0
    assert cleaned == clean_prose


def test_strip_handles_empty_content() -> None:
    cleaned, count = QualityLoopController._strip_rpg_panel_blocks("")
    assert count == 0
    assert cleaned == ""


def test_strip_removes_percentage_panel_rows() -> None:
    content = (
        "他咬牙催动精血。\n\n"
        "叮——\n\n"
        "符契术·补阙定墨印（第一道）\n"
        "本命精血催动中……\n"
        "躯壳耐久度：↓19%\n"
        "气血存量：47%\n\n"
        "他咳出一口黑血，但眼里闪过狠色。\n"
    )
    cleaned, count = QualityLoopController._strip_rpg_panel_blocks(content)
    assert count > 0
    assert "符契术·补阙定墨印（第一道）" not in cleaned
    assert "本命精血催动中" not in cleaned
    assert "躯壳耐久度：↓19%" not in cleaned
    assert "气血存量：47%" not in cleaned
    assert "他咬牙催动精血" in cleaned
    assert "他咳出一口黑血" in cleaned


def test_sanitize_pipeline_clears_ch28_panel_signature() -> None:
    cleaned, count = QualityLoopController._sanitize_external_track_terms(CH28_PANEL_BLOCK)
    assert count > 0
    result = validate_narrative_purity(cleaned)
    assert result["passed"], (
        f"validator should pass, got {result['total']} violations: "
        f"{result['violations'][:5]}"
    )


def test_strip_handles_consecutive_panel_blocks() -> None:
    content = (
        "残石震动。\n\n"
        "叮——\n\n"
        "残石禁统·环境感知\n"
        "威胁评估：未知\n\n"
        "叮——\n\n"
        "残石禁统·气脉共鸣\n"
        "感应到异源气脉：同根同源\n\n"
        "他皱起眉。\n"
    )
    cleaned, count = QualityLoopController._strip_rpg_panel_blocks(content)
    assert count > 0
    assert "残石禁统·环境感知" not in cleaned
    assert "残石禁统·气脉共鸣" not in cleaned
    assert "威胁评估：未知" not in cleaned
    assert "感应到异源气脉" not in cleaned
    assert "残石震动" in cleaned
    assert "他皱起眉" in cleaned
    assert "叮——" not in cleaned
    assert "残石禁统" not in cleaned
