# -*- coding: utf-8 -*-
"""FIX-64: knowledge retrieval keyword fallback when LLM returns garbled output.

When the LLM returns empty/garbled text for keyword generation, the chapter
generator should fall back to blueprint-derived keywords instead of skipping
vector retrieval entirely.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))
from novel_generator.chapter import parse_search_keywords


def test_parse_search_keywords_empty_returns_empty():
    assert parse_search_keywords("") == []
    assert parse_search_keywords(None) == []


def test_parse_search_keywords_dot_separator():
    result = parse_search_keywords("秦昭野·断碑·孟獠\n林大力·矿道")
    assert len(result) == 2
    assert "秦昭野 断碑 孟獠" == result[0]


def test_parse_search_keywords_comma_separator():
    result = parse_search_keywords("秦昭野，断碑，孟獠")
    assert len(result) == 1
    assert "秦昭野" in result[0]


def test_parse_search_keywords_max_five():
    lines = "\n".join(f"keyword{i}" for i in range(10))
    result = parse_search_keywords(lines)
    assert len(result) == 5
