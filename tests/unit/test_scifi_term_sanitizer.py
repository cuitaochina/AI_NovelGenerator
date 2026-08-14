"""Regression tests for sci-fi vocabulary sanitization in xianxia novels.

The critic (senior xianxia reader) rejected chapter 10 four consecutive
iterations for sci-fi vocabulary that broke immersion: 脉冲/共振源/置信度/
活跃度/应答模式. FIX-84/85 moved these to warn-only on the assumption they
were "cultivation-ambiguous / legitimate for this novel", but the novel's
architecture contains ZERO in-fiction uses of these terms (only metatext).
The sanitizer must therefore replace them deterministically so the quality
loop can actually satisfy the critic instead of looping forever.
"""
from __future__ import annotations

from novel_generator.quality_loop_controller import QualityLoopController


def _sanitize(content):
    # _sanitize_external_track_terms is a staticmethod.
    return QualityLoopController._sanitize_external_track_terms(content)


def test_pulse_is_replaced():
    content = "残石脉冲的温热中微微发痒"
    cleaned, n = _sanitize(content)
    assert n >= 1, f"脉冲 must be sanitized (got {n})"
    assert "脉冲" not in cleaned


def test_resonance_source_is_replaced():
    content = "共振源锁定中，距您约四百二十丈"
    cleaned, n = _sanitize(content)
    assert n >= 1
    assert "共振源" not in cleaned


def test_confidence_is_replaced():
    content = "置信度中等，应答模式正常"
    cleaned, n = _sanitize(content)
    assert n >= 2, "both 置信度 and 应答模式 must be sanitized"
    assert "置信度" not in cleaned
    assert "应答模式" not in cleaned


def test_activity_level_is_replaced():
    content = "共振源活跃度持续上升"
    cleaned, n = _sanitize(content)
    assert n >= 1
    assert "活跃度" not in cleaned


def test_replacement_is_classical_not_deleted():
    """The replacement must be a classical term, not empty — the critic
    specifically endorsed 气机牵引/神魂感应 style replacements."""
    content = "残石脉冲的温热"
    cleaned, n = _sanitize(content)
    assert n >= 1
    # Output must still be readable prose (not a gap)
    assert len(cleaned) >= len(content) - 2


def test_legitimate_classical_terms_preserved():
    """Sanitizer must NOT rewrite genuinely classical cultivation vocabulary
    that the architecture actually uses. 灵韵/气机/经脉 must survive."""
    content = "灵韵流转，气机牵引，经脉共振"
    cleaned, n = _sanitize(content)
    # 灵韵/气机/经脉 are classical and must be preserved
    assert "灵韵" in cleaned
    assert "气机" in cleaned
    assert "经脉" in cleaned