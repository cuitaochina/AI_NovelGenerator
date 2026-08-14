# -*- coding: utf-8 -*-
"""Regression: BeatGuard in generate_chapter_draft referenced raw_bp (defined
in a sibling function -> NameError every call -> narrative-beat check silently
dead since it was added). Verifies the guard helpers work on a blueprint
loaded from disk the same way the fixed code path loads it, and that a draft
dropping the required anchor tokens is flagged (so the now-live guard would
have caught the wxhyj ch14 deviation the A/B exposed)."""
import os, sys, unittest

sys.path.insert(0, os.path.abspath("."))


class BeatGuardScopeRegression(unittest.TestCase):
    def test_blueprint_loaded_from_disk_yields_verifiable_beats(self):
        """Mirrors the fixed code path: read blueprint text from disk, then
        extract_narrative_beats. Anchors must be quoted terms to register."""
        from novel_generator.blueprint_beat_guard import (
            extract_narrative_beats, detect_missing_beats, missing_beat_summary,
        )
        bp = (
            "## 6. 剧情精要\n"
            "高潮：主角在档案库当场识破系统性抹除，关键证据呈现\"放射状墨晕\"。\n"
            "收尾：封库令危机逼近，主角拿到入场口述记录。\n"
            "\n"
            "## 4. 伏笔与信息差\n"
            "本章植入伏笔：守阁老吏提到\"先帝初年\"后突然噤声。\n"
        )
        beats = extract_narrative_beats(bp)
        self.assertTrue(beats, "blueprint with quoted anchors should yield beats")
        # collect the registered anchor tokens
        toks = {t for b in beats for t in b.key_tokens}
        self.assertIn("放射状墨晕", toks)
        self.assertIn("先帝初年", toks)

        # draft dropping ALL anchors -> must be flagged missing
        draft_missing = "这是一段正文，完全没有提到任何验收锚词，全是水文。"
        missing = detect_missing_beats(draft_missing, beats)
        self.assertEqual(len(missing), len(beats), "all beats should be missing")
        summary = missing_beat_summary(missing)
        self.assertIn("放射状墨晕", summary)

    def test_draft_with_anchor_tokens_passes_guard(self):
        from novel_generator.blueprint_beat_guard import (
            extract_narrative_beats, detect_missing_beats,
        )
        bp = (
            "## 6. 剧情精要\n"
            "高潮：主角凝视\"放射状墨晕\"，识破系统性抹除。\n"
        )
        beats = extract_narrative_beats(bp)
        self.assertTrue(beats)
        draft_ok = "主角凝视档案上的放射状墨晕，终于识破了这场系统性抹除。"
        missing = detect_missing_beats(draft_ok, beats)
        self.assertFalse(missing, "draft with the anchor token should pass")

    def test_no_rawbp_nameerror_in_generate_chapter_draft_source(self):
        """Static guard: generate_chapter_draft must no longer reference the
        out-of-scope `raw_bp` in its beat-guard block. The original bug was
        a cross-function NameError; this catches a regression cheaply."""
        path = os.path.join(
            os.path.dirname(__file__), "..", "..",
            "novel_generator", "chapter.py",
        )
        src = open(path, encoding="utf-8").read()
        # split out generate_chapter_draft's body only
        start = src.index("def generate_chapter_draft(")
        end = src.index("def generate_chapter_with_precise_word_count(", start)
        body = src[start:end]
        # the beat-guard block must load its own blueprint, not raw_bp
        self.assertIn("_guard_bp", body, "beat-guard must load its own blueprint var")
        self.assertNotIn(
            "_extract_beats(raw_bp)", body,
            "generate_chapter_draft must not reference out-of-scope raw_bp",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
