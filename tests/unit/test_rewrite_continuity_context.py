# -*- coding: utf-8 -*-
"""FIX 40: rewrite and targeted-optimize prompts lack continuity context.

Root cause: _rewrite_chapter and _targeted_optimize build their prompts from
guardrail_block + content + plan + style guides, but do NOT inject
character_state or global_summary. The LLM consistency review already reads
these files, but the rewrite/optimize LLM calls do not see them. So when the
loop asks the LLM to fix a character-consistency conflict, the LLM has no
ground-truth state to verify against - it can introduce NEW inconsistencies
while fixing old ones, causing scores to go DOWN after rewrites.

Contract: _rewrite_chapter and _targeted_optimize must inject a continuity
context block (character_state + global_summary) into their prompts.
"""
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'quality_loop_controller.py'
)


def _method_body_lines(src: str, method_name: str):
    """Yield (line_no, line) for the body of a method, scanning from its def
    to the next def at the same (4-space) indentation."""
    lines = src.split('\n')
    marker = f'def {method_name}('
    start = None
    for i, line in enumerate(lines):
        if line.strip().startswith(marker):
            start = i
            break
    if start is None:
        return
    for j in range(start + 1, len(lines)):
        # Next method at same indent level ends this one.
        if lines[j].startswith('    def ') and not lines[j].startswith('        '):
            return
        yield j + 1, lines[j]


def test_rewrite_chapter_injects_continuity_context():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, '_rewrite_chapter'))
    assert body, '_rewrite_chapter method not found'
    body_text = '\n'.join(line for _, line in body)
    assert '_continuity_block' in body_text or '_build_continuity_context' in body_text, (
        '_rewrite_chapter must inject continuity context (character_state + '
        'global_summary) so the LLM can verify its rewrite against ground-truth '
        'state. Without this, rewrites introduce NEW inconsistencies while '
        'fixing old ones, causing scores to go DOWN.'
    )


def test_targeted_optimize_injects_continuity_context():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, '_targeted_optimize'))
    assert body, '_targeted_optimize method not found'
    body_text = '\n'.join(line for _, line in body)
    assert '_continuity_block' in body_text or '_build_continuity_context' in body_text, (
        '_targeted_optimize must inject continuity context so the LLM can '
        'verify its optimization against ground-truth character/world state.'
    )