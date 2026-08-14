# -*- coding: utf-8 -*-
"""FIX 43: _expand_content lacks guardrail, purity, and continuity context.

Root cause: _expand_content generates NEW chapter content when a draft is too
short, but its prompt (QLC:3484-3515) does NOT inject the guardrail brief, the
narrative purity instruction, or the continuity context. So expansion can:
1. Re-introduce HUD/panel vocabulary banned in the draft (FIX 31/32)
2. Add character details that conflict with actual character_state (FIX 40/42)
3. Violate cost-first / no-free-respec mechanics (FIX 30)

The user has min_word_count_before_expand=4000 and target=6000, so expansion
runs for any draft below 4000 chars - a common case.

Contract: _expand_content must inject the same three constraint blocks as the
rewrite path: guardrail brief, narrative purity instruction, and continuity
context (character_state + global_summary).
"""
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'quality_loop_controller.py'
)


def _method_body_lines(src: str, method_name: str):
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
        if lines[j].startswith('    def ') and not lines[j].startswith('        '):
            return
        yield j + 1, lines[j]


def test_expand_content_injects_guardrail_block():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, '_expand_content'))
    assert body, '_expand_content method not found'
    body_text = '\n'.join(line for _, line in body)
    assert '_guardrail_block' in body_text or '_build_guardrail_block' in body_text, (
        '_expand_content must inject the guardrail brief (cost-first, '
        'no-free-respec) so expansion does not violate core mechanics.'
    )


def test_expand_content_injects_purity_instruction():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, '_expand_content'))
    body_text = '\n'.join(line for _, line in body)
    assert 'NARRATIVE_PURITY_INSTRUCTION' in body_text, (
        '_expand_content must inject NARRATIVE_PURITY_INSTRUCTION so expansion '
        'does not re-introduce HUD/panel vocabulary banned in the draft.'
    )


def test_expand_content_injects_continuity_context():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, '_expand_content'))
    body_text = '\n'.join(line for _, line in body)
    assert '_continuity_block' in body_text or '_build_continuity_context' in body_text, (
        '_expand_content must inject continuity context (character_state + '
        'global_summary) so expansion adds details consistent with actual state.'
    )