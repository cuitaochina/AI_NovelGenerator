# -*- coding: utf-8 -*-
"""FIX-73 regression: gibberish detector must not flag legit literary Chinese.

Before FIX-73, _detect_gibberish_entropy flagged thousands of normal
descriptive Chinese windows as gibberish (window=12, unique>=11, no-common),
flooding the quality loop with bogus rewrite feedback. FIX-73 makes the
fallback extremely conservative and relies on jieba (dictionary) as the
primary path. These tests guard against the false-positive regression.
"""
import importlib.util
import pathlib

_spec = importlib.util.spec_from_file_location(
    "npv_fix73",
    str(pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "validators" / "narrative_purity_validator.py"),
)
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)


def _result(text):
    return npv.validate_narrative_purity(text)


def test_descriptive_prose_not_flagged_gibberish():
    # Previously triggered false "乱码文本" violations.
    text = "竹林沙沙作响，远处几声鸟鸣，山间一片寂静，清风徐来。"
    r = _result(text)
    gib = [v for v in r["violations"] if v.startswith("乱码文本")]
    assert gib == [], f"false gibberish flag: {gib}"


def test_literary_unique_chars_not_flagged():
    # All-unique literary Chinese (潮汐起落盈亏消涨) is NOT gibberish.
    text = "潮汐起落盈亏消涨，日月轮转光阴荏苒，山川更迭沧海桑田。"
    r = _result(text)
    gib = [v for v in r["violations"] if v.startswith("乱码文本")]
    assert gib == [], f"false gibberish flag: {gib}"


def test_normal_xianxia_paragraph_passes():
    text = (
        "苏离盘膝而坐，灵力如涓流般在经脉中游走，丹田内真元缓缓凝聚。"
        "窗外月色清冷，他吐出一口浊气，睁开双眼，眸中精光一闪而逝。"
    )
    r = _result(text)
    assert r["passed"], r["violations"]


def test_action_description_not_flagged():
    text = "他一脚踢翻火盆，火星四溅，顺手抄起桌上的长刀，刀光如匹练。"
    r = _result(text)
    gib = [v for v in r["violations"] if v.startswith("乱码文本")]
    assert gib == [], f"false gibberish flag: {gib}"


def test_whole_file_mojibake_still_caught():
    # Long mojibake run (UTF-8 decoded as GBK) must still be flagged.
    mojibake = "鍙欎簨绾噣搴﹂獢璇佸櫒妫€鏈硷紝姝ｅ垯鍖栧涓婄煡杩濈鏃躲" * 4
    r = _result(mojibake)
    gib = [v for v in r["violations"] if v.startswith("乱码文本")]
    assert gib, "whole-file mojibake not caught"
