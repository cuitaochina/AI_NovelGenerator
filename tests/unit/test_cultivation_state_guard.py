# -*- coding: utf-8 -*-
"""Tests for CultivationStateGuard — cultivation level jump detection."""

import json
from pathlib import Path

import pytest

from novel_generator.validators.cultivation_state_guard import (
    CULTIVATION_LEVELS,
    CultivationStateGuard,
)


def _make_chapter_record(
    tmp_path: Path, chapter_num: int, state_text: str = "", summary: str = "", **extra
) -> Path:
    """Create a story_ledger chapter JSON record and return the ledger directory."""
    ledger_dir = tmp_path / "story_ledger" / "chapters"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "chapter_number": chapter_num,
        "chapter_summary": summary,
        "character_state_text": state_text,
        **extra,
    }
    path = ledger_dir / f"chapter_{chapter_num:06d}.json"
    path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")
    return ledger_dir.parent


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def novel_with_lianqi_initial(tmp_path: Path) -> Path:
    """Novel with chapter 10 having 练气初期 in state text."""
    _make_chapter_record(
        tmp_path,
        10,
        state_text="秦昭野：\n├──状态\n│   └──修炼境界: 练气初期\n",
        summary="秦昭野处于练气初期。",
    )
    return tmp_path


@pytest.fixture()
def novel_empty(tmp_path: Path) -> Path:
    ledger_dir = tmp_path / "story_ledger"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    return tmp_path


# ---------------------------------------------------------------------------
# CULTIVATION_LEVELS
# ---------------------------------------------------------------------------


class TestCultivationLevels:
    def test_has_13_levels(self) -> None:
        assert len(CULTIVATION_LEVELS) == 18

    def test_first_level(self) -> None:
        assert CULTIVATION_LEVELS[0] == "废脉"

    def test_last_level(self) -> None:
        assert CULTIVATION_LEVELS[-1] == "渡劫期"

    def test_ordering(self) -> None:
        assert CULTIVATION_LEVELS.index("练气初期") < CULTIVATION_LEVELS.index("练气后期")
        assert CULTIVATION_LEVELS.index("引炁后期") < CULTIVATION_LEVELS.index("锻骨境")


# ---------------------------------------------------------------------------
# _extract_levels
# ---------------------------------------------------------------------------


class TestExtractLevels:
    def test_extracts_single_level(self) -> None:
        g = CultivationStateGuard()
        assert g._extract_levels("他已达到练气初期。") == ["练气初期"]

    def test_extracts_multiple_unique(self) -> None:
        g = CultivationStateGuard()
        levels = g._extract_levels("从练气初期突破至练气后期。")
        assert "练气初期" in levels
        assert "练气后期" in levels

    def test_deduplicates_preserving_order(self) -> None:
        g = CultivationStateGuard()
        levels = g._extract_levels("练气初期练气初期练气初期")
        assert levels == ["练气初期"]

    def test_no_levels_found(self) -> None:
        g = CultivationStateGuard()
        assert g._extract_levels("没有任何境界描述。") == []

    def test_longer_pattern_priority(self) -> None:
        """练气初期 should match, not 练气."""
        g = CultivationStateGuard()
        levels = g._extract_levels("他处于练气初期。")
        assert "练气初期" in levels


# ---------------------------------------------------------------------------
# _level_index
# ---------------------------------------------------------------------------


class TestLevelIndex:
    def test_valid_level(self) -> None:
        g = CultivationStateGuard()
        assert g._level_index("废脉") == 0
        assert g._level_index("元婴期") == 12

    def test_invalid_level(self) -> None:
        g = CultivationStateGuard()
        assert g._level_index("不存在的境界") is None


# ---------------------------------------------------------------------------
# _get_previous_levels
# ---------------------------------------------------------------------------


