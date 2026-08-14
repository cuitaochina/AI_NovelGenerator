# -*- coding: utf-8 -*-
"""Regression: extract_blueprint_beats dropped the real ## 6. narrative beats
because its regex (^\s*{b}[：:]) didn't match the list-item prefix used by real
blueprints (- 开场：). It returned 0 beats and the scene splitter fell back to a
broken marker search that fed the model META descriptions (核心功能 / 紧张感曲线)
instead of section 6's opening/conflict/foreshadow. This is the root cause of
the blueprint-deviation exposed by the GLM-vs-DeepSeek A/B (ch14 draft opened
at 浊水河 despite the blueprint specifying 京城皇家档案库)."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


# Real-format blueprint (list-item prefix on every beat, as wxhyj uses).
_REAL_BP = """\
第14章 - 测试
## 1. 基础元信息
- 核心功能：引入"川灵吞墨"事件作为案件切入外衣，并在结尾处转化为政治筹码。
- 出场角色：秦昭野、顾砚秋
## 2. 张力与冲突
- 紧张感曲线：铺垫（诡异现场氛围）→ 爬升（假说对立浮现）→ 爆发（学术碾压）
## 6. 剧情精要
- 开场：
  京城皇家档案库深处，寅时末刻。守阁老吏提灯巡视天字号库房，发现文字凭空蒸发，呈现"放射状墨晕"。
- 发展：
  秦昭野入场，提出"近期蓄意破坏"假说。顾砚秋已在库中，两人路径意外交汇。
- 高潮：
  顾砚秋用考据学击穿秦昭野假说，质问"拨弄命数与独裁执笔者何异"。
- 收尾：
  封库令威胁降临，临时合作被迫成型。
## 7. 执行要点
- 注意事项：本章为顾砚秋主场入场。
"""


class SceneSplitBlueprintBeatsRegression(unittest.TestCase):
    def test_real_blueprint_yields_four_ordered_beats(self):
        from novel_generator.chapter import extract_blueprint_beats
        beats = extract_blueprint_beats(_REAL_BP)
        self.assertEqual([b["label"] for b in beats], ["开场", "发展", "高潮", "收尾"],
                         "must extract the 4 ordered narrative beats, not 0")

    def test_opening_scene_carries_real_location_not_meta(self):
        """The bug fed the model a META blurb ('引入川灵吞墨事件') as scene 1.
        After the fix, scene 1 must carry the actual opening location."""
        from novel_generator.chapter import _split_blueprint_into_scenes
        scenes = _split_blueprint_into_scenes(_REAL_BP, 4)
        self.assertEqual(len(scenes), 4)
        opening = scenes[0]
        self.assertEqual(opening["label"], "开场")
        # the REAL opening location must be present, not the meta function line
        self.assertIn("皇家档案库", opening["content"],
                      "scene 1 must carry the blueprint-specified opening location")
        self.assertNotIn("核心功能", opening["content"],
                         "scene 1 must not be the meta 核心功能 description")

    def test_high_and_ending_beats_present(self):
        from novel_generator.chapter import _split_blueprint_into_scenes
        scenes = _split_blueprint_into_scenes(_REAL_BP, 4)
        labels = [s["label"] for s in scenes]
        self.assertIn("高潮", labels)
        self.assertIn("收尾", labels)
        climax = next(s for s in scenes if s["label"] == "高潮")
        self.assertIn("拨弄命数", climax["content"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
