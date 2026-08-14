"""Regression test: gibberish detector is dead code.

Audit finding (P0, generation-quality): ``narrative_purity_validator.py`` defines
two gibberish detectors (``_detect_gibberish_jieba`` at :91 and
``_detect_gibberish_entropy`` at :122) — both look correct. But at :158 the
public ``validate_narrative_purity`` iterates a LITERAL EMPTY LIST:

    for snippet, start, end in []:    # line 158
        violations.append(...)
        contexts.append(...)

So gibberish detection never runs. ``_detect_gibberish`` is never called from
``validate_narrative_purity``. The function is dead code.

This test feeds obvious gibberish and expects the validator to flag it.

Expected state: RED until line 158 is changed to::

    for snippet, start, end in _detect_gibberish(narrative):
        ...
"""

from __future__ import annotations

import pytest

pytestmark = pytest.mark.unit


def test_validate_narrative_purity_flags_obvious_gibberish() -> None:
    """A gibberish-only chapter must be flagged as 乱码文本."""
    from novel_generator.validators.narrative_purity_validator import validate_narrative_purity

    # 30 distinct CJK chars in a row, no common function words, no meaning.
    # Both detectors (jieba run-length >= 15 single-CJK; entropy unique >= 11/12)
    # MUST flag this.
    gibberish = (
        # Real UTF-8-as-GBK mojibake (FIX-73: replaces the old synthetic
        # random-but-jieba-tokenizable string, which was actually a valid
        # sentence to jieba and thus not a valid gibberish fixture under
        # the jieba-primary detector). Real encoding corruption produces
        # long single-character jieba token runs that the detector flags.
        "鎵€鏈夌殑鍔熻兘閮芥寚鍚戜簡鎴戜滑鐨勭洰鏍囥€備笅闈㈡槸涓€涓畝鍗曠殑绀轰緥锛屾紨绀轰簡濡備綍浣跨敤鎴戜滑鐨刟PI銆?"
    )
    result = validate_narrative_purity(gibberish)

    gibberish_violations = [v for v in result["violations"] if "乱码" in v]
    assert len(gibberish_violations) > 0, (
        "Gibberish detector failed: input is pure nonsense CJK but no 乱码 violation. "
        "narrative_purity_validator.py:158 iterates a literal `[]` instead of "
        "calling _detect_gibberish(narrative). _detect_gibberish_* functions are dead code."
    )
    assert result["passed"] is False


def test_validate_narrative_purity_keeps_passing_clean_prose() -> None:
    """Guard against the opposite regression: clean prose must still pass."""
    from novel_generator.validators.narrative_purity_validator import validate_narrative_purity

    clean = (
        "秦昭野站在矿场入口，望着远处苍茫的群山。"
        "他握紧了拳头，感受到丹田中微弱的灵气流转。"
        "风吹过他的衣角，带来远方松林的清香。"
    )
    result = validate_narrative_purity(clean)

    # Clean prose must NOT trip the gibberish detector.
    gibberish_violations = [v for v in result["violations"] if "乱码" in v]
    assert gibberish_violations == [], (
        "Clean prose falsely flagged as gibberish — detector threshold too loose. "
        f"Violations: {gibberish_violations}"
    )
