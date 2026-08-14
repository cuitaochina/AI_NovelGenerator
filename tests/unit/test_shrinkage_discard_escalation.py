# -*- coding: utf-8 -*-
"""FIX 38: content-shrinkage discard must count toward no-change streak.

Root cause: the shrinkage guard at quality_loop_controller.py:2282 discards a
rewrite whose length drops below 70% of current_content. But unlike the
content-unchanged branch (line 2300-2306), it does NOT increment
no_change_streak. So when an LLM consistently returns a too-short rewrite,
every iteration is wasted on the same cached score, and the loop only escapes
via stagnation_count (default 5), burning up to 5 extra LLM calls at zero
quality gain.

Contract: the shrinkage-discard branch must increment no_change_streak so the
existing no-change-break (no_change_streak >= 3) terminates the loop after at
most 3 wasted iterations instead of 5.

Additionally, after a shrinkage discard the loop should bias the next
iteration toward targeted recovery (not full rewrite) so it doesn't keep
asking the same LLM to produce a shorter-and-shorter rewrite.
"""
import ast
import re
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'quality_loop_controller.py'
)


def _load_src() -> str:
    return SRC_PATH.read_text(encoding='utf-8')


def _find_shrinkage_if(src: str):
    """Return the ast.If node for the shrinkage guard
    ``if len(new_content) < len(current_content) * 0.7:``, or None."""
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if not isinstance(node, ast.If):
            continue
        cond = node.test
        if not isinstance(cond, ast.Compare):
            continue
        if not any(isinstance(op, ast.Lt) for op in cond.ops):
            continue
        # Condition must involve len(...) < len(...) * 0.7
        src_seg = ast.get_source_segment(src, cond) or ''
        if 'len(new_content)' in src_seg and '0.7' in src_seg:
            return node
    return None


def _stmt_ids_in_branch(stmts) -> set:
    """Names that appear as the target of an AugAssign directly in stmts
    (only the immediate statements, not nested walk)."""
    ids = set()
    for s in stmts:
        if isinstance(s, ast.AugAssign) and isinstance(s.target, ast.Name):
            if isinstance(s.op, ast.Add):
                ids.add(s.target.id)
        # Also detect a plain assignment like `force_targeted_recovery = True`
        # but only as a direct statement, not nested.
    return ids


def _assigns_in_branch(stmts) -> dict:
    """Direct ``name = value`` assignments in the immediate branch statements."""
    out = {}
    for s in stmts:
        if isinstance(s, ast.Assign):
            for t in s.targets:
                if isinstance(t, ast.Name):
                    if isinstance(s.value, ast.Constant):
                        out[t.id] = s.value.value
                    else:
                        out[t.id] = True
    return out


def test_shrinkage_discard_increments_no_change_streak():
    """The shrinkage-discard branch's IMMEDIATE body (not the else) must
    increment no_change_streak so the loop terminates after 3 wasted
    iterations instead of 5."""
    src = _load_src()
    node = _find_shrinkage_if(src)
    assert node is not None, 'shrinkage guard If not found'
    incs = _stmt_ids_in_branch(node.body)
    assert 'no_change_streak' in incs, (
        'shrinkage-discard branch (len(new_content) < len(current_content)*0.7) '
        'must increment no_change_streak in its immediate body so the loop '
        'terminates after 3 wasted iterations instead of 5. Without this, an '
        'LLM that returns a too-short rewrite burns 5 extra LLM calls at zero '
        'quality gain.'
    )


def test_shrinkage_discard_forces_targeted_recovery_on_next_iter():
    """After a shrinkage discard the next iteration should NOT do a full
    rewrite again (which would likely shrink again). The loop must escalate by
    setting the targeted-recovery flag so the next pass uses
    _targeted_optimize instead."""
    src = _load_src()
    node = _find_shrinkage_if(src)
    assert node is not None, 'shrinkage guard If not found'
    assigns = _assigns_in_branch(node.body)
    assert assigns.get('force_targeted_recovery') is True, (
        'shrinkage-discard branch must set force_targeted_recovery=True so the '
        'next iteration uses targeted optimization (which preserves length) '
        'instead of another full rewrite (which would likely shrink again). '
        f'Found assignments: {assigns}'
    )
