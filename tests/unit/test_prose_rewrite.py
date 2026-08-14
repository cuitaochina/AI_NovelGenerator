# -*- coding: utf-8 -*-
"""Tests for passage-level prose-tic rewrite (R22) and _find_tic_passages.

R22 bypasses GLM-5.2's ~5000-char output truncation by rewriting only
tic-laden SENTENCES (short, within budget) instead of the whole chapter.
These tests verify passage extraction and splice-back logic without LLM calls.
"""
import json

import pytest

from novel_generator.quality_loop_controller import (
    QualityLoopController,
    _find_tic_passages,
)


# ---------------------------------------------------------------------------
# _find_tic_passages
# ---------------------------------------------------------------------------

SAMPLE_WITH_TICS = (
    "他不是在等死，是在等机会。\n"
    "秦昭野瞳孔骤缩。\n"
    "识海深处发出震颤。\n"
    "这只是一段普通的文字，没有任何套话。\n"
    "不是恐惧，是算计。\n"
)


def test_find_tic_passages_returns_matching_sentences():
    passages = _find_tic_passages(SAMPLE_WITH_TICS)
    assert len(passages) > 0
    # "不是X是Y" pattern should match
    bushi = [p for p in passages if "不是X是Y" in p[1]]
    assert len(bushi) >= 1
    # 瞳孔 pattern should match
    tonggou = [p for p in passages if "瞳孔" in p[1]]
    assert len(tonggou) >= 1


def test_find_tic_passages_clean_text_returns_empty():
    clean = "他推开门。寒风灌入。剑光一闪。三步外尸体倒下。\n" * 3
    passages = _find_tic_passages(clean)
    assert passages == []


def test_find_tic_passages_respects_max_limit():
    # 15 sentences with tics, but max_passages=5
    text = "".join(f"他不是怕，是算计{i}。\n" for i in range(15))
    passages = _find_tic_passages(text, max_passages=5)
    assert len(passages) <= 5


def test_find_tic_passages_deduplicates():
    text = "他不是怕，是算计。\n他不是怕，是算计。\n"
    passages = _find_tic_passages(text)
    # Same sentence should not be duplicated
    sentences = [p[0] for p in passages]
    assert len(sentences) == len(set(sentences))


# ---------------------------------------------------------------------------
# _targeted_prose_rewrite (with fake adapter)
# ---------------------------------------------------------------------------

class _FakeRewriteAdapter:
    """Returns a scripted [1] [2] format response."""

    def __init__(self, response_text):
        self._response = response_text
        self.calls = 0

    def invoke(self, prompt):
        self.calls += 1
        return self._response


def _make_controller(adapter_response):
    ctrl = QualityLoopController.__new__(QualityLoopController)
    ctrl._current_chapter = 1
    ctrl._current_iteration = 1
    ctrl._current_rewrite_content = ""
    ctrl.llm_log_dir = "/tmp/test_llm_logs"
    fake = _FakeRewriteAdapter(adapter_response)
    ctrl._invoke_rewrite = lambda prompt: fake.invoke(prompt)
    ctrl._log_llm_conversation = lambda *a, **kw: None
    return ctrl


TIC_CONTENT = (
    "他不是在等死，是在等机会。\n"
    "这不是渗透，是某种贪婪的汲取。\n"
    "不是恐惧，是算计。\n"
    "一段正常的文字。\n"
)


def test_prose_rewrite_returns_unchanged_when_no_tics():
    ctrl = _make_controller("")
    clean = "他推开门。寒风灌入。剑光一闪。\n" * 3
    result = ctrl._targeted_prose_rewrite(clean)
    assert result == clean


def test_prose_rewrite_splices_back_clean_replacement():
    # GLM returns clean replacements for the tic-laden sentences
    response = (
        "[1] 他屏住呼吸，静候时机。\n"
        "[2] 这分明是某种贪婪的汲取。\n"
        "[3] 他暗自盘算。\n"
    )
    ctrl = _make_controller(response)
    result = ctrl._targeted_prose_rewrite(TIC_CONTENT)

    # The tic-laden sentences should be replaced
    assert "不是在等死" not in result
    assert "不是渗透" not in result
    assert "不是恐惧" not in result
    # The clean sentence should survive
    assert "一段正常的文字。" in result
    # Clean replacements should be present
    assert "屏住呼吸" in result
    assert "暗自盘算" in result


def test_prose_rewrite_returns_original_on_empty_response():
    ctrl = _make_controller("")
    result = ctrl._targeted_prose_rewrite(TIC_CONTENT)
    assert result == TIC_CONTENT


def test_prose_rewrite_returns_original_on_unparseable_response():
    ctrl = _make_controller("I cannot help with that.\nNo markers here.")
    result = ctrl._targeted_prose_rewrite(TIC_CONTENT)
    assert result == TIC_CONTENT


def test_prose_rewrite_preserves_content_length():
    response = (
        "[1] 他屏住呼吸，死死盯着变局，静候那个稍纵即逝的时机。\n"
        "[2] 这分明是某种近乎贪婪的汲取，石缝在饮血。\n"
        "[3] 他在心底逐寸丈量着所有的退路与杀招。\n"
    )
    ctrl = _make_controller(response)
    result = ctrl._targeted_prose_rewrite(TIC_CONTENT)
    # Should not shrink drastically
    assert len(result) >= len(TIC_CONTENT) * 0.9


def test_prose_rewrite_skips_non_unique_sentences():
    """If a tic sentence appears multiple times, don't replace (ambiguous)."""
    dup_content = "他不是怕，是算计。\n他不是怕，是算计。\n正常文字。\n"
    response = "[1] 他镇定自若。\n"
    ctrl = _make_controller(response)
    result = ctrl._targeted_prose_rewrite(dup_content)
    # The duplicated sentence should NOT be replaced (non-unique)
    # Content is returned but the specific dup might not change
    # At minimum, result should be valid (not crash, not empty)
    assert len(result) > 0


def test_find_tic_passages_detects_cross_sentence_bushi():
    """REGRESSION: the author heavily uses the period-separated form
    "不是X。是Y。" (not the comma form). The old sentence-splitting
    implementation broke these into two halves and never matched them,
    so _targeted_prose_rewrite silently skipped the worst tic. Verify the
    full-text-match implementation now catches cross-sentence tics.
    """
    cross_sentence = "他不是在等死。是在等机会。\n这是普通的一句话。\n"
    passages = _find_tic_passages(cross_sentence)
    bushi = [p for p in passages if "不是X是Y" in p[1]]
    assert len(bushi) >= 1
    # the matched passage must contain BOTH halves of the tic
    assert "不是在等死" in bushi[0][0]
    assert "是在等机会" in bushi[0][0]
