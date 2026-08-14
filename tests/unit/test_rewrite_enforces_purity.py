"""Regression: the quality-loop rewrite path must enforce the same narrative
purity constraint as the draft path.

Without this, the rewrite can re-introduce the HUD/panel vocabulary that the
draft constraint bans. The ch10 quality loop burned 4 iterations partly
because the rewrite prompt lacked the purity constraint - even when the critic
correctly demanded removal of cyberpunk HUD terms, the rewrite had no ban list
to enforce, so the model could regenerate the same neologisms."""
from __future__ import annotations
from pathlib import Path


def test_chapter_module_exposes_narrative_purity_constant():
    """chapter.py must expose the purity instruction as a module-level constant
    so the quality-loop rewrite path can import it without duplicating text."""
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'chapter.py'
    ).read_text(encoding='utf-8')
    # The constant must be module-level (no leading whitespace before the name).
    assert 'NARRATIVE_PURITY_INSTRUCTION' in src, (
        'NARRATIVE_PURITY_INSTRUCTION module constant not found in chapter.py'
    )
    # Must be assigned at module scope (line starts with the name, not indented).
    import re
    m = re.search(r'(?m)^NARRATIVE_PURITY_INSTRUCTION\s*=', src)
    assert m, 'NARRATIVE_PURITY_INSTRUCTION must be module-level (unindented assignment)'


def test_rewrite_prompt_includes_purity_constraint():
    """The quality-loop rewrite prompt must reference the purity constraint,
    not just the style guides, so rewrites enforce the same bans as drafts."""
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'quality_loop_controller.py'
    ).read_text(encoding='utf-8')
    # Either it imports the constant, or it references the purity text inline.
    # Import is the expected form.
    assert 'NARRATIVE_PURITY_INSTRUCTION' in src, (
        'quality_loop_controller must import/use NARRATIVE_PURITY_INSTRUCTION '
 'so rewrites enforce the same purity bans as drafts'
    )
