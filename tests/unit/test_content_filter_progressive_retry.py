"""Regression tests for the progressive content-filter retry in chapter.py.

Covers the ch27 failure mode: the old single 55%% head-trim retry kept the
trigger-dense architecture block, so the chapter stayed blocked. The retry
must walk multiple reduction strategies, including one that drops the
architecture canon region, and only succeed on a strategy that actually
removes the trigger source.
"""
from __future__ import annotations

import pytest

from llm_adapters import LLMContentFilterError
from novel_generator import chapter as chapter_mod


# Mirror the real draft-prompt geometry measured on ch25:
#   0.0-1.4%%   short core head (locked settings, continuity, task, contract)
#   1.4-30.2%%  architecture canon block (trigger-dense worldbuilding)
#   30.2-37.3%% blueprint
#   37.6%%+     connection + accumulated state + output format
# So the architecture block sits inside the first ~30%% and MUST survive a
# 55%% head-trim (that is exactly why the old single retry could not recover).
_ARCH_CANON = "独裁 裁史 正朔 志怪 山魈 异变 " * 60   # ~960 chars of triggers
_BLUEPRINT_BODY = "blueprint beat line. " * 40         # ~960 chars
_TAIL_CONTEXT = "accumulated state line. " * 80        # ~1920 chars

PROMPT_WITH_ARCH = (
    "【绝对不可更改的核心设定】\n"             # ~1%% core head
    "【运行时硬约束摘要】\n" + _ARCH_CANON + "\n"  # ~30%% architecture canon
    "【本章完整蓝图】\n" + _BLUEPRINT_BODY + "\n"  # blueprint
    "【输出格式】\nwrite the chapter\n" + _TAIL_CONTEXT
)


# ---- _strip_architecture_block unit tests ----------------------------------

def test_strip_architecture_block_removes_canon_keeps_blueprint():
    out = chapter_mod._strip_architecture_block(PROMPT_WITH_ARCH)
    assert "【运行时硬约束摘要】" not in out
    assert "独裁" not in out
    assert "【绝对不可更改的核心设定】" in out
    assert "【本章完整蓝图】" in out
    assert _BLUEPRINT_BODY.strip() in out
    assert "【输出格式】" in out
    assert len(out) < len(PROMPT_WITH_ARCH)


def test_strip_architecture_block_no_marker_returns_unchanged():
    prompt = "no architecture marker here\njust blueprint and output"
    assert chapter_mod._strip_architecture_block(prompt) == prompt


def test_trim_55_keeps_architecture_block_real_geometry():
    # This is the crux of the ch27 bug: the documented single retry keeps the
    # trigger region. Lock that geometry as a regression guard.
    trimmed = chapter_mod._trim_prompt_for_content_filter(PROMPT_WITH_ARCH, 0.55)
    assert "【运行时硬约束摘要】" in trimmed
    assert "独裁" in trimmed


# ---- _recover_from_content_filter progressive retry ------------------------

def _invoke_factory(decisions):
    """Build a fake invoke_fn. ``decisions`` maps a substring-in-prompt probe to
    either a string (success) or an exception instance (block). First match wins."""
    calls = {"n": 0, "prompts": []}

    def fake_invoke(llm_adapter, prompt, max_retries=3):
        calls["n"] += 1
        calls["prompts"].append(prompt)
        for probe, result in decisions:
            if probe in prompt:
                if isinstance(result, Exception):
                    raise result
                return result
        return "FALLBACK CONTENT"

    return fake_invoke, calls


def test_recovery_succeeds_on_arch_strip_stage():
    # Mirror ch27: the arch canon is trigger-dense. Before sanitize_terms was
    # added, only strip_arch_block (stage 3) could recover. Now sanitize_terms
    # (stage 0) replaces the trigger words and passes on the first attempt.
    # This test is kept as a regression guard on the strip_arch_block helper,
    # exercised when sanitization is bypassed (no trigger terms in the prompt).
    err = LLMContentFilterError("filtered")
    fake_invoke, calls = _invoke_factory([
        # Sanitize_terms changes trigger words but keeps the marker, so it
        # is still blocked. Only strip_arch_block removes the marker.
        ("【运行时硬约束摘要】", err),
    ])
    # Use a prompt whose trigger words are already sanitized so the
    # sanitize_terms stage is a no-op (stage_prompt == prompt_text -> skip).
    # Then recovery falls through to trim/strip stages as before.
    sanitized_prompt = chapter_mod._sanitize_trigger_terms(PROMPT_WITH_ARCH)
    recovered_prompt, content = chapter_mod._recover_from_content_filter(
        sanitized_prompt, fake_invoke, llm_adapter=object(),
        chapter_num=27, emit=lambda _m: None,
    )
    assert content == "FALLBACK CONTENT"
    assert "【运行时硬约束摘要】" not in recovered_prompt
    assert "【本章完整蓝图】" in recovered_prompt
    # sanitize_terms skipped (no triggers); trim_55 blocked (keeps marker);
    # trim_30 blocked (keeps marker); strip_arch passes.
    assert calls["n"] == 3


def test_recovery_succeeds_on_first_stage_when_no_arch():
    # No architecture marker: trim_tail_55 is the first strategy that changes
    # the prompt, so recovery lands there on attempt 1.
    fake_invoke, calls = _invoke_factory([])
    prompt = "core head\n" + ("body line. " * 600)
    recovered_prompt, content = chapter_mod._recover_from_content_filter(
        prompt, fake_invoke, llm_adapter=object(), chapter_num=5,
    )
    assert content == "FALLBACK CONTENT"
    assert len(recovered_prompt) < len(prompt)
    assert calls["n"] == 1


def test_recovery_all_stages_blocked_raises():
    err = LLMContentFilterError("filtered")
    # Block every prompt that still carries either the canon or the blueprint
    # body (the last resort stage still keeps the blueprint, so it is blocked).
    fake_invoke, calls = _invoke_factory([
        ("【运行时硬约束摘要】", err),
        (_BLUEPRINT_BODY.strip(), err),
    ])
    with pytest.raises(LLMContentFilterError):
        chapter_mod._recover_from_content_filter(
            PROMPT_WITH_ARCH, fake_invoke, llm_adapter=object(), chapter_num=27,
        )
    # At least stages 1-2 were attempted with distinct prompts.
    assert calls["n"] >= 2
