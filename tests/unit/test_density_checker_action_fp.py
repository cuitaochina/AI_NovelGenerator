# -*- coding: utf-8 -*-
"""FIX-82: DensityChecker must not flag protagonist action/narration paragraphs
as "纯描写堆砌" filler.

The old code hardcoded surnames (萧/陈/林) from a DIFFERENT novel and a tiny
verb set (走/跑/打/挥/踏/飞). Any >100-char paragraph about this novel's
protagonist (秦昭野/孟獠) that used richer verbs (知道/盯着/传导/渗流) was
misclassified as pure description. This caused 38 false positives across 14
chapters, polluting the quality-loop filler signal.

Fix: drop the novel-specific surname list and broaden the action/narration
verb set so protagonist-driven paragraphs are recognised.
"""
from novel_generator.density_checker import DensityChecker


def _types(para):
    return [t for t, _ in DensityChecker()._check_paragraph(para)]


# Real paragraph (ch9 para121) padded to >100 chars, protagonist-driven, no
# 他/萧/陈/林 and no basic verb (走跑打挥踏飞).
_FP_PARA = (
    "拓本第二页是一幅更完整的碑刻纹路拓印。线条蜿蜒曲折，粗细变化间有一种韵律，"
    "不像是人工凿刻，更像是碑面本身在某种力量作用下自然生成的纹路。"
    "秦昭野盯着这些线条看了三息，冰麻感从指尖扩散到手腕，然后停住，不再向上。"
)


class TestDensityCheckerActionNotFiller:
    def test_real_flagged_para_now_passes(self):
        assert len(_FP_PARA) > 100
        assert "纯描写堆砌" not in _types(_FP_PARA), f"false positive: {_FP_PARA[:30]}"

    def test_protagonist_named_without_pronoun(self):
        para = "秦昭野将残页收入怀中，指尖触到纸面的瞬间，一股微弱的暖意顺着掌心蔓延开来，他闭上眼感受了片刻，周遭的气息缓缓归于沉寂。" * 2
        assert "纯描写堆砌" not in _types(para)

    def test_broad_verb_coverage(self):
        # Multi-char verbs + safe single-char action verbs recognised.
        for verb in ["知道", "盯着", "传导", "渗流", "凝视", "感受", "发现",
                     "斩", "刺", "退", "抓", "握", "举", "推", "拉"]:
            para = f"残石在掌心微微发烫，秦昭野{verb}着这股变化，周身经脉随之震颤了一瞬，余韵久久不散。" * 3
            assert "纯描写堆砌" not in _types(para), f"verb {verb} flagged as filler"

    def test_pure_atmosphere_still_flagged(self):
        para = "天边的云层厚重而低垂，远处山峦的轮廓模糊不清，风从旷野尽头缓缓吹来，带着泥土与枯草的气息，久久不散。" * 3
        assert "纯描写堆砌" in _types(para)

    def test_dialogue_not_flagged(self):
        para = "「你且退下，此事我自有计较」语气平静却不容置疑，众人闻言不敢再劝，纷纷低头退至两侧。" * 3
        assert "纯描写堆砌" not in _types(para)
