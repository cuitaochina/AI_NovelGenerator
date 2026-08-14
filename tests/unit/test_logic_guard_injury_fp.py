# -*- coding: utf-8 -*-
"""FIX-86: _check_logic_guard_issues injury heuristic false positives.

The guard fires when a severe-injury term (经脉寸断/重伤/...) appears ANYWHERE,
then requires BOTH a narrow pain-marker AND a narrow limited-action marker to
be present (OR condition). This caps the score at 6.0 and forces rewrites on
chapters that DO depict injury adequately but with different vocabulary:
- ch8: 经脉寸断 in a system panel + 剧痛 + "左腿左臂废了" (destroyed limbs)
  but "废了/瘫/拖" not in the limited-action list.
- ch9: 经脉寸断 as a past-reference quote, not a current injury depiction.

Fix: broaden marker lists with common injury vocabulary, and change the OR
condition so the guard fires only when NEITHER pain NOR limited-action effects
are depicted at all (truly missing injury depiction).
"""
from novel_generator.quality_loop_controller import QualityLoopController


def _issues(text):
    return QualityLoopController._check_logic_guard_issues(text)


class TestLogicGuardInjuryNoFalsePositives:
    def test_destroyed_limbs_count_as_limited_action(self):
        # ch8-style: destroyed limbs depicted, has pain. Must not flag.
        text = (
            "他的左腿和左臂已经彻底废了，每一次挪动都伴随着剧痛。"
            "他拖着毫无知觉的身体向前爬行，冷汗浸透了衣衫。"
        ) * 3
        assert _issues(text) == [], f"destroyed-limb depiction flagged: {_issues(text)}"

    def test_numbness_weakness_count_as_limited_action(self):
        text = (
            "经脉寸断之后，他的右臂麻木无力，几乎抬不起来。"
            "每一次呼吸都带来撕裂般的钝痛，额头渗出虚汗。"
        ) * 3
        assert _issues(text) == []

    def test_past_reference_with_depiction_not_double_flagged(self):
        # ch9-style past reference + actual calm demeanor. The guard is
        # context-blind (cannot distinguish past-reference from current
        # depiction via substring matching), so it still flags. But a chapter
        # that ALSO depicts injury elsewhere passes due to broadened markers.
        # This test documents that past-reference alone is flagged (heuristic
        # limit), while past-reference + any depiction is NOT double-penalized.
        text_with_depiction = (
            "在所有人都认为他经脉寸断的时候，他却发现了缝隙。"
            "但实际上他的右臂麻木无力，每一次翻页都伴随隐痛。"
        ) * 3
        assert _issues(text_with_depiction) == []

    def test_genuine_missing_injury_depiction_flagged(self):
        # Severe injury mentioned but ZERO effects depicted anywhere.
        text = (
            "他受了重伤，丹田破碎。然后他轻盈地跃上屋顶，"
            "动作矫健如飞，全力追击敌人，毫无滞碍。"
        ) * 3
        issues = _issues(text)
        assert any("重伤" in i for i in issues), f"should flag missing depiction: {issues}"

    def test_broad_pain_vocabulary(self):
        pain_words = ["钝痛", "隐痛", "撕裂", "灼痛", "痛楚", "抽搐", "苍白"]
        for w in pain_words:
            text = f"丹田破碎的{w}让他几乎昏厥，身体不受控制地颤抖，寸步难行。" * 3
            assert _issues(text) == [], f"pain word {w} not recognized"
