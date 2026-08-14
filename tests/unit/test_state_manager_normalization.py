# -*- coding: utf-8 -*-
"""FIX-61: world_state.json normalization prevents KeyError in finalization.

When world_state.json is emptied to {} (e.g. by a prior failed run),
WorldStateManager must self-heal by restoring all required top-level keys
instead of raising KeyError on every subscript access.
"""
import os
import sys
import tempfile
import json

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))


def test_load_state_normalizes_empty_dict():
    from novel_generator.state_manager import WorldStateManager

    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "world_state.json")
    with open(p, "w") as f:
        f.write("{}")

    mgr = WorldStateManager(tmp)
    assert "protagonist" in mgr.state, "protagonist key must exist after normalization"
    assert "world_flags" in mgr.state, "world_flags key must exist after normalization"
    assert "meta" in mgr.state
    assert "relationships" in mgr.state
    assert mgr.state["protagonist"]["name"] == "Unknown"


def test_apply_updates_does_not_raise_on_empty_state():
    from novel_generator.state_manager import WorldStateManager

    tmp = tempfile.mkdtemp()
    p = os.path.join(tmp, "world_state.json")
    with open(p, "w") as f:
        f.write("{}")

    mgr = WorldStateManager(tmp)
    # This used to raise KeyError: 'world_flags'
    updates = {
        "protagonist": {"hp_status": "injured"},
        "world_flags": {"war_started": True},
    }
    mgr.apply_updates(updates)  # must not raise
    assert mgr.state["world_flags"]["war_started"] is True
    assert mgr.state["protagonist"]["hp_status"] == "injured"


def test_extract_structured_facts_uses_custom_realms():
    """FIX-62: realm extraction should use project-specific realms."""
    from novel_generator.state_manager import WorldStateManager
    from prompts.constants import set_realm_names

    tmp = tempfile.mkdtemp()
    set_realm_names(["引炁", "锻骨", "开府", "结丹", "化婴"])
    mgr = WorldStateManager(tmp)

    chapter = "主角终于突破至结丹，体内法力沸腾。"
    facts = mgr.extract_structured_facts(chapter)
    assert facts.get("protagonist", {}).get("realm") == "结丹", (
        f"Expected custom realm extraction, got {facts}"
    )
    # Cleanup
    set_realm_names(None)
