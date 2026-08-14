# -*- coding: utf-8 -*-
"""Unit tests for the blueprint generator's character-state ledger injection."""
import os

from novel_generator.blueprint import StrictChapterGenerator


def _make_gen():
    # Bypass __init__ to avoid needing live LLM config for a pure-IO method.
    return StrictChapterGenerator.__new__(StrictChapterGenerator)


def _write_ledger(d, text):
    p = os.path.join(d, "character_state.txt")
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def test_loads_ledger_and_carries_props_and_status(tmp_path):
    _write_ledger(
        str(tmp_path),
        "秦昭野：\n├──物品\n│  └──因果铜灯(道具)：秦昭野随身携带\n"
        "├──状态\n│  └──命运视界：被封禁三日\n",
    )
    gen = _make_gen()
    out = gen._load_character_state_brief(str(tmp_path), 96)
    assert "因果铜灯" in out
    assert "被封禁" in out
    assert "【角色状态账本" in out
    assert "96" in out  # start_chapter referenced in directive


def test_wraps_with_continuity_directive(tmp_path):
    _write_ledger(str(tmp_path), "占位状态\n")
    out = _make_gen()._load_character_state_brief(str(tmp_path), 50)
    assert "必须维持连续性" in out
    assert "不得让角色无端出现/消失道具" in out
    assert "已封禁的能力被使用" in out


def test_missing_file_returns_empty(tmp_path):
    assert _make_gen()._load_character_state_brief(str(tmp_path), 96) == ""


def test_empty_filepath_returns_empty():
    assert _make_gen()._load_character_state_brief("", 96) == ""


def test_empty_file_returns_empty(tmp_path):
    _write_ledger(str(tmp_path), "   \n  ")
    assert _make_gen()._load_character_state_brief(str(tmp_path), 96) == ""


def test_truncates_overlong_ledger(tmp_path):
    _write_ledger(str(tmp_path), "占" * 8000)
    out = _make_gen()._load_character_state_brief(str(tmp_path), 96)
    assert len(out) <= 4200
    assert "已截断" in out


def test_resolves_blueprint_file_path_to_project_root(tmp_path):
    # filepath may be a blueprint file path, not the project dir
    project = tmp_path / "novel_proj"
    project.mkdir()
    _write_ledger(str(project), "秦昭野：存活\n")
    nested = project / "chapter_blueprints" / "chapter_96.txt"
    nested.parent.mkdir(exist_ok=True)
    nested.write_text("x", encoding="utf-8")
    # the method treats a *file* filepath by climbing two dirs to the project root
    out = _make_gen()._load_character_state_brief(str(nested), 96)
    assert "存活" in out


def test_no_exception_on_unreadable_path(tmp_path):
    # a directory path that exists but where character_state.txt is absent -> empty
    out = _make_gen()._load_character_state_brief(str(tmp_path / "does_not_exist"), 96)
    assert out == ""
