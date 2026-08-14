# -*- coding: utf-8 -*-
"""Regression test for FIX-A: persist rejected best on hard gate block."""
import sys, os, io, shutil, tempfile, importlib.util

sys.path.insert(0, r"D:\AI_NovelGenerator")
sys.path.insert(0, r"D:\AI_NovelGenerator\novel_generator")

import unittest


class FixARejectedBestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fixa_test_")
        self.chapters = os.path.join(self.tmp, "chapters")
        os.makedirs(self.chapters, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _stub(self):
        from novel_generator.quality_loop_controller import QualityLoopController
        class Stub:
            novel_path = self.tmp
        return QualityLoopController, Stub()

    def test_writes_sidecar_on_blocked_status(self):
        QC, stub = self._stub()
        QC._persist_rejected_best(
            stub, 25, "chapter body content here", 6.72, 9,
            "hard_gate_blocked", ["hard_gate_llm_consistency"],
        )
        out = os.path.join(self.chapters, "chapter_25.txt.quality_rejected_best.md")
        self.assertTrue(os.path.exists(out))
        text = io.open(out, "r", encoding="utf-8").read()
        self.assertIn("6.72", text)
        self.assertIn("hard_gate_blocked", text)
        self.assertIn("chapter body content here", text)
        self.assertIn("hard_gate_llm_consistency", text)

    def test_skips_empty_content(self):
        QC, stub = self._stub()
        QC._persist_rejected_best(
            stub, 99, "", 4.0, 3, "hard_rejected", [],
        )
        out = os.path.join(self.chapters, "chapter_99.txt.quality_rejected_best.md")
        self.assertFalse(os.path.exists(out))

    def test_creates_chapters_dir_if_missing(self):
        QC, stub = self._stub()
        shutil.rmtree(self.chapters)  # remove chapters dir
        QC._persist_rejected_best(
            stub, 7, "body", 5.0, 5, "hard_rejected", ["x"],
        )
        out = os.path.join(self.chapters, "chapter_7.txt.quality_rejected_best.md")
        self.assertTrue(os.path.exists(out))

    def test_overwrites_existing_sidecar(self):
        QC, stub = self._stub()
        out = os.path.join(self.chapters, "chapter_5.txt.quality_rejected_best.md")
        io.open(out, "w", encoding="utf-8").write("OLD")
        QC._persist_rejected_best(
            stub, 5, "NEW BODY", 6.0, 4, "hard_gate_blocked", [],
        )
        text = io.open(out, "r", encoding="utf-8").read()
        self.assertIn("NEW BODY", text)
        self.assertNotIn("OLD", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)