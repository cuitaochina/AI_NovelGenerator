"""Regression test: ConsistencyValidator.check_character_continuity stub.

Audit finding (P0, generation-quality): ``validators/consistency.py:114-153``
``check_character_continuity`` is a stub. It:

  1. Extracts prev/curr female-lead growth fields.
  2. Iterates female leads.
  3. Extracts each lead's prev/curr state via regex.
  4. Enters an ``if prev_state and curr_state:`` block at :145.
  5. The body of that block is a SINGLE ``pass`` statement at :148 with a
     comment "# 这里只做简单检测，复杂逻辑可以后续扩展".

So the function ALWAYS returns ``{"continuous": True, "issues": []}`` when
female-lead state data is present, regardless of how contradictory the data
is. A character can go from "状态[觉醒]" in chapter N to "状态[死亡]" in
chapter N+1 and the validator will not flag it.

This test constructs a deliberately impossible regression (觉醒 → 死亡 with
no narrative bridge) and expects the validator to flag it.

Expected state: RED until the comparison logic at consistency.py:145-148 is
implemented.
"""

from __future__ import annotations

from typing import Optional

import pytest

pytestmark = pytest.mark.unit


class _FakeBlueprint:
    """Minimal stand-in for IndexedBlueprint.get_chapter_content(num).

    Avoids unittest.mock per tests/AGENTS.md guidance ("use monkeypatch").
    """

    def __init__(self, contents: dict[int, str]) -> None:
        self._contents = contents

    def get_chapter_content(self, chapter_num: int) -> Optional[str]:
        return self._contents.get(chapter_num)


class _FakeContext:
    def __init__(self, contents: dict[int, str]) -> None:
        self.blueprint = _FakeBlueprint(contents)
        self.filepath = ""


def test_check_character_continuity_detects_obvious_regression(monkeypatch) -> None:
    """觉醒 → 死亡 with no transition MUST be flagged as discontinuous."""
    from novel_generator.validators.consistency import ConsistencyValidator

    contents = {
        1: (
            "第1章 觉醒\n\n"
            "## 女主成长线推进\n"
            "- 宁照雪：状态[觉醒]，与主角初次相遇。\n"
        ),
        2: (
            "第2章 突变\n\n"
            "## 女主成长线推进\n"
            "- 宁照雪：状态[死亡]，被反派所杀。\n"
        ),
    }

    validator = ConsistencyValidator.__new__(ConsistencyValidator)
    validator.context = _FakeContext(contents)

    # Bypass _get_female_leads dynamic architecture parsing — we control it.
    monkeypatch.setattr(validator, "_get_female_leads", lambda: ["宁照雪"])

    result = validator.check_character_continuity(prev_chapter=1, curr_chapter=2)

    assert result["issues"], (
        "ConsistencyValidator.check_character_continuity failed to flag a "
        "觉醒 → 死亡 regression. consistency.py:148 has a `pass` stub in the "
        "if prev_state and curr_state block — extraction works but comparison "
        "is not implemented."
    )
    assert result["continuous"] is False


def test_check_character_continuity_passes_on_consistent_progression(monkeypatch) -> None:
    """Guard against false positives: identical state should pass."""
    from novel_generator.validators.consistency import ConsistencyValidator

    contents = {
        1: (
            "第1章 觉醒\n\n"
            "## 女主成长线推进\n"
            "- 宁照雪：状态[觉醒]。\n"
        ),
        2: (
            "第2章 修行\n\n"
            "## 女主成长线推进\n"
            "- 宁照雪：状态[觉醒]。\n"
        ),
    }

    validator = ConsistencyValidator.__new__(ConsistencyValidator)
    validator.context = _FakeContext(contents)
    monkeypatch.setattr(validator, "_get_female_leads", lambda: ["宁照雪"])

    result = validator.check_character_continuity(prev_chapter=1, curr_chapter=2)

    assert result["continuous"], (
        "Consistent state was flagged as discontinuous — over-aggressive comparison."
    )
    assert result["issues"] == []
