# -*- coding: utf-8 -*-
"""Tests for prompts/constants.py runtime override + JSON loader mechanism.

Verifies that ``set_volume_mapping`` / ``set_cultivation_progress_map`` and
the corresponding ``load_*_from_file`` helpers allow project-specific override
of the default (《五行混元诀》-specific) mappings, enabling the generator to
support any novel project rather than being locked to one story.
"""
from __future__ import annotations

import json
import os

import pytest

from prompts import constants as const
from prompts.constants import (
    CULTIVATION_PROGRESS_MAP,
    VOLUME_MAPPING,
    get_active_cultivation_progress_map,
    get_active_volume_mapping,
    get_cultivation_constraint,
    get_volume_info,
    load_cultivation_mapping_from_file,
    load_volume_mapping_from_file,
    set_cultivation_progress_map,
    set_volume_mapping,
)

pytestmark = pytest.mark.unit


@pytest.fixture(autouse=True)
def _reset_runtime_overrides():
    """Reset runtime overrides before AND after each test to prevent cross-test contamination."""
    set_volume_mapping(None)
    set_cultivation_progress_map(None)
    yield
    set_volume_mapping(None)
    set_cultivation_progress_map(None)


# ============== cultivation progress map ==============

def test_get_cultivation_constraint_uses_default_when_no_override():
    """Without runtime override, the default 《五行混元诀》 map is active."""
    result = get_cultivation_constraint(10)  # Chapter 10 → 练气初期→练气后期
    assert result["current_realm"] == "练气初期"
    assert result["max_realm"] == "练气后期"
    assert "【修为锁定】" in result["constraint_text"]


def test_get_cultivation_constraint_uses_runtime_override_when_set():
    """When runtime override is set, it takes precedence over the default."""
    set_cultivation_progress_map({
        (1, 50): ("凡人", "炼气期"),
        (51, 100): ("炼气期", "筑基"),
    })
    result_ch10 = get_cultivation_constraint(10)
    assert result_ch10["current_realm"] == "凡人"
    assert result_ch10["max_realm"] == "炼气期"

    result_ch75 = get_cultivation_constraint(75)
    assert result_ch75["current_realm"] == "炼气期"


def test_get_cultivation_constraint_reset_via_none():
    """Passing None to setter resets to the default."""
    set_cultivation_progress_map({(1, 10): ("测试境界", "测试上限")})
    assert get_cultivation_constraint(5)["current_realm"] == "测试境界"

    set_cultivation_progress_map(None)
    # Now chapter 5 should fall back to the default map (1, 20) → 练气初期
    assert get_cultivation_constraint(5)["current_realm"] == "练气初期"


def test_get_cultivation_constraint_out_of_range_returns_free():
    """Chapter outside any range returns 自由 / empty constraint_text."""
    set_cultivation_progress_map({(1, 10): ("A", "B")})
    result = get_cultivation_constraint(999)
    assert result["current_realm"] == "自由"
    assert result["constraint_text"] == ""


def test_get_active_cultivation_progress_map_identity():
    """``get_active_*`` returns the exact runtime dict when set, otherwise the default."""
    custom = {(1, 1): ("X", "Y")}
    set_cultivation_progress_map(custom)
    assert get_active_cultivation_progress_map() is custom

    set_cultivation_progress_map(None)
    assert get_active_cultivation_progress_map() is CULTIVATION_PROGRESS_MAP


# ============== volume mapping ==============

def test_get_volume_info_uses_default_when_no_override():
    result = get_volume_info(10)
    assert result["volume"] == "第一卷"
    assert result["name"] == "系统觉醒篇"
    assert "【分卷定位】" in result["position_text"]


def test_get_volume_info_uses_runtime_override_when_set():
    set_volume_mapping({
        (1, 50): {
            "volume": "卷一",
            "name": "开篇",
            "subacts": {
                (1, 25): "起",
                (26, 50): "承",
            }
        }
    })
    result_ch10 = get_volume_info(10)
    assert result_ch10["volume"] == "卷一"
    assert result_ch10["name"] == "开篇"
    assert result_ch10["subact"] == "起"

    result_ch30 = get_volume_info(30)
    assert result_ch30["subact"] == "承"


