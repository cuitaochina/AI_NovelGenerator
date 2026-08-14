"""Regression test: 3-way cultivation realm inconsistency.

Audit finding (P0, generation-quality): three different sources of truth for
the cultivation realm list disagree, so a chapter that obeys the prompt can
silently bypass both validation and state tracking.

  1. ``prompts/constants.py`` CULTIVATION_PROGRESS_MAP (L52-74): promises
     realms like "筑基初期", "筑基中期", "筑基后期", "筑基圆满".
  2. ``novel_generator/state_manager.py`` _CULTIVATION_REALMS (L8-13): 18
     levels for 《五行混元诀》, NO "筑基*" — uses 锻骨境/凝脉境 between
     引炁 and 金丹期 instead.
  3. ``novel_generator/validators/cultivation_state_guard.py``
     CULTIVATION_LEVELS (L11-30): same 18 levels as state_manager, NO "筑基*".

Impact: the prompt may instruct the LLM to write "主角突破至筑基中期"
because CULTIVATION_PROGRESS_MAP defines that as the target for chapters
81-120. When the LLM obeys:

  - ``state_manager.extract_structured_facts`` runs ``_BREAKTHROUGH_RE.search``
    on _CULTIVATION_REALMS; "筑基中期" doesn't match → silent miss, realm
    unchanged in world_state.json.
  - ``CultivationStateGuard._level_index("筑基中期")`` returns None → guard
    skips this level entirely in jump detection.

So a chapter that obeys the prompt is neither tracked nor validated.

These tests assert the three lists agree on a single realm vocabulary.
"""

from __future__ import annotations

import re

import pytest

pytestmark = pytest.mark.unit


def _collect_realms_from_progress_map() -> set[str]:
    """Extract every realm literal mentioned in CULTIVATION_PROGRESS_MAP values."""
    from prompts.constants import CULTIVATION_PROGRESS_MAP

    realms: set[str] = set()
    for _range, (current, max_realm) in CULTIVATION_PROGRESS_MAP.items():
        if current and current not in {"自由"}:
            realms.add(current)
        if max_realm and max_realm not in {"自由", "飞升成仙"}:
            realms.add(max_realm)
    return realms


def test_state_manager_and_cultivation_guard_share_realm_vocabulary() -> None:
    """Internal consistency: the two validator-side lists must be identical."""
    from novel_generator.state_manager import _CULTIVATION_REALMS
    from novel_generator.validators.cultivation_state_guard import CULTIVATION_LEVELS

    assert set(_CULTIVATION_REALMS) == set(CULTIVATION_LEVELS), (
        "state_manager._CULTIVATION_REALMS and cultivation_state_guard.CULTIVATION_LEVELS "
        "must agree; a divergence here means the guard cannot validate what the state "
        "manager records."
    )


def test_every_prompted_realm_is_recognized_by_guard_and_state_manager() -> None:
    """Every realm the prompt promises must be recognizable by the guard/state."""
    from novel_generator.state_manager import _CULTIVATION_REALMS
    from novel_generator.validators.cultivation_state_guard import CULTIVATION_LEVELS

    promised = _collect_realms_from_progress_map()
    recognized = set(_CULTIVATION_REALMS) | set(CULTIVATION_LEVELS)
    unrecognized = promised - recognized

    assert not unrecognized, (
        "CULTIVATION_PROGRESS_MAP promises realms the guard/state_manager cannot recognize. "
        "A chapter that obeys the prompt will neither be tracked in world_state.json nor "
        "validated by CultivationStateGuard. Unrecognized realms: "
        f"{sorted(unrecognized)}. "
        "Either add these realms to _CULTIVATION_REALMS + CULTIVATION_LEVELS, or remove "
        "them from CULTIVATION_PROGRESS_MAP."
    )


def test_breakthrough_regex_in_state_manager_cannot_match_prompted_realms() -> None:
    """Pin the mechanism: a promised realm must appear in the breakthrough regex's alternation.

    This is the smoking-gun test — it shows _BREAKTHROUGH_RE literally cannot
    match the realm the prompt asks for.
    """
    from novel_generator.state_manager import _BREAKTHROUGH_RE

    # "筑基初期" is one of the prompted realms per prompts/constants.py:55-60.
    # If the inconsistency is real, _BREAKTHROUGH_RE (built from _CULTIVATION_REALMS)
    # will not contain it.
    sample = "主角一鼓作气，终于突破至筑基初期。"

    # Strip the leading "突破至" — the regex's job is to capture the realm after it.
    match = _BREAKTHROUGH_RE.search(sample)
    assert match is not None, (
        "_BREAKTHROUGH_RE in state_manager.py cannot match '突破至筑基初期'. "
        "The regex alternation is built from _CULTIVATION_REALMS (no '筑基*'), "
        "so state_manager silently misses breakthroughs the prompt explicitly requested."
    )
    captured = match.group(1)
    assert "筑基" in captured, (
        f"_BREAKTHROUGH_RE captured '{captured}' but expected a 筑基* realm. "
        "Realm vocabulary mismatch between prompts/constants.py and state_manager.py."
    )
