# -*- coding: utf-8 -*-
"""Unit tests for blueprint narrative-beat enforcement.

The guard exists because a draft can drift on the blueprint climax (the
wxhyj ch13 case: the antagonist dismissed the required reversal as wax
residue and all key tokens vanished) and still pass the surface-level
chapter contract. These tests pin the extract / verify / contract behavior.
"""
from __future__ import annotations

from novel_generator.blueprint_beat_guard import (
    Beat,
    build_beat_contract_prompt,
    detect_missing_beats,
    extract_narrative_beats,
    missing_beat_summary,
)

# A minimal blueprint fragment exercising the section-6 + section-4 format
# used by real wxhyj blueprints.
_BP = """\
## 1. 基础元信息
## 4. 伏笔与信息差
本章植入伏笔：古碑拓片边缘残留的“因果逆乱”气息，以及一枚“残缺青铜书签”。
本章回收伏笔：兑现第12章“纸隙藏碑”线索。
## 6. 剧情精要
开场：主角进入灰烬阁。
发展：主角调阅史料，发现古碑拓本存在违和的断层。
高潮：顾砚秋现身，切断主角的“溯源”探查，抛出灵魂拷问。
收尾：主角退让，但在双手合拢瞬间将那一缕“因果逆乱”气息刻入神魂。
系统机制变化：无新增机制。
## 7. 衔接设计
"""


def test_extract_pulls_climax_and_foreshadow_with_tokens():
    beats = {b.label: b for b in extract_narrative_beats(_BP)}
    assert "高潮" in beats
    assert "收尾" in beats
    assert "植入伏笔" in beats
    # the headline anchor must be captured
    assert "因果逆乱" in beats["收尾"].key_tokens
    assert "因果逆乱" in beats["植入伏笔"].key_tokens


def test_extract_drops_beats_without_verifiable_tokens():
    bp = (
        "## 6. 剧情精要\n"
        "高潮：主角和反派打了一架，最后主角赢了。\n"  # no quoted/setting term
        "## 4. 伏笔与信息差\n本章植入伏笔：无特殊伏笔。\n"
    )
    beats = extract_narrative_beats(bp)
    assert beats == []


def test_extract_empty_blueprint_returns_empty():
    assert extract_narrative_beats("") == []
    assert extract_narrative_beats("no sections here") == []


def test_detect_missing_flags_drifted_draft():
    beats = extract_narrative_beats(_BP)
    # draft that dropped the climax entirely (the ch13 failure mode)
    drifted = "顾砚秋说蜡没去干净，碑面根本没有。主角只好离开。"
    missing = detect_missing_beats(drifted, beats)
    labels = {b.label for b in missing}
    assert "收尾" in labels
    assert "植入伏笔" in labels


def test_detect_missing_tolerant_when_one_token_present():
    beats = extract_narrative_beats(_BP)
    # the climax token 溯源 IS present -> climax beat counts as landed
    draft = "主角完成了对史料的溯源，带着青铜书签离开。"
    # 因果逆乱 present? no. But this tests tolerance on the climax beat:
    climax = next(b for b in beats if b.label == "高潮")
    assert detect_missing_beats(draft, [climax]) == []


def test_detect_missing_clean_on_fulfilled_draft():
    beats = extract_narrative_beats(_BP)
    ok = (
        "主角完成了对断层的溯源。"
        "顾砚秋切断探查，但主角在双手合拢瞬间将因果逆乱气息刻入神魂，"
        "并瞥见她手中的残缺青铜书签。"
    )
    assert detect_missing_beats(ok, beats) == []


def test_contract_prompt_nonempty_and_prominent():
    beats = extract_narrative_beats(_BP)
    prompt = build_beat_contract_prompt(beats)
    assert "叙事硬节点" in prompt
    assert "因果逆乱" in prompt
    assert "必须" in prompt


def test_contract_prompt_empty_when_no_beats():
    assert build_beat_contract_prompt([]) == ""


def test_missing_summary_format():
    beats = extract_narrative_beats(_BP)
    drifted = "主角离开，什么都没拿到。"
    s = missing_beat_summary(detect_missing_beats(drifted, beats))
    assert "因果逆乱" in s
    assert "；" in s  # multiple beats joined


def test_real_ch13_blueprint_extracts_yinguo_token():
    """Regression guard: the real wxhyj ch13 blueprint must surface the
    因果逆乱 anchor that the shipped chapter_13.txt dropped."""
    import os
    p = "wxhyj/chapter_blueprints/chapter_13.txt"
    if not os.path.exists(p):
        return  # not in this checkout
    beats = extract_narrative_beats(open(p, encoding="utf-8").read())
    all_tokens = [t for b in beats for t in b.key_tokens]
    assert "因果逆乱" in all_tokens


def test_real_ch13_final_text_flagged_as_missing():
    import os
    bp = "wxhyj/chapter_blueprints/chapter_13.txt"
    ch = "wxhyj/chapters/chapter_13.txt"
    if not (os.path.exists(bp) and os.path.exists(ch)):
        return
    beats = extract_narrative_beats(open(bp, encoding="utf-8").read())
    missing = detect_missing_beats(open(ch, encoding="utf-8").read(), beats)
    labels = {b.label for b in missing}
    # the shipped text dropped the climax payoff -> must be flagged
    assert any("因果逆乱" in b.key_tokens for b in missing)
    assert "收尾" in labels or "植入伏笔" in labels
