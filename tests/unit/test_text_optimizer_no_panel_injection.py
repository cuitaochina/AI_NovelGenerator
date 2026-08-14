"""Regression tests for the text_optimizer no-mechanism-lock fix.

Covers three behaviors introduced by P0-a / P0-b:
1. The 系统机制 dimension instruction no longer tells the LLM to ADD
   system panels (P0-a).
2. _load_no_mechanism_lock returns a non-empty lock block when the
   chapter blueprint says 无新增机制, and "" otherwise (P0-b).
3. _construct_optimization_prompt appends the lock block into the
   final prompt when one is supplied (P0-b).

We avoid touching the network / config / LLM by constructing the
optimizer via __new__ and stubbing the heavy attributes.
"""
import os
import sys
import types
import unittest

ROOT = r"D:\AI_NovelGenerator"
NOVEL = r"D:\AI_NovelGenerator\wxhyj"
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "novel_generator"))

# Stub heavy modules the optimizer imports at module load time so we
# do not require a working LLM stack just to test prompt construction.
sys.modules.setdefault("chapter_quality_analyzer", types.ModuleType("chapter_quality_analyzer"))
sys.modules.setdefault("llm_adapters", types.ModuleType("llm_adapters"))
ca_stub = sys.modules["chapter_quality_analyzer"]
ca_stub.ChapterQualityAnalyzer = type("ChapterQualityAnalyzer", (), {"__init__": lambda self, *a, **k: None})

la_stub = sys.modules["llm_adapters"]
la_stub.create_llm_adapter = lambda *a, **k: None

# Now import the optimizer under test.
from novel_generator.text_optimizer import ChapterTextOptimizer  # noqa: E402


def _make_optimizer():
    """Build a ChapterTextOptimizer without running __init__ (which would
    try to read config.json and create a live LLM adapter)."""
    opt = ChapterTextOptimizer.__new__(ChapterTextOptimizer)
    opt.novel_path = type("P", (), {})()  # placeholder; tests set .parent attr manually
    return opt


class TestSystemMechanismInstructionText(unittest.TestCase):
    """P0-a: the 系统机制 instruction must NOT instruct the LLM to add
    panels. Source of the original bug."""

    def test_instruction_does_not_add_panels(self):
        # Reconstruct the specific_instructions table by calling the
        # prompt builder for the 系统机制 dimension and inspecting output.
        opt = _make_optimizer()
        prompt = opt._construct_optimization_prompt(
            content="测试正文。",
            dimension="系统机制",
            all_scores={},
            no_mechanism_lock="",
        )
        # The forbidden directive from the original bug.
        self.assertNotIn("增加系统提示", prompt)
        self.assertNotIn("增加系统提示/面板展示", prompt)
        # The new directive must be present.
        self.assertIn("禁止独立成段", prompt)


class TestLoadNoMechanismLock(unittest.TestCase):
    """P0-b: the lock loader mirrors chapter.py / quality_loop_controller."""

    def _write_blueprint(self, tmp_novel, mechanism_line):
        bp_dir = os.path.join(tmp_novel, "chapter_blueprints")
        os.makedirs(bp_dir, exist_ok=True)
        with open(os.path.join(bp_dir, "chapter_25.txt"), "w", encoding="utf-8") as fh:
            fh.write("章节：第25章\n")
            fh.write(mechanism_line + "\n")
            fh.write("其他内容\n")

    def test_lock_returned_when_blueprint_says_no_new_mechanism(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp_novel = os.path.join(tmp, "novel")
            os.makedirs(tmp_novel, exist_ok=True)
            self._write_blueprint(tmp_novel, "系统机制变化：无新增机制")
            opt = _make_optimizer()
            from pathlib import Path
            opt.novel_path = Path(tmp_novel)
            lock = opt._load_no_mechanism_lock(25)
            self.assertIsInstance(lock, str)
            self.assertGreater(len(lock), 20)
            self.assertIn("无新增机制", lock)
            self.assertIn("系统面板", lock)

    def test_empty_when_blueprint_allows_mechanisms(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp_novel = os.path.join(tmp, "novel")
            os.makedirs(tmp_novel, exist_ok=True)
            self._write_blueprint(tmp_novel, "系统机制变化：新增灵气感测")
            opt = _make_optimizer()
            from pathlib import Path
            opt.novel_path = Path(tmp_novel)
            lock = opt._load_no_mechanism_lock(25)
            self.assertEqual(lock, "")

    def test_empty_when_blueprint_missing(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            tmp_novel = os.path.join(tmp, "novel")
            os.makedirs(tmp_novel, exist_ok=True)
            # No chapter_blueprints dir at all.
            opt = _make_optimizer()
            from pathlib import Path
            opt.novel_path = Path(tmp_novel)
            lock = opt._load_no_mechanism_lock(25)
            self.assertEqual(lock, "")


class TestPromptAppendsLock(unittest.TestCase):
    """P0-b: the lock block must reach the LLM via the assembled prompt."""

    def test_lock_block_present_in_prompt(self):
        opt = _make_optimizer()
        lock = "【本章最高优先级硬约束·系统机制锁定】\n禁止任何系统面板。"
        prompt = opt._construct_optimization_prompt(
            content="正文。",
            dimension="情感张力",
            all_scores={},
            no_mechanism_lock=lock,
        )
        self.assertIn("禁止任何系统面板", prompt)

    def test_no_lock_block_when_empty(self):
        opt = _make_optimizer()
        prompt = opt._construct_optimization_prompt(
            content="正文。",
            dimension="情感张力",
            all_scores={},
            no_mechanism_lock="",
        )
        # Prompt should still build fine and contain the base rewrite rules.
        self.assertIn("【重写规则】", prompt)


if __name__ == "__main__":
    unittest.main(verbosity=2)