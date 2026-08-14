# -*- coding: utf-8 -*-
"""FIX 39: chapter-context truncation is too aggressive, starving the LLM of
character/world state and causing the quality loop to spend iterations fixing
character-consistency conflicts that should never have been introduced.

Root cause: build_runtime_context in novel_generator/chapter.py truncates
both global_summary_text and character_state_text to [:1500]. For the wxhyj
novel, character_state.txt is 17342 chars and global_summary.txt is 5591
chars, so the draft sees only ~8.6% of character state and ~27% of world
summary. The quality loop then spends rewrite iterations fixing character
inconsistency that the draft introduced because it was nearly blind to state.

Contract: the truncation cap for global_summary_text and
character_state_text must be at least 6000 chars (matching the blueprint
detail cap already used at line 880), so the LLM sees enough state to
maintain continuity. Capping below 6000 is a quality regression.
"""
import re
from pathlib import Path

SRC_PATH = (
    Path(__file__).resolve().parents[2]
    / 'novel_generator'
    / 'chapter.py'
)

# Source literal is the 2-char sequence backslash+n inside an f-string, so the
# regex pattern needs r"\\n" (escaped backslash + n) to match it.
_CTX_RE = re.compile(
    '【(最新全局摘要|最新角色状态)】'
    r'\\n\{(\w+)\.strip\(\)\[:(\d+)\]'
)


def _context_truncation_caps():
    src = SRC_PATH.read_text(encoding='utf-8')
    caps = {}
    for m in _CTX_RE.finditer(src):
        caps[m.group(1)] = int(m.group(3))
    return caps


def test_global_summary_truncation_is_at_least_6000():
    caps = _context_truncation_caps()
    assert '最新全局摘要' in caps, (
        'global_summary_text truncation not found in build_runtime_context'
    )
    assert caps['最新全局摘要'] >= 6000, (
        f'global_summary_text truncated to {caps["最新全局摘要"]} chars; '
        f'must be >= 6000 so the LLM sees enough world state. '
        f'For wxhyj, global_summary.txt is 5591 chars and was being cut to 1500.'
    )


def test_character_state_truncation_is_at_least_6000():
    caps = _context_truncation_caps()
    assert '最新角色状态' in caps, (
        'character_state_text truncation not found in build_runtime_context'
    )
    assert caps['最新角色状态'] >= 6000, (
        f'character_state_text truncated to {caps["最新角色状态"]} chars; '
        f'must be >= 6000 so the LLM sees enough character state. '
        f'For wxhyj, character_state.txt is 17342 chars and was being cut to '
        f'1500 (only 8.6% retained), causing the quality loop to spend '
        f'iterations fixing character-consistency conflicts.'
    )