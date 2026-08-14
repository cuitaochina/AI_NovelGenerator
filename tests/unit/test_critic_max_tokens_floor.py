"""FIX-52: Critic agent max_tokens must avoid truncating its JSON output.

The critic (PoisonousReaderAgent) returns a JSON object with rating, score,
toxic_comment, and improvement_demand. The two text fields can be detailed.
A 500-token cap risks mid-JSON truncation -> parse_failed -> hard gate
blocks the chapter even when content scored well. This locks in a safer floor.
"""
from __future__ import annotations

import novel_generator.critique_agent as ca


def test_critic_adapter_max_tokens_above_truncation_floor(monkeypatch):
    captured = {}

    def fake_factory(interface_format, api_key, base_url, model_name,
                     temperature, max_tokens, timeout):
        captured["max_tokens"] = max_tokens

        class _Stub:
            def invoke(self, prompt):
                return ""

        return _Stub()

    monkeypatch.setattr(ca, "create_llm_adapter", fake_factory)
    agent = ca.PoisonousReaderAgent(
        {"interface_format": "openai", "api_key": "sk",
         "base_url": "x", "model_name": "m", "timeout": 60}
    )
    assert agent.llm_adapter is not None
    assert captured["max_tokens"] >= 1200, (
        f"critic max_tokens={captured.get('max_tokens')} below 1200 floor; "
        "rating+comment+demand JSON needs more headroom"
    )
