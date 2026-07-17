"""Tests for FIX-H: deterministic intensifier-frequency cap.

Verifies cap_intensifier_frequency reduces overused intensifiers (死死/彻底/etc.)
that the rewrite loop re-produces every iteration despite the critic demanding
dedup. See quality_loop_controller.cap_intensifier_frequency.
"""
from novel_generator.quality_loop_controller import cap_intensifier_frequency

# Filler is a neutral sentence; repeated enough to exceed the 500-CJK-char
# floor so the function actually processes the content.
_FILLER = "秦昭野站在寒塬分档阁的石阶下，冷风裹着碎冰灌入袖中，指尖冻得发僵。"


def _make_content(word: str, word_count: int, total_chars: int = 5000) -> str:
    """Build a string >= total_chars with `word` appearing `word_count` times
    interspersed in diverse filler sentences."""
    parts = []
    placed = 0
    while len("".join(parts)) < total_chars:
        if placed < word_count:
            parts.append(word + _FILLER)
            placed += 1
        else:
            parts.append(_FILLER)
    return "".join(parts)


class TestCapIntensifierFrequency:
    def test_short_text_unchanged(self):
        """Text under 500 CJK chars is returned as-is."""
        text = "死死" * 10
        cleaned, capped = cap_intensifier_frequency(text)
        assert cleaned == text
        assert capped == {}

    def test_caps_excess_sisi(self):
        """死死 over cap should be reduced, keeping the first N."""
        text = _make_content("死死", 20)
        cleaned, capped = cap_intensifier_frequency(text)
        assert "死死" in capped
        assert cleaned.count("死死") < text.count("死死")
        assert cleaned.count("死死") >= 2

    def test_caps_excess_chedi(self):
        text = _make_content("彻底", 15)
        cleaned, capped = cap_intensifier_frequency(text)
        assert "彻底" in capped
        assert cleaned.count("彻底") < text.count("彻底")

    def test_no_change_when_under_cap(self):
        """Text with only 2 occurrences of each word should be unchanged."""
        text = _make_content("死死", 2)
        cleaned, capped = cap_intensifier_frequency(text)
        assert "死死" not in capped

    def test_idempotent(self):
        """Running twice should not change the result further."""
        text = _make_content("死死", 20)
        cleaned1, _ = cap_intensifier_frequency(text)
        cleaned2, capped2 = cap_intensifier_frequency(cleaned1)
        assert cleaned2 == cleaned1
        assert capped2 == {}

    def test_does_not_lose_content(self):
        """Cleaned text should be similar length (synonyms are 2-5 chars)."""
        text = _make_content("死死", 20)
        cleaned, _ = cap_intensifier_frequency(text)
        assert abs(len(cleaned) - len(text)) < len(text) * 0.05

    def test_clean_chapter_unaffected(self):
        """A chapter with diverse vocabulary should have no caps."""
        diverse = ("秦昭野握紧刀柄，寒风刺骨。灵气流转，经脉嗡鸣。" * 50)
        cleaned, capped = cap_intensifier_frequency(diverse)
        assert capped == {}
        assert cleaned == diverse
