# -*- coding: utf-8 -*-
"""Tests for truncated-JSON field recovery in PoisonousReaderAgent._parse_json.

When the critic LLM runs out of tokens mid-response, it emits a JSON object
that is never closed. The strict parser returns None, and the quality loop
falls back to a blind 8.0 score — discarding the critic's real rating,
score, and (most importantly) its actionable improvement_demand.

Real data: 4/41 (9.8%) of critic logs in a production run were truncated
this way, and every truncation threw away the most valuable part: specific,
web-fiction-literate rewrite suggestions.
"""
import pytest

from novel_generator.critique_agent import PoisonousReaderAgent


def _make_agent():
    """Build an agent without invoking the LLM/network."""
    return PoisonousReaderAgent.__new__(PoisonousReaderAgent)


# Real truncated sample from chapter 94 iter 3 (improvement_demand cut mid-sentence,
# JSON never closed, no closing code fence).
TRUNCATED_RESPONSE = """```json
{
    "rating": "Pass",
    "score": 8.8,
    "toxic_comment": "这章没让我想吐。刘执事塑造得不错，敲打、威压、留后手，不是无脑喊废物的复读机。",
    "improvement_demand": "别高兴得太早！1. 视网膜上疯长又崩碎太赛博朋克，改成识海中。2. 结尾断句没说完。3. 加两句心理描写，那种强撑的破碎感才是最迷人的！"""


@pytest.mark.unit
def test_truncated_json_recovers_rating_and_score():
    """The most important recovery: real rating + score instead of blind fallback."""
    a = _make_agent()
    result = a._parse_json(TRUNCATED_RESPONSE)
    assert result is not None, "truncated JSON must not return None"
    assert result["rating"] == "Pass"
    assert result["score"] == 8.8


@pytest.mark.unit
def test_truncated_json_recovers_improvement_demand():
    """The actionable feedback (last field, most often truncated) must survive."""
    a = _make_agent()
    result = a._parse_json(TRUNCATED_RESPONSE)
    demand = result["improvement_demand"]
    assert "视网膜" in demand or "强撑" in demand, "improvement_demand content must be recovered"
    assert len(demand) > 10


@pytest.mark.unit
def test_truncated_json_recovers_toxic_comment():
    a = _make_agent()
    result = a._parse_json(TRUNCATED_RESPONSE)
    assert "复读机" in result["toxic_comment"]


@pytest.mark.unit
def test_well_formed_json_still_parses():
    """Regression guard: normal closed JSON must parse exactly as before."""
    a = _make_agent()
    good = '''```json
{"rating": "Reject", "score": 6.5, "toxic_comment": "注水严重", "improvement_demand": "删掉前半段"}
```'''
    result = a._parse_json(good)
    assert result == {
        "rating": "Reject",
        "score": 6.5,
        "toxic_comment": "注水严重",
        "improvement_demand": "删掉前半段",
    }


@pytest.mark.unit
def test_truncated_with_score_mid_number():
    """Score field itself truncated (e.g. '8.' with no digit) — recover what we can,
    do not crash."""
    a = _make_agent()
    truncated = '{"rating": "Pass", "score": 8'
    result = a._parse_json(truncated)
    assert result is not None
    assert result["rating"] == "Pass"


@pytest.mark.unit
def test_garbage_returns_none():
    """Non-JSON garbage with no recoverable fields must still return None."""
    a = _make_agent()
    assert a._parse_json("我是一段没有JSON的纯文本回复") is None
    assert a._parse_json("") is None
