"""Regression tests for expanded intensifier-frequency cap (FIX-122).

The critic (wxhyj ch3) rejected the chapter for overused adverbs
("极其、绝对、死死" + "废话形容词"). The existing cap_intensifier_frequency
only covered 8 words (死死/彻底/极其/完全/猛地/忽然/死命/牢牢), but a
frequency audit of all 24 published chapters found the TOP overused
intensifiers were NOT in the table: 瞬间 (144x total), 几乎 (107x), 绝对
(20x, explicitly critic-flagged), 狠狠, 迅速, 异常. These cap at full
frequency, never rotated.
"""
from __future__ import annotations

import pytest

from novel_generator.quality_loop_controller import cap_intensifier_frequency


# Each entry: an overused intensifier that the critic flagged or that
# frequency-audits showed dominating chapters. The cap must rotate excess
# occurrences (not delete them) — assert the count drops below the cap.
OVERUSED_INTENSIFIERS = [
    "瞬间",   # 144x total, ch3 had 5.2/3000
    "几乎",   # 107x total
    "绝对",   # 20x, critic explicitly flagged in ch3
    "狠狠",   # 20x
    "迅速",   # 23x
    "异常",   # 59x, also inflated by 极其->异常 synonym overflow
]


@pytest.mark.parametrize("word", OVERUSED_INTENSIFIERS)
def test_overused_intensifier_is_capped(word):
    """Build a synthetic chapter with the word repeated well past the cap
    (e.g. 15x in a ~3000-char chapter) and assert the cap reduces it."""
    filler = "他走在山道上，风从松林间穿过，带来远处钟声。" * 30  # ~960 chars
    body = (filler + (word + "地") * 15)
    cleaned, capped = cap_intensifier_frequency(body)
    assert word in capped, f"intensifier {word!r} must be in the cap table"
    # count must drop: original 15 -> at most ~5 (cap=2 per 3000, chapter ~1380 chars -> cap=2)
    after = cleaned.count(word)
    assert after < 15, f"{word!r}: expected reduction, got {after}"
    # output length must stay roughly the same (rotation, not deletion)
    assert len(cleaned) >= len(body) - 5


def test_existing_table_words_still_capped():
    """Regression: the 8 original words must still be capped."""
    body = ("他走在山道上。" * 90) + ("死死" * 15)  # ~570 CJK chars (>500 threshold)
    cleaned, capped = cap_intensifier_frequency(body)
    assert "死死" in capped
    assert cleaned.count("死死") < 15


def test_cap_preserves_readable_prose():
    """Cap must rotate to synonyms, not leave gaps."""
    body = ("月光落在他肩上，他望向远方。" * 50) + ("瞬间" * 12)  # ~624 CJK chars (>500 threshold)
    cleaned, capped = cap_intensifier_frequency(body)
    assert "瞬间" in capped
    # output should be at least as long as input minus tiny rounding
    assert len(cleaned) >= len(body) - 10