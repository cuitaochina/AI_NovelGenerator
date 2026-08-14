# -*- coding: utf-8 -*-
"""Round-20 regression: chapter length discipline. The word count guide must
not say '不是天花板' (which actively encouraged overshoot to 2-4x target).
Top-tier web novels are TIGHT; the guide must enforce the ceiling.

Evidence: generated chapters hit 8K-23K CJK chars against a 6000 target. Drafts
were ~4-8K (close to target), so the quality loop's iterative expansion was the
primary bloat mechanism — addressed by score caps + escalated compress directives.
"""
import pathlib

import pytest

CHAPTER_PY = pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "chapter.py"
QLC_PY = pathlib.Path(__file__).resolve().parents[2] / "novel_generator" / "quality_loop_controller.py"


@pytest.mark.unit
def test_word_count_guide_no_longer_says_not_a_ceiling():
    """The old guide said '这是你要努力达到的目标，不是天花板' which made the
    LLM treat the target as a floor, producing 2-4x overshoot."""
    src = CHAPTER_PY.read_text(encoding="utf-8")
    assert "不是天花板" not in src, "the overshoot-encouraging phrase must be gone"


@pytest.mark.unit
def test_word_count_guide_uses_discipline_framing():
    src = CHAPTER_PY.read_text(encoding="utf-8")
    assert "字数纪律" in src
    assert "追更级章节标准" in src
    # Must instruct to CUT when over, not just label as 'redundant rendering'
    assert "必须删减" in src or "删减至区间内" in src


@pytest.mark.unit
def test_word_count_guide_keeps_floor_protection():
    """The floor (min length) protection must remain — we don't want chapters
    that are too short either."""
    src = CHAPTER_PY.read_text(encoding="utf-8")
    assert "内容地板" in src


@pytest.mark.unit
def test_quality_loop_has_length_overshoot_cap():
    """The quality loop must penalize bloated content via a score cap, so
    iterative expansion doesn't win best_content on raw score alone."""
    src = QLC_PY.read_text(encoding="utf-8")
    assert "_length_overshoot" in src
    assert "Round-20d" in src
    # Both graduated caps must exist
    assert "overall_score = min(overall_score, 6.0)" in src  # severe (>=1.5x)
    assert "overall_score = min(overall_score, 7.5)" in src  # mild


@pytest.mark.unit
def test_rewrite_chapter_compress_escalates():
    """The rewrite path must escalate its compress directive by overshoot
    severity, not use a single weak '请同时压缩' line."""
    src = QLC_PY.read_text(encoding="utf-8")
    assert "严重超长" in src
    assert "_over_ratio" in src
    # Must anchor to target length, not chop below floor (over-shrink
    # triggers content-shrink discard, wasting iterations).
    assert "不要压缩过头" in src or "删冗余而非砍剧情" in src
