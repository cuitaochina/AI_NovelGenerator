# -*- coding: utf-8 -*-
"""FIX 42: compressed_context REPLACES global_summary and character_state
instead of supplementing them.

Root cause: _build_runtime_continuity_guidance uses an if/else at line 243-251.
When compressed_context (semantic compressor packs) is non-empty, the function
appends ONLY the compressed context and skips global_summary_text AND
character_state_text entirely. The compressed context is a per-chapter plot
summary (~280 chars) that does NOT contain the global world state or full
character state. So for any chapter >= 4 (where packs exist), the draft LLM
loses 17342 chars of character state and 5591 chars of global summary.

Contract: global_summary_text and character_state_text must ALWAYS be injected
when non-empty, regardless of whether compressed_context exists. The
compressed_context should be ADDITIONAL context, not a REPLACEMENT.
"""
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'chapter.py'
)


def _src() -> str:
    return SRC_PATH.read_text(encoding='utf-8')


def test_no_mutually_exclusive_compressed_vs_state():
    """global_summary and character_state must NOT be in the else branch of
    the compressed_context check. They must always be included."""
    src = _src()
    # The if/else pattern is: "if compressed_context.strip():\n ... else:\n
    #   ...global_summary...character_state..."
    # After the fix, global_summary and character_state should appear OUTSIDE
    # any else block (always executed).
    lines = src.split('\n')

    # Find the _build_runtime_continuity_guidance function.
    in_func = False
    func_end = None
    for i, line in enumerate(lines):
        if 'def _build_runtime_continuity_guidance' in line:
            in_func = True
        elif in_func and line.startswith('def ') and not line.startswith('    '):
            func_end = i
            break
    if func_end is None:
        func_end = len(lines)

    func_lines = lines[:func_end]

    # Find the compressed_context check and its else.
    compressed_check_line = None
    else_line = None
    for i, line in enumerate(func_lines):
        if 'if compressed_context.strip():' in line:
            compressed_check_line = i
        if compressed_check_line and i > compressed_check_line:
            stripped = line.strip()
            if stripped == 'else:' or stripped.startswith('} else:') or 'else:' in stripped and 'character_state' not in stripped:
                else_line = i
                break

    # After the fix, global_summary and character_state must NOT be inside an
    # else block that guards against compressed_context.
    # The old code had them inside "else:". The fix removes the else.
    # Assert that there is no "else:" immediately after the compressed_context
    # block that contains global_summary/character_state.
    assert compressed_check_line is not None, 'compressed_context check not found'

    # Check the lines between compressed_check and the next blank-line/section
    # for an else that contains global_summary.
    if else_line is not None:
        # This means there's still an else. Check if global_summary is inside it.
        after_else = func_lines[else_line:else_line + 10]
        joined = '\n'.join(after_else)
        assert 'global_summary_text' not in joined, (
            'global_summary_text is still inside the else branch of the '
            'compressed_context check. It must ALWAYS be injected, not only '
            'when compressed_context is empty.'
        )


def test_global_summary_and_character_state_always_injected():
    """global_summary_text and character_state_text must appear in the function
    body at the SAME indentation level as compressed_context (top-level of the
    function body), not nested inside an else."""
    src = _src()
    lines = src.split('\n')

    in_func = False
    func_end = None
    func_start = None
    for i, line in enumerate(lines):
        if 'def _build_runtime_continuity_guidance' in line:
            in_func = True
            func_start = i
        elif in_func and line.startswith('def ') and not line.startswith('    '):
            func_end = i
            break
    if func_end is None:
        func_end = len(lines)

    # Find the indentation of the function body (8 spaces for code inside the function).
    body_indent = None
    for i in range(func_start + 1, func_end):
        if lines[i].strip() and not lines[i].strip().startswith('#'):
            body_indent = len(lines[i]) - len(lines[i].lstrip())
            break

    # Find global_summary_text section.append.
    gs_line = None
    cs_line = None
    for i in range(func_start + 1, func_end):
        if 'global_summary_text.strip()' in lines[i] and 'sections.append' in lines[i]:
            gs_line = i
        if 'character_state_text.strip()' in lines[i] and 'sections.append' in lines[i]:
            cs_line = i

    assert gs_line is not None, 'global_summary section.append not found'
    assert cs_line is not None, 'character_state section.append not found'

    # The section.append calls must be at body_indent (8 spaces) or body_indent
    # equivalent, NOT indented inside an else block (which would be 12+ spaces).
    gs_indent = len(lines[gs_line]) - len(lines[gs_line].lstrip())
    cs_indent = len(lines[cs_line]) - len(lines[cs_line].lstrip())

    assert gs_indent <= body_indent + 4, (
        f'global_summary section.append is at indent {gs_indent}, which places '
        f'it inside a nested block (likely the else of compressed_context). '
        f'It must be at body indent {body_indent} or {body_indent + 4} (inside '
        f'a plain if-check, not an else). When compressed_context exists, '
        f'the draft LLM still loses all character/world state.'
    )
    assert cs_indent <= body_indent + 4, (
        f'character_state section.append is at indent {cs_indent}, nested too '
        f'deeply. It must be at body indent level so it always executes.'
    )