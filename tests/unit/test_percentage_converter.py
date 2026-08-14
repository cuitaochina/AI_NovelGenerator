# -*- coding: utf-8 -*-
"""FIX 97: deterministic percentage-to-classical converter tests."""
import re
import sys
sys.path.insert(0, ".")
from novel_generator.quality_loop_controller import QualityLoopController


def test_pct_converter_basic():
    f = QualityLoopController._num_to_chinese_classical
    assert f(57) == "五成七"
    assert f(75) == "七成五"
    assert f(90) == "九成"
    assert f(100) == "十成"
    assert f(0) == "无"
    assert f(0.5) == "不足一成"
    assert f(12) == "一成二"
    assert f(30) == "三成"


def test_sanitizer_converts_percentages():
    text = "灵韵负荷57%，超过75%骨裂会扩散，超过90%共振。"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    assert count > 0, f"expected replacements, got {count}"
    remaining = re.findall(r"\d+\.?\d*\s*%", cleaned)
    assert len(remaining) == 0, f"percentages remain: {remaining}"
    assert "五成七" in cleaned
    assert "七成五" in cleaned
    assert "九成" in cleaned


def test_sanitizer_preserves_classical_panels():
    """Classical-unit panels must pass through unchanged (besides pct)."""
    text = "感应等级：三阶（共振源锁定中）\n目标方位：西北偏北·距您约四百二十丈"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    assert "感应等级" in cleaned
    assert "距您约" in cleaned
    assert "四百二十丈" in cleaned


def test_sanitizer_catches_dataflow():
    text = "数据流正在传输"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    assert "数据流" not in cleaned
    assert count > 0


def test_sanitizer_no_false_rewrite_on_classical_numbers():
    """Classical numbers like 三千丈 must not be rewritten."""
    text = "距离约三千丈，一旬可到"
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    assert "三千丈" in cleaned


def test_ch11_like_content_cleared():
    """Simulated ch11 panel must have zero percentages after sanitize."""
    text = (
        "宿主状态：灵韵负荷57%（较昨日+4%）\n"
        "解析进度：12%……23%……\n"
        "同源匹配度：67%（高度关联）"
    )
    cleaned, count = QualityLoopController._sanitize_external_track_terms(text)
    remaining = re.findall(r"\d+\.?\d*\s*%", cleaned)
    assert len(remaining) == 0, f"percentages remain: {remaining}"
    assert count >= 5
