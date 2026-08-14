# -*- coding: utf-8 -*-
"""Unit tests for the chapter-local foreshadowing lock view."""
import os

import pytest

from novel_generator.architecture_runtime_slice import (
    build_foreshadowing_lock_view,
    extract_foreshadowing_section,
    parse_foreshadowing_items,
)

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ARCH_PATH = os.path.join(REPO_ROOT, "tmp_sandbox_ch96", "Novel_architecture.txt")

MINI_ARCH = """# test

## 0. 总纲
test world.

## 88. 全书伏笔回收总表

### 88.1 S级伏笔（全书主线）

| 编号 | 伏笔 | Setup章 | Echo章 | Resolve章 | 状态 | 验收标准 |
|---|---|---|---|---|---|---|
| S01 | 前世死于古碑异变 | 1-3 | 100-110 | 200-210 | 文本落地 | 终审证据链 |

### 88.2 A级伏笔（阶段主钩）

| 编号 | 伏笔 | Setup章 | Echo章 | Resolve章 | 状态 |
|---|---|---|---|---|---|
| A01 | 学宫档案被篡改 | 50-60 | 150-160 | 300-310 | 文本落地 |

### 88.3 B级伏笔（卷级钩）

| 编号 | 伏笔 | Setup章 | Resolve章 | 状态 |
|---|---|---|---|---|
| B01 | 黑港商会暗链 | 80-90 | 400-410 | 文本落地 |

## 89. 其他
"""


def test_parse_extracts_setup_echo_resolve():
    section88 = extract_foreshadowing_section(MINI_ARCH)
    items = {it["id"]: it for it in parse_foreshadowing_items(section88)}
    assert items["S01"]["setup"] == (1, 3)
    assert items["S01"]["echo"] == (100, 110)
    assert items["S01"]["resolve"] == (200, 210)
    # B-tier has no echo column: ranges are setup then resolve
    assert items["B01"]["setup"] == (80, 90)
    assert items["B01"]["resolve"] == (400, 410)
    assert items["B01"]["echo"] is None


def test_before_setup_is_locked_expose():
    out = build_foreshadowing_lock_view(MINI_ARCH, 10, 10)
    # A01 setup starts at 50, so at ch10 it must be locked
    assert "A01" in out and "禁止暴露" in out
    # S01 setup is 1-3, ch10 is past setup but before resolve 200 -> deepen only
    assert "S01" in out and "禁解可回响" in out


def test_inside_setup_is_plant_only():
    out = build_foreshadowing_lock_view(MINI_ARCH, 55, 55)
    assert "A01" in out and "仅可埋设" in out


def test_inside_resolve_window_is_dropped():
    out = build_foreshadowing_lock_view(MINI_ARCH, 205, 205)
    assert "S01" not in out


def test_far_future_items_are_collapsed():
    rows = "\n".join(
        f"| B{n:02d} | 远期伏笔{n} | {900 + n * 10}-{900 + n * 10 + 5} | {3000 + n}-{3000 + n + 5} | 文本落地 |"
        for n in range(2, 22)
    )
    arch = (
        "## 0. 总纲\ntest\n\n## 88. 伏笔\n\n"
        "### 88.1 S级伏笔（全书主线）\n\n"
        "| 编号 | 伏笔 | Setup章 | Echo章 | Resolve章 | 状态 |\n|---|---|---|---|---|---|\n"
        "| S01 | 主线 | 1-3 | 100-110 | 3800-3810 | 文本落地 |\n\n"
        "### 88.3 B级伏笔（卷级钩）\n\n"
        "| 编号 | 伏笔 | Setup章 | Resolve章 | 状态 |\n|---|---|---|---|---|\n"
        + rows
        + "\n\n## 89. end\n"
    )
    out = build_foreshadowing_lock_view(arch, 94, 94)
    assert "其余远期伏笔" in out
    assert "S01" in out


def test_truncation_closes_cleanly():
    arch = "## 0. x\n\n## 88. 伏笔\n\n### 88.1 S级\n\n| 编号 | 伏笔 | Setup章 | Resolve章 | 状态 |\n|---|---|---|---|---|\n"
    arch += "\n".join(
        f"| S{i:02d} | 伏笔伏笔伏笔伏笔伏笔伏笔伏笔{i} | {i}-{i + 1} | 3900-{3900 + i} | 文本落地 |"
        for i in range(1, 40)
    )
    arch += "\n\n## 89. end\n"
    out = build_foreshadowing_lock_view(arch, 1, 1, max_chars=400)
    assert len(out) <= 400
    assert out.endswith(
        "硬规则：每条伏笔须满足“当前章≥对应窗口起点”才允许进入对应阶段；"
        "禁止用全名、直接答案、完整机制或上帝视角提前兑现；线索须残缺、被篡改或被抹去。"
    )


def test_no_section_88_returns_empty():
    assert build_foreshadowing_lock_view("## 0. no foreshadowing here", 94, 94) == ""


@pytest.mark.skipif(not os.path.exists(ARCH_PATH), reason="sandbox architecture absent")
def test_real_architecture_flags_known_premature_reveals_at_ch94():
    arch = open(ARCH_PATH, encoding="utf-8", errors="replace").read()
    out = build_foreshadowing_lock_view(arch, 94, 94)
    # These three are exactly what the consistency reviewer flagged as透支 at ch93-95
    assert "S02" in out  # 执笔席位
    assert "S03" in out  # 商青阙身份
    assert "A01" in out  # 学宫档案
    assert out.count("禁止暴露") >= 3
    assert len(out) <= 1600
