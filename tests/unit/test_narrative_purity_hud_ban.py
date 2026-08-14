"""Regression: draft-time narrative purity must ban truly modern game-UI
vocabulary while ALLOWING classical-vocabulary diegetic system panels.

FIX 95b: This novel is a 系统流 (system-novel) where the 天书残石 artifact
interface is established canon across 24 chapters. The previous version of
this test demanded a HARD ban on 共振源/应答模式/置信度/活跃度/脉冲, but
those terms appear in classical-unit system panels (丈/息/阶 units) and are
legitimate system-novel narrative. Banning them caused the critic to
systematically reject every chapter (score 4.0) while the scalar scorer
gave 9.0+, burning iterations in a futile rewrite loop. The fix distinguishes
classical-vocabulary system descriptions (allowed) from modern game-UI
terms (进度条/加载中/数据流/百分比 — still banned).
"""
from __future__ import annotations
from pathlib import Path


def _narrative_purity_constant_text() -> str:
    src = (
        Path(__file__).resolve().parents[2]
        / "novel_generator"
        / "chapter.py"
    ).read_text(encoding="utf-8")
    marker = "NARRATIVE_PURITY_INSTRUCTION = "
    start = src.find(marker)
    assert start != -1, "NARRATIVE_PURITY_INSTRUCTION constant not found"
    # Skip past the opening triple-quote to find the closing one.
    open_q = src.find(chr(34) * 3, start)
    assert open_q != -1, "opening triple-quote not found"
    end = src.find(chr(34) * 3, open_q + 3)
    assert end != -1, "NARRATIVE_PURITY_INSTRUCTION block not closed"
    return src[start:end]


def test_narrative_purity_allows_classical_system_panels():
    """FIX 95b: the instruction must NOT hard-ban classical-vocabulary
    system terms that use classical units (丈/息/时辰/阶)."""
    block = _narrative_purity_constant_text()
    # These terms are now allowed when paired with classical units.
    # The instruction must allow classical-unit system descriptions.
    assert ("古典单位" in block) or ("古典化" in block), (
        "narrative_purity must allow classical-unit system descriptions"
    )


def test_narrative_purity_bans_modern_game_ui():
    """FIX 96: truly modern game-UI terms must remain banned."""
    block = _narrative_purity_constant_text()
    must_ban = ["进度条", "加载中", "数据流"]
    missing = [t for t in must_ban if t not in block]
    assert not missing, f"narrative_purity missing modern game-UI bans: {missing}"


def test_narrative_purity_keeps_panel_limit():
    """The instruction must still limit panel count (prevent spam)."""
    block = _narrative_purity_constant_text()
    assert "不得超过" in block or "不超过" in block, (
        "narrative_purity must enforce a panel-count limit"
    )
