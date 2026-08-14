"""Regression: finalization must track protagonist realm progression.

The memory-tree structured archive has a `cultivation_history` table meant
to record the protagonist's realm progression across chapters. But the
`_memory_tree_step` sourced the realm from `extract_protagonist_info`, which
returns protagonist_name/system_name/core_abilities/protagonist_identity but
NO protagonist_realm key - so `cultivation_history` was always empty. The
realm data actually exists: `get_cultivation_constraint(chapter_num)` returns
`current_realm` (auto-extracted from the architecture). This test pins the
correct source."""
from __future__ import annotations
from pathlib import Path


def test_memory_tree_step_sources_realm_from_cultivation_constraint():
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'finalization.py'
    ).read_text(encoding='utf-8')
    start = src.find('def _memory_tree_step')
    assert start != -1, '_memory_tree_step not found'
    end = src.find('_run_finalization_step(report, "memory_tree"', start)
    assert end != -1, 'memory_tree step registration not found'
    block = src[start:end]
    # The realm must come from get_cultivation_constraint (which auto-loads the
    # architecture's realm system), not from extract_protagonist_info (which
    # has no realm key and always yields an empty string).
    assert 'get_cultivation_constraint' in block, (
        '_memory_tree_step must source the protagonist realm from '
        'get_cultivation_constraint (the architecture-derived realm system), '
        'not extract_protagonist_info which returns no realm'
    )
    assert "current_realm" in block, (
        'must read current_realm from the cultivation constraint'
    )
