# -*- coding: utf-8 -*-
"""FIX 44: enrich_chapter_text (pre-quality-loop enrichment) lacks constraints.

Root cause: enrich_chapter_text (finalization.py:594) runs BEFORE the quality
loop when auto_enrich is enabled and the draft is < 70% of min word count.
Its prompt only has style guides - no guardrail, no purity, no continuity.
This can re-introduce HUD vocabulary and violate core mechanics before the
quality loop even scores the chapter. The quality loop then has to fix
problems the enrichment introduced.

Contract: enrich_chapter_text must inject the same three constraint blocks
as _expand_content (FIX 43): guardrail brief, narrative purity instruction,
and continuity context.
"""
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'finalization.py'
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
        if lines[j].startswith('def ') and not lines[j].startswith('    '):
            return
        yield j + 1, lines[j]


def test_enrich_chapter_text_injects_purity_instruction():
    src = SRC_PATH.read_text(encoding='utf-8')
    body = list(_method_body_lines(src, 'enrich_chapter_text'))
    assert body, 'enrich_chapter_text method not found'
    body_text = '\n'.join(line for _, line in body)
    assert 'NARRATIVE_PURITY_INSTRUCTION' in body_text, (
        'enrich_chapter_text must inject NARRATIVE_PURITY_INSTRUCTION so '
        'pre-loop enrichment does not re-introduce HUD/panel vocabulary. '
        'Without this, the quality loop has to fix problems the enrichment '
        'introduced.'
    )