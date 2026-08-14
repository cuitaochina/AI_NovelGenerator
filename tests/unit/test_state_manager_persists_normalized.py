# -*- coding: utf-8 -*-
"""FIX-127: world_state.json must be persisted after update_state_from_chapter.

FIX-61 ensured the in-memory state normalizes (keys exist), but the
constructor never wrote the normalized state back to disk. So when a chapter
had no deterministic facts AND the LLM returned empty JSON, the file stayed
as {} forever - every subsequent chapter generated with no world-state
context, breaking cross-chapter continuity. This test pins the persistence.
"""
import os
import sys
import tempfile
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))


class _FakeAdapter:
    def invoke(self, prompt):
        # LLM says no changes - simulates a transition chapter
        return "{}"


def test_update_state_from_chapter_persists_normalized_state_to_disk():
    """Even with no updates, the normalized state must reach the file so the
    next chapter's prompt sees a populated world state."""
    from novel_generator.state_manager import WorldStateManager

    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "world_state.json")
    with open(p, "w") as f:
        f.write("{}")

    mgr = WorldStateManager(tmp)
    mgr.update_state_from_chapter(
        "第一章 测试\n这是一个过渡章节，没有状态变化。", _FakeAdapter()
    )

    # The file must now contain the normalized state, not {}
    assert os.path.getsize(p) > 50, (
        f"world_state.json still empty ({os.path.getsize(p)} bytes) after "
        "update_state_from_chapter - FIX-127 regression"
    )
    with open(p, encoding="utf-8") as f:
        state = json.load(f)
    assert "protagonist" in state, "normalized protagonist block not persisted"
    assert "world_flags" in state, "normalized world_flags block not persisted"
    assert "meta" in state
    assert "relationships" in state
    assert state["protagonist"]["realm"] == "Mortal", (
        "default realm not persisted"
    )


def test_update_state_from_chapter_persists_after_init_without_update_call():
    """The constructor itself must not leave the file empty if it normalized
    an empty file. Directly verify that constructing + calling update (the
    finalization path) always lands a populated file."""
    from novel_generator.state_manager import WorldStateManager

    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "world_state.json")
    with open(p, "w") as f:
        f.write("{}")

    # Simulate the finalization call sequence exactly
    WorldStateManager(tmp).update_state_from_chapter(
        "第N章\n正文内容。", _FakeAdapter()
    )

    with open(p, encoding="utf-8") as f:
        state = json.load(f)
    assert state != {}, "world_state.json is still {} after finalization path"
    assert "protagonist" in state
