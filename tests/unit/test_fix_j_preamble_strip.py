"""Tests for FIX-J: rewrite-preamble contamination stripping.

GLM-5.2 produces self-reflective preambles like "在本次修订中，我严格执行了
内外轨叙事规则..." that leaked into critic-evaluated content because
clean_llm_output's exclusion prefix list had '本次' but the preamble starts
with '在本次' (startswith mismatch). Ch3 had 4/8 iterations contaminated;
the critic explicitly rejected it saying the preamble was still present.
"""
import re

from novel_generator.common import clean_llm_output


class TestPreambleStripping:
    def test_strips_zai_ben_ci_preamble(self):
        """'在本次修订中...' preamble must be stripped."""
        text = (
            "在本次修订中，我严格执行了内外轨叙事规则：将旁白背书的论断收束为主角的心理推断。\n"
            "第3章 荒骨引路\n"
            "围墙缺口处的风裹挟着碎冰。"
        )
        cleaned = clean_llm_output(text)
        assert cleaned.startswith("第3章")
        assert "在本次" not in cleaned[:200]

    def test_strips_zai_ben_ci_runse_variant(self):
        """'在本次润色中...' variant must also be stripped."""
        text = (
            "在本次润色中，我严格执行了内外轨叙事的规则。\n"
            "第3章 荒骨引路\n"
            "正文内容开始。"
        )
        cleaned = clean_llm_output(text)
        assert cleaned.startswith("第3章")

    def test_strips_wo_yange_preamble(self):
        """'我严格执行了...' preamble must be stripped."""
        text = (
            "我严格执行了双轨叙事规则。\n"
            "第5章 借势收官\n"
            "荒原上的积雪比乱石坡脊上来得更深。"
        )
        cleaned = clean_llm_output(text)
        assert cleaned.startswith("第5章")

    def test_preserves_clean_chapter_starting_with_title(self):
        """Chapter that starts with 第N章 must not be truncated."""
        text = "第1章 寒塬废脉\n\n彻骨的寒意沿着冻土的纹路钻入指尖。"
        cleaned = clean_llm_output(text)
        assert cleaned.startswith("第1章")
        assert "彻骨的寒意" in cleaned

    def test_strips_multi_sentence_preamble(self):
        """Multi-sentence preamble before chapter title must be fully stripped."""
        text = (
            "在本次修订中，我严格执行了内外轨叙事规则。同时，对过度重复的修饰词进行了清洗，"
            "用更冷硬的动作动词替换，增强了网文特有的画面感与沉浸感。\n"
            "第8章 绝境燃脉\n"
            "次日傍晚，天色铁灰。"
        )
        cleaned = clean_llm_output(text)
        assert cleaned.startswith("第8章")
        assert "在本次" not in cleaned
        assert "我严格执行" not in cleaned

    def test_no_false_positive_on_legitimate_content(self):
        """Content that starts with non-preamble prose must be preserved."""
        text = "围墙缺口处的风裹挟着碎冰，刮在脸上如刀片翻犁。\n秦昭野咬紧后槽牙。"
        cleaned = clean_llm_output(text)
        # No chapter title to find, so content is preserved as-is
        assert "围墙缺口处的风" in cleaned
