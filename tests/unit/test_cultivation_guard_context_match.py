# -*- coding: utf-8 -*-
"""R37 contract test: CultivationStateGuard must not cross-context match realms.

Two cases:
1. (regression) realm name appearing only in plot/prop prose must NOT be
   treated as the protagonist's cultivation level -> no false hard-gate block.
2. (positive) realm name on a clearly-labeled cultivation line MUST still be
   detected so real jumps are caught.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from novel_generator.validators.cultivation_state_guard import (
    CultivationStateGuard,
)


def _realm_list() -> list[str]:
    return ["引炁", "锻骨", "开府", "结丹", "化婴", "观天", "合道", "归真", "执笔"]


def _make_guard(tmp_path: Path, prev_state_text: str, realms: list[str]) -> CultivationStateGuard:
    ledger = tmp_path / "story_ledger" / "chapters"
    ledger.mkdir(parents=True, exist_ok=True)
    (ledger / "chapter_000095.json").write_text(
        json.dumps({"character_state_text": prev_state_text}, ensure_ascii=False),
        encoding="utf-8",
    )
    g = CultivationStateGuard(novel_path=str(tmp_path))
    g._levels = list(realms)
    import re
    g._levels_re = re.compile("|".join(re.escape(lvl) for lvl in reversed(g._levels)))
    return g


def test_realm_in_plot_prose_not_treated_as_level(tmp_path):
    """Case 1: 执笔 appears only as 执笔令/执笔席位 (plot term), never as a
    declared cultivation level -> no regression error."""
    prev_state = (
        "├──物品\n"
        "│   └──石板(核心情报)：记录其出生起便被观测及“执笔令”的线索\n"
        "├──事件\n"
        "│   └──获取禁录档案：得知自己是“执笔席位”的备选目标\n"
        "└──神秘女子：下达了关于“执笔席位”的指令\n"
    )
    g = _make_guard(tmp_path, prev_state, _realm_list())
    # current chapter text has protagonist at 引炁 (level 0)
    chapter = "命轨节点比对：引炁废脉突破。秦昭野以图腾术贯通，引炁成功。"
    errors = g.validate(chapter, chapter_num=96)
    assert errors == [], f"cross-context realm match produced false positive: {errors}"
    # And the prior-level extraction returns nothing (no reliable signal).
    assert g._get_previous_levels(96) == {}


def test_realm_on_labeled_line_still_detected(tmp_path):
    """Case 2: a realm on a clearly-labeled cultivation line MUST still be
    detected so genuine jumps are caught."""
    prev_state = "├──境界: 结丹（中期）\n"
    g = _make_guard(tmp_path, prev_state, _realm_list())
    # protagonist regresses from 结丹 (idx 3) to 引炁 (idx 0) with no regression marker
    chapter = "他如今回到了引炁，重新吐纳。"
    errors = g.validate(chapter, chapter_num=96)
    assert any("倒退" in e for e in errors), f"real regression not detected: {errors}"
    assert g._get_previous_levels(96) == {"结丹": 3}