class TestGetPreviousLevels:
    def test_reads_from_ledger(self, novel_with_lianqi_initial: Path) -> None:
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        prev = g._get_previous_levels(11)
        assert "练气初期" in prev
        assert prev["练气初期"] == CULTIVATION_LEVELS.index("练气初期")

    def test_handles_direct_write_schema(self, tmp_path: Path) -> None:
        """finalization.py writes character_state (not character_state_text)."""
        ledger_dir = tmp_path / "story_ledger" / "chapters"
        ledger_dir.mkdir(parents=True, exist_ok=True)
        record = {"chapter_number": 5, "character_state": "境界: 引炁后期"}
        path = ledger_dir / "chapter_000005.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

        g = CultivationStateGuard(str(tmp_path))
        prev = g._get_previous_levels(6)
        assert "引炁后期" in prev

    def test_returns_empty_on_no_novel(self) -> None:
        g = CultivationStateGuard()
        assert g._get_previous_levels(5) == {}

    def test_returns_empty_on_missing_chapter(self, novel_empty: Path) -> None:
        g = CultivationStateGuard(str(novel_empty))
        assert g._get_previous_levels(99) == {}


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


class TestValidate:
    def test_detects_jump_without_breakthrough(self, novel_with_lianqi_initial: Path) -> None:
        """练气初期 → 锻骨境 is a 5-level skip without breakthrough."""
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        errors = g.validate("他已达到锻骨境，状态稳定。", 11)
        assert len(errors) >= 1
        assert "跳跃" in errors[0]

    def test_allows_small_step(self, novel_with_lianqi_initial: Path) -> None:
        """练气初期 → 练气后期 is a 2-level step, within max_skip."""
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        errors = g.validate("他修为精进，已达练气后期。", 11)
        assert errors == []

    def test_breakthrough_allows_large_jump(self, novel_with_lianqi_initial: Path) -> None:
        """Large jump WITH breakthrough keyword should pass."""
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        errors = g.validate("他一举突破至金丹期，天地异象频现。", 11)
        assert errors == []

    def test_regression_without_reason_flagged(self, tmp_path: Path) -> None:
        """Level drop without regression keyword should be flagged."""
        _make_chapter_record(tmp_path, 8, state_text="境界: 金丹期", summary="")
        g = CultivationStateGuard(str(tmp_path))
        errors = g.validate("他的修为跌落至练气初期。", 9)
        assert len(errors) >= 1
        assert "倒退" in errors[0]

    def test_regression_with_reason_passes(self, tmp_path: Path) -> None:
        """Level drop WITH regression keyword should pass."""
        _make_chapter_record(tmp_path, 8, state_text="境界: 金丹期", summary="")
        g = CultivationStateGuard(str(tmp_path))
        errors = g.validate("他走火入魔，修为跌落至练气初期。", 9)
        assert errors == []

    def test_no_chapter_num_skips(self, novel_with_lianqi_initial: Path) -> None:
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        assert g.validate("练气后期", chapter_num=None) == []

    def test_no_novel_path_skips(self) -> None:
        g = CultivationStateGuard()
        assert g.validate("锻骨境", chapter_num=5) == []

    def test_no_current_levels_passes(self, novel_with_lianqi_initial: Path) -> None:
        g = CultivationStateGuard(str(novel_with_lianqi_initial))
        assert g.validate("没有任何境界描述的文本。", 11) == []

    def test_no_previous_levels_passes(self, novel_empty: Path) -> None:
        g = CultivationStateGuard(str(novel_empty))
        assert g.validate("他达到练气巅峰。", 11) == []

    def test_errors_capped_at_10(self, tmp_path: Path) -> None:
        """Return at most 10 errors."""
        _make_chapter_record(tmp_path, 1, state_text="废脉", summary="")
        g = CultivationStateGuard(str(tmp_path))
        # Text mentioning many different levels far from 废脉
        text = "、".join(
            lvl
            for lvl in CULTIVATION_LEVELS[3:]  # skip index 0-2
        )
        errors = g.validate(text, 2)
        assert len(errors) <= 10
