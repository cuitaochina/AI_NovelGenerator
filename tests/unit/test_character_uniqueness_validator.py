# -*- coding: utf-8 -*-
"""Tests for CharacterUniquenessValidator — character overlap detection (WARNING-level)."""

import json
from pathlib import Path

import pytest

from novel_generator.validators.character_uniqueness_validator import (
    CharacterUniquenessValidator,
)


def _make_chapter_record(tmp_path: Path, chapter_num: int, state_text: str = "", **extra) -> Path:
    """Create a story_ledger chapter JSON record and return the ledger directory."""
    ledger_dir = tmp_path / "story_ledger" / "chapters"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "chapter_number": chapter_num,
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
def novel_with_existing_chars(tmp_path: Path) -> Path:
    """Novel with an existing character 姬夜罗 in the ledger."""
    state = (
        "姬夜罗：\n"
        "├──能力\n"
        "│   └──暗影秘术\n"
        "├──状态\n"
        "│   ├──身体状态: 身穿黑衣\n"
        "│   └──心理状态: 冷酷\n"
    )
    _make_chapter_record(tmp_path, 5, state_text=state)
    return tmp_path


@pytest.fixture()
def novel_empty(tmp_path: Path) -> Path:
    ledger_dir = tmp_path / "story_ledger"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    return tmp_path


# ---------------------------------------------------------------------------
# _parse_character_state
# ---------------------------------------------------------------------------


class TestParseCharacterState:
    def test_extracts_character_with_features(self, novel_empty: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_empty))
        state = "秦昭野：\n├──能力\n│   └──五行功法修炼\n├──状态\n│   └──身体状态: 身穿青衫\n"
        v._parse_character_state(state)
        assert "秦昭野" in v._existing_characters
        data = v._existing_characters["秦昭野"]
        assert len(data["abilities"]) > 0 or len(data["features"]) > 0

    def test_multiple_characters(self, novel_empty: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_empty))
        state = "秦昭野：\n├──能力\n│   └──五行功法修炼\n老关：\n├──能力\n│   └──铁山拳法\n"
        v._parse_character_state(state)
        assert "秦昭野" in v._existing_characters
        assert "老关" in v._existing_characters

    def test_empty_state(self, novel_empty: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_empty))
        v._parse_character_state("")
        assert v._existing_characters == {}


# ---------------------------------------------------------------------------
# _extract_new_characters
# ---------------------------------------------------------------------------


class TestExtractNewCharacters:
    def test_extracts_basic_introduction(self) -> None:
        v = CharacterUniquenessValidator()
        chars = v._extract_new_characters("一名黑衣女子走了过来。")
        assert len(chars) >= 1
        assert chars[0]["modifier"] == "黑衣"
        assert chars[0]["role"] == "女子"

    def test_extracts_with_modifier_and_role(self) -> None:
        v = CharacterUniquenessValidator()
        chars = v._extract_new_characters("一位白衣老者站在门口。")
        assert len(chars) >= 1
        assert chars[0]["role"] == "老者"

    def test_no_introduction_found(self) -> None:
        v = CharacterUniquenessValidator()
        chars = v._extract_new_characters("秦昭野继续修炼。没有任何新角色。")
        assert chars == []

    def test_extracts_features_from_context(self) -> None:
        v = CharacterUniquenessValidator()
        text = "一个黑衣女子穿着暗影斗篷走了过来。"
        chars = v._extract_new_characters(text)
        assert len(chars) >= 1
        # modifier "黑衣" should be in features
        assert any("黑衣" in f for f in chars[0]["features"])


# ---------------------------------------------------------------------------
# _compute_similarity
# ---------------------------------------------------------------------------


class TestComputeSimilarity:
    def test_identical_characters(self) -> None:
        v = CharacterUniquenessValidator()
        char = {"features": ["黑衣", "冷酷"], "abilities": ["暗影秘术"]}
        sim = v._compute_similarity(char, char)
        assert sim == 1.0

    def test_completely_different(self) -> None:
        v = CharacterUniquenessValidator()
        char_a = {"features": ["白衣"], "abilities": ["光明术"]}
        char_b = {"features": ["红裙"], "abilities": ["火焰术"]}
        sim = v._compute_similarity(char_a, char_b)
        assert sim == 0.0

    def test_partial_overlap(self) -> None:
        v = CharacterUniquenessValidator()
        char_a = {"features": ["黑衣", "冷酷"], "abilities": ["暗影秘术"]}
        char_b = {"features": ["黑衣", "温柔"], "abilities": ["暗影秘术"]}
        sim = v._compute_similarity(char_a, char_b)
        assert 0.0 < sim < 1.0

    def test_empty_both(self) -> None:
        v = CharacterUniquenessValidator()
        sim = v._compute_similarity(
            {"features": [], "abilities": []}, {"features": [], "abilities": []}
        )
        assert sim == 0.0


