# -*- coding: utf-8 -*-
"""Regression: scene-split max_scenes truncated blueprint beats. ch14 has 4
beats (开场/发展/高潮/收尾) but word_number=4000 -> base scene count 3, and
_split_blueprint_into_scenes[:max_scenes] silently DROPPED the 收尾 beat -- so
the S-level ending (封库令 climax) was never generated and every delivered
draft ended abruptly at the climax 对峙. _resolve_scene_count must floor the
count at the blueprint's beat count so the 收尾 scene is always generated."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


# Real-format blueprint with exactly 4 ordered beats (the ch14 shape).
_BP_4BEATS = """\
第14章 - 测试
## 6. 剧情精要
- 开场：
  京城皇家档案库深处，寅时末刻。守阁老吏提灯巡视天字号库房，发现文字凭空蒸发。
- 发展：
  秦昭野入场，提出近期蓄意破坏假说。顾砚秋已在库中，两人路径意外交汇。
- 高潮：
  顾砚秋用考据学击穿秦昭野假说。
- 收尾：
  守阁老吏惊惶来报，某重臣起草"封库祭山"奏折，迫使两人合作。
## 7. 执行要点
- 注意：本章为顾砚秋主场入场。
"""

_BP_3BEATS = """\
## 6. 剧情精要
- 开场：档案馆异变。
- 高潮：顾砚秋击穿假说。
- 收尾：合作成型。
"""


class ResolveSceneCountRegression(unittest.TestCase):
    def test_four_beat_blueprint_not_truncated_at_4000_words(self):
        """THE bug: 4 beats but 4000 words -> base 3 -> 收尾 dropped. After
        the fix, 4 beats must yield 4 scenes so the ending is generated."""
        from novel_generator.chapter import _resolve_scene_count
        self.assertEqual(_resolve_scene_count(4000, _BP_4BEATS), 4)

    def test_capped_at_5(self):
        from novel_generator.chapter import _resolve_scene_count
        # 6 beats should cap at 5, not grow unbounded
        bp = _BP_4BEATS.replace("## 7", "- 转折：x\n- 节点2：y\n## 7")
        # that only adds 2 more if they parse as beats; build explicitly instead
        bp6 = "## 6. 剧情精要\n"
        for i, b in enumerate(["开场", "发展", "高潮", "转折", "节点", "收尾"]):
            bp6 += f"- {b}：内容{i}。\n"
        n = _resolve_scene_count(6000, bp6)
        self.assertLessEqual(n, 5)

    def test_three_beat_blueprint_at_4000_stays_three(self):
        from novel_generator.chapter import _resolve_scene_count
        # 3 beats, base 3 -> 3 (no inflation)
        self.assertEqual(_resolve_scene_count(4000, _BP_3BEATS), 3)

    def test_no_blueprint_falls_back_to_base(self):
        from novel_generator.chapter import _resolve_scene_count
        # empty/no-beat blueprint -> base count, no crash
        self.assertEqual(_resolve_scene_count(4000, ""), 3)
        self.assertEqual(_resolve_scene_count(6000, "no beats here"), 4)
        self.assertEqual(_resolve_scene_count(10000, "no beats here"), 5)

    def test_real_ch14_blueprint_yields_four_scenes_with_ending(self):
        """End-to-end of the helper against the REAL wxhyj ch14 blueprint."""
        bp_path = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "wxhyj", "chapter_blueprints", "chapter_14.txt",
        )
        if not os.path.exists(bp_path):
            self.skipTest("wxhyj ch14 blueprint not present")
        from novel_generator.chapter import _resolve_scene_count, _split_blueprint_into_scenes
        bp = open(bp_path, encoding="utf-8").read()
        n = _resolve_scene_count(4000, bp)
        self.assertEqual(n, 4, "ch14 (4 beats) must yield 4 scenes at 4000 words")
        scenes = _split_blueprint_into_scenes(bp, n)
        labels = [s["label"] for s in scenes]
        self.assertIn("收尾", labels, "the 收尾 scene (封库令) must not be dropped")
        ending = next(s for s in scenes if s["label"] == "收尾")
        self.assertTrue(
            "封库" in ending["content"] or "祭山" in ending["content"],
            "the ending scene must carry the 封库令 climax content",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
