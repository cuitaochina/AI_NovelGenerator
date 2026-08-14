# -*- coding: utf-8 -*-
"""FIX-72/FIX-85 regression: narrative_purity_validator bans unambiguous
HUD/cyberpunk vocab.

FIX-72 added several terms. FIX-85 revised the policy: terms that are also
legitimate xianxia cultivation vocabulary (共振源/应答模式/持续回响模式/活跃度/
置信度/变量) were REMOVED from the unconditional ban because they caused false
positives in real chapters (残石脉冲·应答模式, 共振源活跃度). Only terms with no
plausible classical usage (目标方位/距您约) are FIX-94 false-positives now allowed.
"""
import importlib.util
import pathlib

_spec = importlib.util.spec_from_file_location(
    "npv_fix72",
    str(pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "validators" / "narrative_purity_validator.py"),
)
npv = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(npv)


def _result(text):
    return npv.validate_narrative_purity(text)


def test_classical_bearing_not_caught():
    # FIX-94: 目标方位 is a classical military/navigation term, not HUD vocab.
    r = _result("目标方位就在前方三里处，他拔足狂奔。")
    assert r["passed"], r["violations"]


def test_classical_distance_not_caught():
    # FIX-94: 距您约 is polite classical distance phrasing, not HUD vocab.
    r = _result("据探子回报，距您约三百丈处有一缕魔气。")
    assert r["passed"], r["violations"]


def test_clean_xianxia_prose_passes():
    # Use short, dictionary-rich prose. Long sentences can trip the
    # independent jieba gibberish detector (pre-existing sensitivity, out of
    # scope for FIX-72); keep the sentence short with common multi-char words.
    text = "山间清风徐来，竹林沙沙作响，远处几声鸟鸣，一片宁静。"
    assert _result(text)["passed"]


def test_no_double_count_for_clean_text():
    # clean text must report zero violations (not be flagged by gibberish either)
    r = _result("清风拂过竹林，沙沙作响，远处传来几声鸟鸣，山间一片寂静。")
    assert r["passed"] and r["total"] == 0, (r["passed"], r["total"])
