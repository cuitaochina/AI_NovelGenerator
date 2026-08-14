"""FIX: Ch8->Ch9 transition gap — no location continuity enforcement.

When consecutive chapters have different scene_locations (e.g. Ch8 ends in a
mine tunnel, Ch9 starts at an academy), the prompt gives the LLM the raw ending
text but no explicit "you are transitioning FROM location X TO location Y"
anchor. The LLM can ignore the generic transition instruction and start Ch9
with zero spatial transition.

The fix: _build_location_continuity_anchor() extracts both locations and
generates a concrete transition directive injected into the chapter prompt.
"""
from __future__ import annotations

from novel_generator.chapter import _build_location_continuity_anchor


def test_anchor_generated_when_locations_differ() -> None:
    """When prev and curr locations differ, an explicit transition anchor
    must be produced that names both locations."""
    anchor = _build_location_continuity_anchor("矿道深处", "宗门外院")
    assert anchor, "anchor must not be empty when locations differ"
    assert "矿道深处" in anchor
    assert "宗门外院" in anchor
    assert "过渡" in anchor or "衔接" in anchor


def test_no_anchor_when_locations_same() -> None:
    """When locations are the same, no transition anchor is needed."""
    anchor = _build_location_continuity_anchor("宗门大殿", "宗门大殿")
    assert anchor == ""


def test_no_anchor_when_either_location_missing() -> None:
    """When either location is empty/missing, cannot build a useful anchor."""
    assert _build_location_continuity_anchor("", "宗门外院") == ""
    assert _build_location_continuity_anchor("矿道", "") == ""
    assert _build_location_continuity_anchor("未指定", "宗门外院") == ""
    assert _build_location_continuity_anchor("矿道", "未指定") == ""


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])
