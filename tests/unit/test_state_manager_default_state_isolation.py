"""Regression test: WorldStateManager.DEFAULT_STATE shallow-copy pollution.

Audit finding (P0, software-architecture): ``state_manager.py:28-49`` declares
``DEFAULT_STATE`` as a class attribute containing nested dicts
(``protagonist``, ``relationships``, ``world_flags``). ``load_state`` (:64-65)
and ``initialize_state`` (:81) copy it with ``dict.copy()`` — a SHALLOW copy.
The nested dicts are therefore shared by reference across every instance.
Mutating one instance's ``state['protagonist']`` or ``state['world_flags']``
irreversibly mutates the class-level default for all future instances in the
process.

This test pins the bug by constructing two instances in separate directories,
mutating the first, and asserting the class-level default is still pristine.

Expected state: RED until ``copy.deepcopy(self.DEFAULT_STATE)`` is applied at
state_manager.py:64-65 and :81.
"""

from __future__ import annotations

from pathlib import Path

import pytest

pytestmark = pytest.mark.unit


def test_default_state_pristine_after_instance_mutation(tmp_path: Path) -> None:
    """Two independent managers must not share DEFAULT_STATE nested dicts."""
    from novel_generator.state_manager import WorldStateManager

    # Snapshot the pristine class-level defaults BEFORE any instance mutates them.
    pristine_protagonist_realm = WorldStateManager.DEFAULT_STATE["protagonist"]["realm"]
    pristine_world_flags = dict(WorldStateManager.DEFAULT_STATE["world_flags"])
    pristine_protagonist_keys = set(WorldStateManager.DEFAULT_STATE["protagonist"].keys())

    # Instance 1: initialize and mutate.
    dir1 = tmp_path / "novel_a"
    dir1.mkdir()
    mgr1 = WorldStateManager(str(dir1))
    mgr1.initialize_state(architecture_content="# dummy", protagonist_name="秦昭野")
    mgr1.state["protagonist"]["realm"] = "金丹期"
    mgr1.state["protagonist"]["custom_field"] = "leaked"
    mgr1.state["world_flags"]["spoiled_event"] = True

    # Instance 2: brand-new directory, brand-new object.
    dir2 = tmp_path / "novel_b"
    dir2.mkdir()
    mgr2 = WorldStateManager(str(dir2))

    # Assert the class-level default itself was not polluted.
    assert WorldStateManager.DEFAULT_STATE["protagonist"]["realm"] == pristine_protagonist_realm, (
        "DEFAULT_STATE['protagonist']['realm'] was polluted by mgr1 mutation — "
        "state_manager.py uses dict.copy() (shallow) at lines 64-65 and 81. "
        "Fix: use copy.deepcopy(self.DEFAULT_STATE)."
    )
    assert "spoiled_event" not in WorldStateManager.DEFAULT_STATE["world_flags"], (
        "DEFAULT_STATE['world_flags'] was polluted by mgr1 mutation — "
        "shallow copy shares the nested dict by reference."
    )
    assert "custom_field" not in WorldStateManager.DEFAULT_STATE["protagonist"], (
        "DEFAULT_STATE['protagonist'] gained a stray key from mgr1 — shallow copy bug."
    )
    assert set(WorldStateManager.DEFAULT_STATE["protagonist"].keys()) == pristine_protagonist_keys
    assert dict(WorldStateManager.DEFAULT_STATE["world_flags"]) == pristine_world_flags

    # Instance 2 should see the pristine default, NOT mgr1's pollution.
    assert mgr2.state["protagonist"]["realm"] == pristine_protagonist_realm, (
        "Instance 2 inherited mgr1's realm mutation through the shared class default."
    )
    assert "spoiled_event" not in mgr2.state["world_flags"]


def test_default_state_pristine_after_load_state_corrupt_json(tmp_path: Path) -> None:
    """Load-state failure path (:62-64) returns DEFAULT_STATE.copy() — same bug.

    A corrupt world_state.json triggers the ``except`` branch at :62-64 which
    also returns ``self.DEFAULT_STATE.copy()``. If a prior corrupted-load
    mutation has poisoned the class default, subsequent corrupt loads inherit
    the poisoned state.
    """
    from novel_generator.state_manager import WorldStateManager

    pristine_realm = WorldStateManager.DEFAULT_STATE["protagonist"]["realm"]

    # Write a corrupt state file to force the except branch.
    state_file = tmp_path / WorldStateManager.STATE_FILENAME
    state_file.write_text("{ not valid json", encoding="utf-8")

    mgr = WorldStateManager(str(tmp_path))
    # Mutate via the corrupt-load path's returned dict.
    mgr.state["protagonist"]["realm"] = "化神期"

    # Class default must still be pristine.
    assert WorldStateManager.DEFAULT_STATE["protagonist"]["realm"] == pristine_realm, (
        "Corrupt-load path (state_manager.py:62-64) shares nested dict via shallow copy."
    )
