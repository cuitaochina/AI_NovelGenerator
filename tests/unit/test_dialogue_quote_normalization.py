# -*- coding: utf-8 -*-
"""Regression tests for dialogue quote normalization in LLM chapter output.

Chinese novels should use fullwidth curly quotes for dialogue. LLM output
inconsistently uses straight quotes; clean_llm_output must normalize them.
"""

from novel_generator.common import clean_llm_output, normalize_dialogue_quotes


def test_normalize_dialogue_quotes_pairs_straight_to_fullwidth() -> None:
    fullwidth = "\u201cabc\u201ddef\u201cghi\u201d"
    # already fullwidth -> unchanged
    assert normalize_dialogue_quotes(fullwidth) == fullwidth

    # straight quotes -> fullwidth pairs (alternating open/close)
    straight = '"abc"def"ghi"'
    assert normalize_dialogue_quotes(straight) == fullwidth


def test_normalize_dialogue_quotes_leaves_unpaired_alone() -> None:
    # odd number of straight quotes: pairs convert, trailing one becomes open
    body = 'X"Y"Z"'
    r = normalize_dialogue_quotes(body)
    assert r == "X\u201cY\u201dZ\u201c"


def test_normalize_dialogue_quotes_empty_and_none() -> None:
    assert normalize_dialogue_quotes("") == ""
    assert normalize_dialogue_quotes(None) is None  # type: ignore[arg-type]


def test_clean_llm_output_normalizes_dialogue_quotes() -> None:
    # End-to-end: straight-quote dialogue becomes fullwidth after cleaning
    body = "\u7b2c1\u7ae0 \u6d4b\u8bd5\n\n\u4ed6\u8bf4\"\u4f60\u597d\"\uff0c\u5979\u56de\"\u518d\u89c1\"\u3002"
    cleaned = clean_llm_output(body)
    assert "\u201c\u4f60\u597d\u201d" in cleaned
    assert "\u201c\u518d\u89c1\u201d" in cleaned
    assert "\"" not in cleaned
