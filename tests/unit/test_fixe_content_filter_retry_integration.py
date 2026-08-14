"""FIX-E end-to-end integration test.

Drives the REAL generate_chapter_draft through the content-filter retry path:
invoke_with_cleaning is mocked to raise LLMContentFilterError on the first
call (full prompt) and succeed on the second call (trimmed prompt). Proves the
try/except LLMContentFilterError block in chapter.py actually catches, trims,
and retries -- not just that it compiles.
"""
import os
import shutil
import tempfile
from unittest import mock

import pytest

from llm_adapters import LLMContentFilterError
import novel_generator.chapter as chapter_mod
from novel_generator.chapter import generate_chapter_draft


@pytest.fixture
def tmp_project():
    d = tempfile.mkdtemp(prefix="fixe_test_")
    os.makedirs(os.path.join(d, "chapters"), exist_ok=True)
    yield d
    shutil.rmtree(d, ignore_errors=True)


def _make_invoke_mock():
    """Return (mock_fn, call_log) where call_log records each prompt length."""
    call_log = []

    def fake_invoke(adapter, prompt):
        call_log.append(len(prompt))
        if len(call_log) == 1:
            raise LLMContentFilterError("[test] content filter blocked")
        return "\u7b2c26\u7ae0\n\n\u8fd9\u662f\u7ecf\u8fc7\u5185\u5bb9\u8fc7\u6ee4\u91cd\u8bd5\u540e\u751f\u6210\u7684\u7ae0\u8282\u5185\u5bb9\u3002"

    return fake_invoke, call_log


class TestFixEContentFilterRetry:
    def test_retries_with_trimmed_prompt_on_content_filter(self, tmp_project):
        fake_invoke, call_log = _make_invoke_mock()
        long_prompt = "CORE BLUEPRINT INSTRUCTION.\n" + ("accumulated context line\n" * 400)

        with mock.patch.object(chapter_mod, "invoke_with_cleaning", side_effect=fake_invoke), \
             mock.patch.object(chapter_mod, "create_llm_adapter", return_value=mock.MagicMock()), \
             mock.patch.object(chapter_mod, "_build_runtime_guardrail_prefix", return_value=""):
            result = generate_chapter_draft(
                api_key="test-key",
                base_url="http://test",
                model_name="test-model",
                filepath=tmp_project,
                novel_number=26,
                word_number=2000,
                temperature=0.8,
                user_guidance="",
                characters_involved="",
                key_items="",
                scene_location="",
                time_constraint="",
                embedding_api_key="",
                embedding_url="",
                embedding_interface_format="",
                embedding_model_name="",
                custom_prompt_text=long_prompt,
                custom_prompt_is_complete=True,
                auto_optimize=False,
            )

        assert "\u5185\u5bb9\u8fc7\u6ee4\u91cd\u8bd5" in result, f"expected recovered content marker in: {result[:80]}"
        assert len(call_log) == 2, f"expected 2 invoke calls, got {call_log}"
        first_len, second_len = call_log
        assert second_len < first_len, (
            f"retry prompt ({second_len}) should be shorter than original ({first_len})"
        )

    def test_re_raises_when_trimmed_retry_also_blocked(self, tmp_project):
        call_log = []

        def always_block(adapter, prompt):
            call_log.append(len(prompt))
            raise LLMContentFilterError("[test] still blocked")

        long_prompt = "CORE.\n" + ("context\n" * 300)

        with mock.patch.object(chapter_mod, "invoke_with_cleaning", side_effect=always_block), \
             mock.patch.object(chapter_mod, "create_llm_adapter", return_value=mock.MagicMock()), \
             mock.patch.object(chapter_mod, "_build_runtime_guardrail_prefix", return_value=""):
            with pytest.raises(LLMContentFilterError):
                generate_chapter_draft(
                    api_key="test-key",
                    base_url="http://test",
                    model_name="test-model",
                    filepath=tmp_project,
                    novel_number=27,
                    word_number=2000,
                    temperature=0.8,
                    user_guidance="",
                    characters_involved="",
                    key_items="",
                    scene_location="",
                    time_constraint="",
                    embedding_api_key="",
                    embedding_url="",
                    embedding_interface_format="",
                    embedding_model_name="",
                custom_prompt_text=long_prompt,
                custom_prompt_is_complete=True,
                auto_optimize=False,
            )

        # Progressive retry walks multiple trim stages (55%, 30%, strip_arch).
        # Each distinct prompt is one call; all must be blocked before re-raise.
        assert len(call_log) >= 2, (
            f"should attempt original + at least one trimmed retry then re-raise, got {call_log}"
        )
        # Each retry prompt must be progressively shorter (trim is working)
        for i in range(1, len(call_log)):
            assert call_log[i] < call_log[i - 1], (
                f"retry prompts should shrink: {call_log}"
            )
