"""R41 contract tests: style exemplar dimensions.

The exemplar bank (STYLE_EXEMPLARS) currently covers 2 dimensions (event density,
diegetic feedback). R41 adds two more (chapter-end hook payoff, non-cardboard
adversary) because single-source ch1 exemplars cap the achievable voice. These
tests lock in the 4-dimension coverage and that each dimension carries its
teaching framing.
"""
from __future__ import annotations

from prompts.style_exemplars import STYLE_EXEMPLARS


def test_exemplars_present_and_substantial():
    assert isinstance(STYLE_EXEMPLARS, str)
    assert len(STYLE_EXEMPLARS) > 800


def test_all_four_dimension_anchors_present():
    # dimension anchors introduced across Rxx rounds; 4 is the R41 floor.
    a = STYLE_EXEMPLARS.count("锚 A")
    b = STYLE_EXEMPLARS.count("锚 B")
    c = STYLE_EXEMPLARS.count("锚 C")
    d = STYLE_EXEMPLARS.count("锚 D")
    assert a >= 1 and b >= 1 and c >= 1 and d >= 1, (a, b, c, d)


def test_hook_payoff_dimension_present():
    # R41: chapter-end hook / payoff delivery.
    assert "钩子" in STYLE_EXEMPLARS or "章末" in STYLE_EXEMPLARS


def test_adversary_dimension_present():
    # R41: non-cardboard adversary with own logic.
    assert "对手" in STYLE_EXEMPLARS or "反派" in STYLE_EXEMPLARS


def test_diegetic_dimension_preserved():
    # Existing dimension must remain after the addition.
    assert "体感" in STYLE_EXEMPLARS


def test_teaching_framing_on_each_anchor():
    # Every anchor must carry its own teaching note so the model learns the
    # mechanism, not the prose.
    for label in ("锚 A", "锚 B", "锚 C", "锚 D"):
        # the label block runs until the next label or a sample; ensure a
        # non-trivial teaching preamble precedes the quoted text.
        idx = STYLE_EXEMPLARS.find(label)
        assert idx >= 0, label
        head = STYLE_EXEMPLARS[idx:idx + 120]
        assert "注意" in head or "学习" in head or "示范" in head
