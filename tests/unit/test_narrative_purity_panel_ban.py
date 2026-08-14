"""Regression: narrative purity constraint must ban game-UI numerical panels.

Updated after FIX 32 extracted the purity instruction to a module-level constant
(`NARRATIVE_PURITY_INSTRUCTION`). The previous test asserted on a garbled
(mojibake) byte sequence inside `build_chapter_prompt`'s source slice; after
extraction the text lives in the module constant, so this test targets the
constant directly with the correct UTF-8 terms."""
from __future__ import annotations
from pathlib import Path


def _narrative_purity_constant_text() -> str:
    src = (
        Path(__file__).resolve().parents[2]
        / 'novel_generator'
        / 'chapter.py'
    ).read_text(encoding='utf-8')
    start = src.find('NARRATIVE_PURITY_INSTRUCTION = """')
    assert start != -1, 'NARRATIVE_PURITY_INSTRUCTION constant not found'
    end = src.find('"""', start + len('NARRATIVE_PURITY_INSTRUCTION = """'))
    assert end != -1, 'NARRATIVE_PURITY_INSTRUCTION block not closed'
    return src[start:end]


def test_purity_constraint_bans_percentage_panels():
    block = _narrative_purity_constant_text()
    assert '百分比' in block, 'constraint must ban percentage readouts'
    assert '体感' in block, 'constraint must mandate sensory (体感) feedback'
    assert '零容忍' in block or '不得超过' in block, 'constraint must cap/forbid panel frequency'
    # 🆕 根因修复后新增：必须有"配角不得拥有系统"的硬约束，防止 LLM 为次要角色凭空造系统
    assert '不得' in block and ('系统' in block or '金手指' in block), 'constraint must forbid unauthorized systems'