# ---------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------


class TestValidate:
    def test_detects_similar_character(self, novel_with_existing_chars: Path) -> None:
        """A new black-clothed woman with shadow abilities should match 姬夜罗."""
        v = CharacterUniquenessValidator(str(novel_with_existing_chars))
        text = "一个黑衣女子穿着暗影斗篷走了过来，修炼暗影秘术。"
        warnings = v.validate(text, 6)
        assert len(warnings) >= 1
        assert "姬夜罗" in warnings[0]

    def test_different_character_passes(self, novel_with_existing_chars: Path) -> None:
        """A completely different character should not trigger warnings."""
        v = CharacterUniquenessValidator(str(novel_with_existing_chars))
        text = "一位白衣书生手持折扇，温文尔雅地走来。"
        warnings = v.validate(text, 6)
        assert warnings == []

    def test_no_novel_path_skips(self) -> None:
        v = CharacterUniquenessValidator()
        assert v.validate("一个黑衣女子", 5) == []

    def test_empty_text_passes(self, novel_with_existing_chars: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_with_existing_chars))
        assert v.validate("", 6) == []

    def test_no_existing_characters_passes(self, novel_empty: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_empty))
        assert v.validate("一个黑衣女子走了过来。", 6) == []

    def test_warnings_capped_at_5(self, tmp_path: Path) -> None:
        """At most 5 warnings to prevent noise."""
        # Create multiple existing characters
        for i in range(10):
            state = f"角色{i}：\n├──能力\n│   └──暗影秘术\n├──状态\n│   └──身体状态: 身穿黑衣\n"
            _make_chapter_record(tmp_path, i + 1, state_text=state)

        v = CharacterUniquenessValidator(str(tmp_path))
        text = "一个黑衣女子修炼暗影秘术走了过来。"
        warnings = v.validate(text, 11)
        assert len(warnings) <= 5


# ---------------------------------------------------------------------------
# update_characters
# ---------------------------------------------------------------------------


class TestUpdateCharacters:
    def test_adds_new_character(self, tmp_path: Path) -> None:
        """update_characters should load a character from a new chapter record."""
        v = CharacterUniquenessValidator(str(tmp_path))

        # Create a chapter record with a character
        state = "新角色：\n├──能力\n│   └──特殊功法\n"
        _make_chapter_record(tmp_path, 3, state_text=state)

        v.update_characters(3)
        assert "新角色" in v._existing_characters

    def test_missing_chapter_no_error(self, tmp_path: Path) -> None:
        v = CharacterUniquenessValidator(str(tmp_path))
        v.update_characters(999)  # Should not raise

    def test_no_novel_path_no_error(self) -> None:
        v = CharacterUniquenessValidator()
        v.update_characters(1)  # Should not raise


# ---------------------------------------------------------------------------
# __init__ loads existing characters
# ---------------------------------------------------------------------------


class TestInitLoadsCharacters:
    def test_loads_from_ledger_on_init(self, novel_with_existing_chars: Path) -> None:
        v = CharacterUniquenessValidator(str(novel_with_existing_chars))
        assert "姬夜罗" in v._existing_characters

    def test_handles_direct_write_schema(self, tmp_path: Path) -> None:
        """finalization.py writes character_state (not character_state_text)."""
        ledger_dir = tmp_path / "story_ledger" / "chapters"
        ledger_dir.mkdir(parents=True, exist_ok=True)
        record = {
            "chapter_number": 1,
            "character_state": "测试角色：\n├──能力\n│   └──特殊功法\n",
        }
        path = ledger_dir / "chapter_000001.json"
        path.write_text(json.dumps(record, ensure_ascii=False, indent=2), encoding="utf-8")

        v = CharacterUniquenessValidator(str(tmp_path))
        assert "测试角色" in v._existing_characters
