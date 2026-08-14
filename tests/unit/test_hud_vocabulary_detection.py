# FIX 71/85: HUD/cyberpunk vocabulary detector.
# FIX-85: 共振源/应答模式/持续回响模式/活跃度/置信度 are cultivation-ambiguous
# and were demoted from always-flag to warn-only (3+ occurrences).
# NARRATIVE_PURITY_INSTRUCTION explicitly bans 共振源/应答模式/脉冲/波形/频率/信号
# etc., but the heuristic detector (_MODERN_VOCAB_WORDS/_MODERN_VOCAB_WARN) did not
# include them. Chapter 10 had 72 HUD violations (脉冲=33, 共振=14, 共振源=10)
# that were completely undetected by the quality loop, so no rewrite was triggered.
from novel_generator.quality_loop_controller import detect_modern_vocabulary


def test_detect_resonance_source_at_threshold():
    # FIX-85: 共振源 is cultivation-ambiguous, so it is warn-only (3+ uses).
    v = detect_modern_vocabulary("共振源 共振源 共振源")
    assert "共振源" in v
    assert v["共振源"] == 3


def test_detect_resonance_source_below_threshold():
    v = detect_modern_vocabulary("残碑共振源活跃")
    assert "共振源" not in v


def test_detect_response_mode_at_threshold():
    # FIX-85: 应答模式 is cultivation-ambiguous, warn-only at 3+ uses.
    v = detect_modern_vocabulary("应答模式 应答模式 应答模式")
    assert "应答模式" in v


def test_detect_pulse_below_threshold():
    # Single-word terms need 3+ occurrences
    v = detect_modern_vocabulary("脉冲一次")
    assert "脉冲" not in v


def test_detect_pulse_at_threshold():
    v = detect_modern_vocabulary("脉冲 脉冲 脉冲")
    assert "脉冲" in v
    assert v["脉冲"] == 3


def test_detect_resonance_single_below_threshold():
    v = detect_modern_vocabulary("共振了一次")
    assert "共振" not in v


def test_detect_resonance_single_at_threshold():
    v = detect_modern_vocabulary("共振 共振 共振")
    assert "共振" in v


def test_detect_frequency_waveform_signal():
    v = detect_modern_vocabulary("频率 频率 频率 波形 波形 波形 信号 信号 信号")
    assert "频率" in v
    assert "波形" in v
    assert "信号" in v


def test_classical_distance_terms_not_flagged():
    # FIX-94b: 目标方位/距您约 are classical-vocabulary terms used in diegetic
    # system panels (丈/息 units), not game-UI vocabulary. They must NOT be flagged.
    v = detect_modern_vocabulary("目标方位西北 距您约四百丈")
    assert "目标方位" not in v
    assert "距您约" not in v


def test_no_false_positive_clean_text():
    v = detect_modern_vocabulary("他静静地看着月光洒落在庭院里，心中一片空明。")
    assert v == {}


def test_ch10_like_content_detected():
    # Simulates the pattern from ch10: heavy HUD vocabulary
    content = "脉冲 脉冲 共振 共振 共振源 应答模式 活跃度 置信度" * 3
    v = detect_modern_vocabulary(content)
    assert "脉冲" in v
    assert "共振" in v
    assert "共振源" in v
    assert "应答模式" in v
    assert "活跃度" in v
    assert "置信度" in v


def test_existing_terms_still_work():
    # Regression: previously-detected terms still work
    v = detect_modern_vocabulary("核心爆发力")
    assert "核心爆发力" in v
