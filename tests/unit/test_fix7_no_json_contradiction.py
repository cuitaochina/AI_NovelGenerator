"""Test FIX-7: when a chapter exceeds 6000 chars, the rewrite/optimize
prompts must NOT contain contradictory JSON format instructions.

Before FIX-7, the prompt body had:
  - Top: override prepend saying "禁止使用JSON"
  - Bottom: item 5 "必须返回 JSON 对象" + concrete JSON template
LLMs follow the LAST instruction (recency bias), so GLM-5.2 ignored
the override and emitted JSON → truncation at ~5000 chars.

After FIX-7, the JSON instructions in the body are REPLACED with
prose format instructions, so there is no contradiction.
"""
import sys
import unittest
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")


class TestProseFormatNoJsonContradiction(unittest.TestCase):
    """Verify FIX-7 eliminates JSON instructions from long-chapter prompts."""

    def _make_controller(self):
        from novel_generator.quality_loop_controller import QualityLoopController
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl._current_chapter = 25
        ctrl._current_iteration = 1
        ctrl._current_no_mechanism_lock = ""
        ctrl._current_rewrite_content = ""
        ctrl._preserved_strengths = []
        ctrl._persistent_fixes = []
        ctrl._retry_temperature_boost = 0.0
        ctrl.llm_adapter = None
        ctrl._log_llm_conversation = lambda *a, **kw: None
        ctrl._build_guardrail_block = lambda: ""
        ctrl._build_continuity_context = lambda: ""
        return ctrl

    def test_rewrite_chapter_long_no_json_template(self):
        """_rewrite_chapter prompt for >6000 chars must not contain
        the concrete JSON template that causes LLM truncation."""
        from unittest.mock import patch
        ctrl = self._make_controller()

        captured = {}
        class FakeAdapter:
            temperature = 0.7
            def invoke(self, prompt):
                captured["prompt"] = prompt
                return "### 最终章节正文\n" + "正文内容" * 200
        ctrl.llm_adapter = FakeAdapter()

        long_content = "章" * 7000
        with patch.object(ctrl, "_invoke_rewrite", side_effect=lambda p: ctrl.llm_adapter.invoke(p)):
            ctrl._rewrite_chapter(long_content, "优化方案", 3000, 4500, 6000)

        prompt = captured["prompt"]
        # The JSON template that causes truncation must NOT appear
        self.assertNotIn("请按以下JSON格式输出", prompt,
                         "JSON template header must be replaced for long chapters")
        self.assertNotIn('"change_log": ["改动1"', prompt,
                         "concrete JSON change_log template must not appear")

    def test_rewrite_chapter_short_keeps_json(self):
        """_rewrite_chapter prompt for <=6000 chars keeps JSON format
        (no override needed for short chapters)."""
        from unittest.mock import patch
        ctrl = self._make_controller()

        captured = {}
        class FakeAdapter:
            temperature = 0.7
            def invoke(self, prompt):
                captured["prompt"] = prompt
                return '{"revised_text": "短章节正文"}'
        ctrl.llm_adapter = FakeAdapter()

        short_content = "章" * 3000
        with patch.object(ctrl, "_invoke_rewrite", side_effect=lambda p: ctrl.llm_adapter.invoke(p)):
            ctrl._rewrite_chapter(short_content, "优化方案", 2000, 3000, 4000)

        prompt = captured["prompt"]
        # Short chapters SHOULD still have JSON format
        self.assertIn("请按以下JSON格式输出", prompt,
                      "short chapters should keep JSON format")

    def test_rewrite_chapter_long_has_override_at_top(self):
        """The prose format override must still appear in the prompt."""
        from unittest.mock import patch
        ctrl = self._make_controller()

        captured = {}
        class FakeAdapter:
            temperature = 0.7
            def invoke(self, prompt):
                captured["prompt"] = prompt
                return "### 最终章节正文\n" + "正文内容" * 200
        ctrl.llm_adapter = FakeAdapter()

        long_content = "章" * 7000
        with patch.object(ctrl, "_invoke_rewrite", side_effect=lambda p: ctrl.llm_adapter.invoke(p)):
            ctrl._rewrite_chapter(long_content, "优化方案", 3000, 4500, 6000)

        prompt = captured["prompt"]
        # Override must appear
        self.assertIn("输出格式覆盖", prompt)
        self.assertIn("禁止使用JSON", prompt)
        # Item 5 must say prose, not JSON
        self.assertIn("纯散文标记格式", prompt)


if __name__ == "__main__":
    unittest.main(verbosity=2)