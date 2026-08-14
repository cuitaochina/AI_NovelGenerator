# -*- coding: utf-8 -*-
"""Round-19 regression: volume-scope information lock must correctly map
chapters to volumes and gate endgame reveals scheduled for future volumes.

Evidence: A/B on real architecture -- baseline explained 4 endgame mechanisms
(执笔者 identity, 命轨税 system, operational details) at ch9 (vol1); with the
lock, 0 mechanisms were explained, concepts appeared only as mystery fragments.
"""
import pathlib

import pytest

ARCH_PATH = pathlib.Path(__file__).resolve().parents[2] / "wxhyj" / "Novel_architecture.txt"
_ARCH = ARCH_PATH.read_text(encoding="utf-8", errors="replace") if ARCH_PATH.exists() else ""


@pytest.fixture(scope="module")
def arch():
    if not _ARCH:
        pytest.skip("Novel_architecture.txt not available")
    return _ARCH


@pytest.mark.unit
def test_volume_boundaries_parse(arch):
    from novel_generator.architecture_runtime_slice import parse_volume_chapter_boundaries

    b = parse_volume_chapter_boundaries(arch)
    assert len(b) >= 10
    # Volume 1 must cover early chapters
    v1 = [x for x in b if x[0] == 1][0]
    assert v1[1] == 1  # starts at ch1
    assert v1[2] >= 30  # ends by ~ch35


@pytest.mark.unit
@pytest.mark.parametrize("chapter,expected_vol", [
    (9, 1),    # ch9 in vol1
    (96, 2),   # ch96 in vol2
    (200, 3),  # ch200 in vol3
])
def test_chapter_to_volume(arch, chapter, expected_vol):
    from novel_generator.architecture_runtime_slice import (
        chapter_to_volume,
        parse_volume_chapter_boundaries,
    )

    b = parse_volume_chapter_boundaries(arch)
    assert chapter_to_volume(chapter, b) == expected_vol


@pytest.mark.unit
def test_early_chapter_locks_endgame_reveals(arch):
    from novel_generator.architecture_runtime_slice import build_volume_scope_lock_view

    view = build_volume_scope_lock_view(arch, 9, 9)
    assert view, "vol1 should produce a non-empty lock view"
    assert "卷1" in view
    assert "执笔者" in view
    assert "锁至卷33" in view
    # Must lock at least 6 of the 8 curated reveals for vol1
    assert view.count("【锁至卷") >= 6


@pytest.mark.unit
def test_lock_includes_allowed_guidance(arch):
    """The lock must tell the writer what IS allowed, not just ban."""
    from novel_generator.architecture_runtime_slice import build_volume_scope_lock_view

    view = build_volume_scope_lock_view(arch, 9, 9)
    assert "残缺暗示" in view or "残缺线索" in view


@pytest.mark.unit
def test_empty_when_nothing_locked():
    """A hypothetical chapter past all reveals should produce an empty view."""
    from novel_generator.architecture_runtime_slice import build_volume_scope_lock_view

    # Use minimal arch with only vol1-40 boundaries up to ch4000
    fake = "卷1《test》情节点\n第1-35章：test\n"
    # All reveals unlock by vol39; a chapter in vol40 locks nothing.
    # Build fake arch with enough volumes to reach vol40.
    lines = []
    prev = 0
    for v in range(1, 41):
        lines.append(f"卷{v}《test{v}》情节点")
        lines.append(f"第{prev+1}-{prev+100}章：test")
        prev += 100
    fake_arch = "\n".join(lines)
    view = build_volume_scope_lock_view(fake_arch, 3990, 3990)
    assert view == "", f"vol40 should lock nothing, got: {view[:80]}"


@pytest.mark.unit
def test_truncation_respects_max_chars(arch):
    from novel_generator.architecture_runtime_slice import build_volume_scope_lock_view

    view = build_volume_scope_lock_view(arch, 9, 9, max_chars=500)
    assert len(view) <= 600
    assert "截断" in view


@pytest.mark.unit
def test_blueprint_wiring():
    """blueprint.py must import and inject the volume-scope lock."""
    bp = pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "blueprint.py"
    src = bp.read_text(encoding="utf-8")
    assert "build_volume_scope_lock_view" in src, "import missing"
    assert "volume_scope_lock = build_volume_scope_lock_view(" in src, "call missing"
