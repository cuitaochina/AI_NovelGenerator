"""FIX: scene_location empty because blueprints use 应用场景 instead of 场景地点.

When the blueprint doesn't have a dedicated 空间坐标/场景地点/地点 field (which
is common), scene_location stays empty. This breaks location continuity
enforcement because _build_location_continuity_anchor can't compare two
empty locations. The fix: fall back to extracting a location phrase from
the 应用场景 (programmer_scene) field.
"""
import os
import tempfile
from chapter_directory_parser import load_chapter_info


def _write_blueprint(novel_dir, chapter_num, content):
    bp_dir = os.path.join(novel_dir, "chapter_blueprints")
    os.makedirs(bp_dir, exist_ok=True)
    with open(os.path.join(bp_dir, f"chapter_{chapter_num}.txt"), "w", encoding="utf-8") as f:
        f.write(content)


def test_scene_location_fallback_from_zai_pattern(tmp_path):
    """'在废市毒瘴林中，...' should extract '废市毒瘴林' as scene_location."""
    _write_blueprint(str(tmp_path), 8, (
        "第8章 - 测试\n"
        "## 1. 基础元信息\n"
        "字数目标：4500 字\n"
        "## 3. 匠心思维应用\n"
        "应用场景：在废市毒瘴林中，面对数倍于己的精锐围捕，完成致命收网。\n"
    ))
    info = load_chapter_info(str(tmp_path), 8)
    assert info["scene_location"], "scene_location should not be empty"
    assert "废市毒瘴林" in info["scene_location"], (
        f"Expected '废市毒瘴林' in scene_location, got: {info['scene_location']!r}"
    )


def test_scene_location_fallback_from_direct_location(tmp_path):
    """'史官院深档库内的...' should extract '史官院深档库' as scene_location."""
    _write_blueprint(str(tmp_path), 9, (
        "第9章 - 测试\n"
        "## 1. 基础元信息\n"
        "字数目标：4500 字\n"
        "## 3. 匠心思维应用\n"
        "应用场景：史官院深档库内的身份验证与查阅博弈——秦昭野获取信息。\n"
    ))
    info = load_chapter_info(str(tmp_path), 9)
    assert info["scene_location"], "scene_location should not be empty"
    assert "史官院" in info["scene_location"], (
        f"Expected '史官院' in scene_location, got: {info['scene_location']!r}"
    )


def test_scene_location_kept_when_explicitly_set(tmp_path):
    """When 场景地点 is explicitly present, don't override with 应用场景."""
    _write_blueprint(str(tmp_path), 1, (
        "第1章 - 测试\n"
        "## 1. 基础元信息\n"
        "场景地点：矿道深处\n"
        "字数目标：4500 字\n"
        "## 3. 匠心思维应用\n"
        "应用场景：在废市毒瘴林中，面对围捕。\n"
    ))
    info = load_chapter_info(str(tmp_path), 1)
    assert info["scene_location"] == "矿道深处", (
        f"Should keep explicit 场景地点, got: {info['scene_location']!r}"
    )
