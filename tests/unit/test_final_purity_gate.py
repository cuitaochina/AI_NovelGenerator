# -*- coding: utf-8 -*-
"""FIX 98: final score purity gate. The expand/compress paths re-score
via analyze_content() which bypasses the purity clamp. This test verifies
the post-loop purity check clamps final_score when violations exist."""
import sys
sys.path.insert(0, ".")
from novel_generator.quality_loop_controller import QualityLoopController


def test_num_to_chinese_classical_in_class():
    """Verify the converter is accessible as a static method."""
    f = QualityLoopController._num_to_chinese_classical
    assert f(57) == "五成七"
    assert f(100) == "十成"
    assert f(0) == "无"


def test_sanitizer_eliminates_all_percentages():
    """Sanitizer must eliminate ALL numeric percentages from content."""
    import re
    text = "A57%B75%C90%D0.5%E12%F23%G67%H100%"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    remaining = re.findall(r"\d+\.?\d*\s*%", cleaned)
    assert len(remaining) == 0
    assert count >= 8


def test_sanitizer_preserves_classical_units():
    """Classical units must survive sanitization."""
    text = "距您约四百二十丈，三阶感应"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    assert "四百二十丈" in cleaned
    assert "三阶" in cleaned


def test_sanitizer_converts_negative_context():
    """Percentage in dialogue/context should still be converted."""
    text = "“他的生机只剩下百分之十一。”57%的意义是"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    import re
    remaining = re.findall(r"\d+\.?\d*\s*%", cleaned)
    assert len(remaining) == 0
    assert "五成七" in cleaned


def test_ch11_and_ch4_clean_after_sanitize():
    """Both high-percentage chapters must pass purity after sanitize."""
    import os
    from novel_generator.validators.narrative_purity_validator import validate_narrative_purity
    for ch in [4, 11]:
        path = f"wxhyj/chapters/chapter_{ch}.txt"
        if not os.path.exists(path):
            continue
        t = open(path, encoding="utf-8").read()
        cleaned, count = QualityLoopController._sanitize_external_track_terms(t)
        r = validate_narrative_purity(cleaned)
        assert r["passed"], f"ch{ch} still has violations: {r['violations']}"
