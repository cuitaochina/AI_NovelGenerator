"""Test that the extraction handles marker-delimited prose responses
(the format FIX-PROSE-FORMAT instructs the LLM to use for long chapters).
"""
import sys
import unittest
sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")


class TestProseFormatExtraction(unittest.TestCase):
    """Verify _extract_revised_text handles marker-delimited prose."""

    def _make_controller(self):
        from novel_generator.quality_loop_controller import QualityLoopController
        ctrl = QualityLoopController.__new__(QualityLoopController)
        return ctrl

    def test_marker_delimited_prose_extracts_correctly(self):
        """When the LLM returns prose with ### 最终章节正文 marker,
        extraction should return only the content after the marker."""
        ctrl = self._make_controller()
        response = (
            "【改动说明】\n"
            "1. 修复了碑字情绪铺垫\n"
            "2. 预埋了山魈怨毒伏笔\n"
            "3. 压缩了重复伤情描写\n\n"
            "### 最终章节正文\n"
            + "".join(f"秦昭野靠在墙上，冷汗沁出。这是第{i}段不同的描写内容。" for i in range(50))
        )
        result = ctrl._extract_revised_text(response)
        self.assertIn("秦昭野靠在墙上", result)
        self.assertNotIn("改动说明", result)
        self.assertNotIn("### 最终章节正文", result)
        self.assertGreater(len(result), 500)

    def test_json_still_works_for_short_chapters(self):
        """JSON extraction path must still work for short chapters."""
        import json
        ctrl = self._make_controller()
        body = "这是短章节正文。" * 20
        response = json.dumps({
            "change_log": ["改动1"],
            "self_check": ["检查通过"],
            "revised_text": body,
        }, ensure_ascii=False)
        result = ctrl._extract_revised_text(response)
        self.assertIn("这是短章节正文", result)

    def test_marker_delimited_body_starting_with_blocklisted_prefix(self):
        """Regression: a marker-delimited body that STARTS with a denylist
        prefix (e.g. 这是...) must survive extraction. Before the fix,
        clean_llm_output's found_content loop dropped such single-line
        bodies entirely, returning an empty string."""
        ctrl = self._make_controller()
        body = "这是短章节正文。" * 80  # starts with 这是, a denylist prefix (640 chars)
        response = (
            "【改动说明】\n"
            "1. 修复了情绪铺垫\n\n"
            "### 最终章节正文\n"
            + body
        )
        result = ctrl._extract_revised_text(response)
        self.assertIn("这是短章节正文", result)
        self.assertGreater(len(result), 500)
        self.assertNotIn("改动说明", result)
        self.assertNotIn("### 最终章节正文", result)

    def test_prose_override_prepended_for_long_chapters(self):
        """Verify the format override is present when content > 6000 chars."""
        from unittest.mock import patch
        from novel_generator.quality_loop_controller import QualityLoopController
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl._current_chapter = 25
        ctrl._current_iteration = 1
        ctrl._current_no_mechanism_lock = ""
        ctrl._current_rewrite_content = "x" * 7000
        ctrl._preserved_strengths = []
        ctrl._persistent_fixes = []
        ctrl._retry_temperature_boost = 0.0

        captured = {}
        class FakeAdapter:
            temperature = 0.7
            def invoke(self, prompt):
                captured["prompt"] = prompt
                return "### 最终章节正文\n" + "正文内容" * 200
        ctrl.llm_adapter = FakeAdapter()
        ctrl._log_llm_conversation = lambda *a, **kw: None
        ctrl._build_guardrail_block = lambda: ""
        ctrl._build_continuity_context = lambda: ""

        long_content = "章" * 7000
        ctrl._rewrite_chapter(long_content, "plan", 3000, 4500, 6000)
        self.assertIn("输出格式覆盖", captured["prompt"])
        self.assertIn("禁止使用JSON", captured["prompt"])

    def test_prose_override_not_prepended_for_short_chapters(self):
        """Verify the format override is NOT present when content <= 6000 chars."""
        from unittest.mock import patch
        from novel_generator.quality_loop_controller import QualityLoopController
        ctrl = QualityLoopController.__new__(QualityLoopController)
        ctrl._current_chapter = 25
        ctrl._current_iteration = 1
        ctrl._current_no_mechanism_lock = ""
        ctrl._current_rewrite_content = "x" * 3000
        ctrl._preserved_strengths = []
        ctrl._persistent_fixes = []
        ctrl._retry_temperature_boost = 0.0

        captured = {}
        class FakeAdapter:
            temperature = 0.7
            def invoke(self, prompt):
                captured["prompt"] = prompt
                return '{"revised_text": "短章节正文"}'
        ctrl.llm_adapter = FakeAdapter()
        ctrl._log_llm_conversation = lambda *a, **kw: None
        ctrl._build_guardrail_block = lambda: ""
        ctrl._build_continuity_context = lambda: ""

        short_content = "章" * 3000
        ctrl._rewrite_chapter(short_content, "plan", 2000, 3000, 4000)
        self.assertNotIn("输出格式覆盖", captured["prompt"])


if __name__ == "__main__":
    unittest.main(verbosity=2)