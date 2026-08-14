"""Regression: finalization must populate the memory-tree arc leaf nodes.

`MemoryTree.update_chapter_leaf` is the method that stores each chapter's
summary as a leaf node in the arc_*.json files (the hierarchical memory tree
consumed by GenerationStateFacade for long-novel context injection). Its
docstring says "Called during finalization", but the finalization
`_memory_tree_step` only called `update_structured_archive` and never wired
the leaf-node update. Result: the arc files that hold compressed per-chapter
summaries were never populated by the live finalization path (existing arc
files came from a now-removed older code path). This test pins the wiring."""
from __future__ import annotations
from pathlib import Path


def test_memory_tree_step_calls_update_chapter_leaf():
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'finalization.py'
    ).read_text(encoding='utf-8')
    # The _memory_tree_step closure must call update_chapter_leaf so arc leaf
    # nodes get populated during finalization.
    # Find the _memory_tree_step block.
    start = src.find('def _memory_tree_step')
    assert start != -1, '_memory_tree_step not found in finalization.py'
    # Slice to the _run_finalization_step(report, "memory_tree", ...) call.
    end_marker = src.find('_run_finalization_step(report, "memory_tree"', start)
    assert end_marker != -1, 'memory_tree step registration not found'
    block = src[start:end_marker]
    assert 'update_chapter_leaf' in block, (
        '_memory_tree_step must call update_chapter_leaf to populate arc leaf '
        'nodes during finalization (the hierarchical memory tree source)'
    )
    # The leaf summary must come from the finalized chapter, not be empty.
    assert 'chapter_summary_from_llm' in block or '_find_chapter_body' in block, (
        'update_chapter_leaf must be fed a real chapter summary, not an empty string'
    )