def test_get_volume_info_out_of_range_no_longer_hardcodes_fifth_volume():
    """Critical regression: previously out-of-range returned '第五卷+' which
    is《五行混元诀》-specific. Now it must return generic '未配置'."""
    result = get_volume_info(99999)
    assert result["volume"] == "未配置"
    assert "set_volume_mapping" in result["position_text"]


def test_get_active_volume_mapping_identity():
    custom = {(1, 1): {"volume": "V", "name": "N", "subacts": {}}}
    set_volume_mapping(custom)
    assert get_active_volume_mapping() is custom

    set_volume_mapping(None)
    assert get_active_volume_mapping() is VOLUME_MAPPING


# ============== JSON loaders ==============

def test_load_cultivation_mapping_from_file_success(tmp_path):
    json_path = tmp_path / "cultivation.json"
    json_path.write_text(json.dumps({
        "1-30": ["凡人", "炼气"],
        "31-100": ["炼气", "筑基"],
    }), encoding="utf-8")

    assert load_cultivation_mapping_from_file(str(json_path)) is True
    result = get_cultivation_constraint(15)
    assert result["current_realm"] == "凡人"
    assert result["max_realm"] == "炼气"

    result_ch50 = get_cultivation_constraint(50)
    assert result_ch50["current_realm"] == "炼气"


def test_load_cultivation_mapping_from_file_missing_returns_false_and_preserves_state(tmp_path):
    """If the file doesn't exist, return False and do NOT touch the existing mapping."""
    set_cultivation_progress_map({(1, 5): ("existing", "existing_max")})
    missing_path = tmp_path / "does_not_exist.json"

    assert load_cultivation_mapping_from_file(str(missing_path)) is False
    # Existing runtime override must remain intact
    assert get_cultivation_constraint(3)["current_realm"] == "existing"


def test_load_cultivation_mapping_from_file_malformed_returns_false(tmp_path):
    """Malformed JSON returns False without raising."""
    json_path = tmp_path / "bad.json"
    json_path.write_text("{ this is not valid json", encoding="utf-8")
    assert load_cultivation_mapping_from_file(str(json_path)) is False


def test_load_volume_mapping_from_file_success(tmp_path):
    json_path = tmp_path / "volumes.json"
    json_path.write_text(json.dumps({
        "1-50": {
            "volume": "卷一",
            "name": "开端",
            "subacts": {
                "1-25": "子幕一",
                "26-50": "子幕二"
            }
        }
    }), encoding="utf-8")

    assert load_volume_mapping_from_file(str(json_path)) is True
    result = get_volume_info(30)
    assert result["volume"] == "卷一"
    assert result["subact"] == "子幕二"


def test_load_volume_mapping_from_file_missing_returns_false(tmp_path):
    missing_path = tmp_path / "missing.json"
    assert load_volume_mapping_from_file(str(missing_path)) is False


# ============== AST structural verification ==============

def test_constants_module_exports_setter_and_loader_symbols():
    """All 6 new public symbols must be importable from prompts.constants."""
    for name in (
        "set_cultivation_progress_map",
        "set_volume_mapping",
        "get_active_cultivation_progress_map",
        "get_active_volume_mapping",
        "load_cultivation_mapping_from_file",
        "load_volume_mapping_from_file",
    ):
        assert hasattr(const, name), f"prompts.constants must export {name}"


def test_default_constants_remain_accessible_as_module_attributes():
    """The original module-level dicts must still be importable for backward compat."""
    assert isinstance(CULTIVATION_PROGRESS_MAP, dict)
    assert isinstance(VOLUME_MAPPING, dict)
    # Default must still match《五行混元诀》 structure
    assert (1, 20) in CULTIVATION_PROGRESS_MAP
    assert (1, 80) in VOLUME_MAPPING
    assert VOLUME_MAPPING[(1, 80)]["name"] == "系统觉醒篇"
