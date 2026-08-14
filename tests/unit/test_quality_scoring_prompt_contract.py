from __future__ import annotations

from chapter_quality_analyzer import LLMSemanticScorer


def test_contextual_scoring_prompt_enforces_json_only_output() -> None:
    prompt = LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT

    assert "只允许输出一个JSON对象" in prompt
    assert "禁止Markdown代码块" in prompt
    assert "所有评分字段必须是0-10之间的数字" in prompt


def test_contextual_scoring_prompt_checks_continuity_costs() -> None:
    prompt = LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT

    # FIX-124: continuity-cost checks survive the strict-auditor rewrite.
    assert "代价/伤势/关系变化被无解释重置" in prompt
    assert "强制扣分项" in prompt


def test_plain_scoring_prompt_checks_continuity_and_actionability() -> None:
    prompt = LLMSemanticScorer.SCORING_PROMPT

    assert "已付出的代价/伤势/误会是否延续" in prompt
    assert "只抛新信息不承接旧问题（连续性断裂）" in prompt
    assert "不得用'加强/优化'等空话" in prompt


def test_contextual_scoring_prompt_anchors_average_at_7_not_9() -> None:
    # FIX-124: the old prompt anchored "合格" at 7.5-8.0 and "优秀" at 8.0-8.5,
    # which the LLM ignored and gave 8.5-9.8 to every chapter. The new prompt
    # must explicitly anchor "绝大多数章节应落在这里" at 7.0-7.9, not 8.x.
    prompt = LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT

    assert "7.0-7.9" in prompt
    assert "绝大多数章节应落在这里" in prompt


def test_contextual_scoring_prompt_requires_anti_sycophancy_framing() -> None:
    # FIX-124: the old prompt used "升维式" (elevation) framing and a Bonus
    # section that acted as sycophancy cues. The new prompt must frame the
    # scorer as a strict auditor that assumes flaws, not a cheerleader.
    prompt = LLMSemanticScorer.SCORING_PROMPT_WITH_CONTEXT

    assert "升维式" not in prompt
    assert "加分项" not in prompt
    assert "Bonus" not in prompt
    assert "假设这章大概率有问题" in prompt
    assert "审计" in prompt


def test_plain_scoring_prompt_requires_anti_sycophancy_framing() -> None:
    prompt = LLMSemanticScorer.SCORING_PROMPT

    assert "升维式" not in prompt
    assert "加分项" not in prompt
    assert "Bonus" not in prompt
    assert "假设这章大概率有问题" in prompt
