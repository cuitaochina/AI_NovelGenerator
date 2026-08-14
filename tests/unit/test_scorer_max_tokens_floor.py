"""FIX-49: LLM scorer max_tokens must be large enough to avoid truncation.

The scoring response is a JSON object with 8 numeric dimensions plus two
feedback fields (问题陈述 / 修改建议). A 500-token budget is too tight and
risks mid-JSON truncation -> parse failure -> heuristic fallback, which
degrades the quality loop's decisions. This test locks in a safer floor.
"""
from __future__ import annotations

import chapter_quality_analyzer as cqa


def test_scorer_adapter_max_tokens_above_truncation_floor(monkeypatch):
    captured = {}

    def fake_factory(interface_format, api_key, base_url, model_name,
                     temperature, max_tokens, timeout, disable_thinking=False):
        captured["max_tokens"] = max_tokens
        captured["disable_thinking"] = disable_thinking
        # Return a lightweight stand-in so __init__ treats init as successful.

        class _Stub:
            def invoke(self, prompt):
                return ""

        return _Stub()

    monkeypatch.setattr(cqa, "create_llm_adapter", fake_factory)
    cqa.llm_available = True

    cfg = {
        "interface_format": "openai",
        "api_key": "sk-test",
        "base_url": "http://x",
        "model_name": "m",
        "timeout": 60,
    }
    scorer = cqa.LLMSemanticScorer(cfg)

    assert scorer.llm_adapter is not None, "stub adapter should initialize"
    assert captured["max_tokens"] >= 1200, (
        f"scoring max_tokens={captured.get('max_tokens')} below 1200 floor; "
        "8-dimension JSON + two feedback fields needs more headroom"
    )
    # R36: scorer must disable thinking so reasoning models do not burn the
    # token budget on chain-of-thought and return empty/truncated JSON.
    assert captured["disable_thinking"] is True, (
        "scorer must opt into disable_thinking for reliable structured scoring"
    )
