# -*- coding: utf-8 -*-
"""Unit tests for the chapter-local fate-alteration cadence view."""
import os

from novel_generator.architecture_runtime_slice import (
    build_fate_alteration_cadence_view,
    extract_section_136,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARCH_PATH = os.path.join(REPO_ROOT, "tmp_sandbox_ch96", "Novel_architecture.txt")


def test_emits_cooling_rules_by_chapter_difference():
    out = build_fate_alteration_cadence_view("## 136. x\n\n### 136.3 x\n", 94, 94)
    assert "小改命≥8章" in out
    assert "中改命≥15章" in out
    assert "大改命≥30章" in out
    assert "章号差" in out


def test_forbids_game_cd_language():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94)
    assert "游戏数值表述" in out
    assert "世界内化表达" in out


def test_requires_cost_realization_and_no_free_wins():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94)
    assert "代价兑现" in out
    assert "无代价翻盘" in out


def test_directs_to_prior_brief_for_last_event():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94)
    assert "前文定稿摘要" in out
    assert "最近一次改命" in out


def test_volume_budget_rule_present():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94)
    assert "结论改命≤1次" in out
    assert "止损改命≤2次" in out


def test_qian_chang_static_chapter_rule_present():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94)
    assert "静场余波章" in out
    assert "代价回响" in out


def test_no_section_136_returns_empty():
    assert build_fate_alteration_cadence_view("## 0. nothing here", 94, 94) == ""


def test_extract_section_136_grabs_full_patch():
    arch = "## 135. old\n\n### 135.1 a\n\n## 136. v2.9\n\n### 136.2 core rules\n\n## 137. next\n"
    s = extract_section_136(arch)
    assert "## 136." in s and "### 136.2" in s
    assert "135" not in s and "137" not in s


def test_respects_max_chars_budget():
    out = build_fate_alteration_cadence_view("## 136. x\n", 94, 94, max_chars=200)
    assert len(out) <= 200


def test_current_chapter_reflected_in_directive():
    out = build_fate_alteration_cadence_view("## 136. x\n", 250, 255)
    assert "250-255" in out


def test_real_architecture_produces_usable_view():
    if not os.path.exists(ARCH_PATH):
        import pytest

        pytest.skip("sandbox architecture absent")
    arch = open(ARCH_PATH, encoding="utf-8", errors="replace").read()
    out = build_fate_alteration_cadence_view(arch, 94, 94)
    # The view must carry the exact cooling distances and the framing rule
    # that the consistency reviewer flagged as missing at ch93-95.
    assert "小改命≥8章" in out and "中改命≥15章" in out and "大改命≥30章" in out
    assert "游戏数值表述" in out
    assert 200 <= len(out) <= 1300
