# -*- coding: utf-8 -*-
import json
from pathlib import Path

import pytest

from novel_generator.validators.character_lifecycle_validator import (
    CharacterLifecycleValidator,
)


def _make_chapter_record(
    tmp_path: Path, chapter_num: int, summary: str, state_text: str = "", **extra
) -> Path:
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


@pytest.fixture()
def ledger_with_deaths(tmp_path: Path) -> Path:
    _make_chapter_record(tmp_path, 5, "赵拓被秦昭野一剑斩杀。", "赵拓被杀。")
    _make_chapter_record(tmp_path, 12, "老关在激战中陨落。", "老关陨落。")
    return tmp_path / "story_ledger"


@pytest.fixture()
def ledger_empty(tmp_path: Path) -> Path:
    ledger_dir = tmp_path / "story_ledger"
    ledger_dir.mkdir(parents=True, exist_ok=True)
    return ledger_dir


class TestLoadDeadCharacters:
    def test_load_from_ledger(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        dead = validator.dead_characters
        assert "赵拓" in dead
        assert dead["赵拓"]["chapter"] == 5
        assert "老关" in dead
        assert dead["老关"]["chapter"] == 12

    def test_empty_ledger(self, ledger_empty: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_empty))
        assert validator.dead_characters == {}

    def test_nonexistent_ledger(self, tmp_path: Path) -> None:
        validator = CharacterLifecycleValidator(str(tmp_path / "nonexistent"))
        assert validator.dead_characters == {}

    def test_malformed_json(self, tmp_path: Path) -> None:
        ledger_dir = tmp_path / "story_ledger" / "chapters"
        ledger_dir.mkdir(parents=True, exist_ok=True)
        bad_json = ledger_dir / "chapter_001.json"
        bad_json.write_text("{ invalid json", encoding="utf-8")
        validator = CharacterLifecycleValidator(str(ledger_dir.parent))
        assert validator.dead_characters == {}

    def test_no_death_in_summary(self, tmp_path: Path) -> None:
        _make_chapter_record(tmp_path, 3, "秦昭野修炼突破至金丹期。")
        validator = CharacterLifecycleValidator(str(tmp_path / "story_ledger"))
        assert validator.dead_characters == {}


class TestBuildConstraintText:
    def test_build_constraint_with_deaths(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = validator.build_constraint_text()
        assert "【角色生死约束 - 严格禁令】" in text
        assert "赵拓" in text
        assert "老关" in text
        assert "第5章已死" in text
        assert "第12章已死" in text

    def test_build_constraint_empty(self, ledger_empty: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_empty))
        assert validator.build_constraint_text() == ""

    def test_inject_constraint_appends_to_prompt(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        prompt = "请生成章节内容..."
        result = validator.inject_constraint(prompt)
        assert result.startswith(prompt)
        assert "【角色生死约束 - 严格禁令】" in result

    def test_inject_constraint_no_change_when_empty(self, ledger_empty: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_empty))
        prompt = "请生成章节内容..."
        assert validator.inject_constraint(prompt) == prompt


class TestValidateResurrection:
    def test_detect_active_dead_character(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "赵拓笑着说:'这件事不简单。'"
        errors = validator.validate(text)
        assert len(errors) == 1
        assert "赵拓" in errors[0]
        assert "已死" in errors[0]

    def test_detect_with_action_verb(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "赵拓一剑劈开了石门。"
        errors = validator.validate(text)
        assert len(errors) == 1
        assert "赵拓" in errors[0]

    def test_allow_passive_mention_in_recall(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "李明想起赵拓的遗言，心中一阵悲凉。"
        errors = validator.validate(text)
        assert len(errors) == 0

    def test_allow_passive_mention_inheritance(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "老关的传承在此刻闪耀，照亮了前路。"
        errors = validator.validate(text)
        assert len(errors) == 0

    def test_multiple_violations(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "赵拓笑着说:'你好。'老关叹道:'确实如此。'"
        errors = validator.validate(text)
        assert len(errors) == 2
        names_found = [e for e in errors if "赵拓" in e or "老关" in e]
        assert len(names_found) == 2

    def test_empty_text(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        assert validator.validate("") == []

    def test_no_dead_characters(self, ledger_empty: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_empty))
        text = "赵拓笑着说:'你好。'"
        assert validator.validate(text) == []

    def test_alive_character_not_flagged(self, ledger_with_deaths: Path) -> None:
        validator = CharacterLifecycleValidator(str(ledger_with_deaths))
        text = "秦昭野大步走进来，说:'好剑法！'"
        assert validator.validate(text) == []

    def test_add_dead_character_manually(self) -> None:
        validator = CharacterLifecycleValidator()
        validator.add_dead_character("张三", 3, "战死沙场")
        text = "张三挥剑冲向敌人。"
        errors = validator.validate(text)
        assert len(errors) == 1
        assert "张三" in errors[0]

    def test_dead_characters_property_returns_copy(self) -> None:
        validator = CharacterLifecycleValidator()
        validator.add_dead_character("张三", 3)
        dead = validator.dead_characters
        dead["李四"] = {"chapter": 5}
        assert "李四" not in validator.dead_characters
