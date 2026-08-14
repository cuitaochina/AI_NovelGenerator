# -*- coding: utf-8 -*-
"""FIX-48 test: _log_generation_to_file must log full prompt and response,
not truncated to 8000 chars."""
import os
import tempfile
from novel_generator.chapter import _log_generation_to_file


def test_full_prompt_logged():
    with tempfile.TemporaryDirectory() as d:
        long_prompt = "A" * 20000
        long_response = "B" * 20000
        _log_generation_to_file(d, 1, "test_stage", long_prompt, long_response)
        log_dir = os.path.join(d, "llm_logs", "chapter_1")
        files = os.listdir(log_dir)
        assert len(files) == 1
        content = open(os.path.join(log_dir, files[0]), encoding="utf-8").read()
        # Full prompt must be present (no 8000-char truncation)
        assert "A" * 20000 in content, "prompt was truncated!"
        # Full response must be present
        assert "B" * 20000 in content, "response was truncated!"
        # Metadata should include lengths
        assert "Prompt length" in content
        assert "Response length" in content


def test_short_prompt_still_works():
    with tempfile.TemporaryDirectory() as d:
        _log_generation_to_file(d, 1, "short", "hello", "world")
        log_dir = os.path.join(d, "llm_logs", "chapter_1")
        content = open(os.path.join(log_dir, os.listdir(log_dir)[0]), encoding="utf-8").read()
        assert "hello" in content
        assert "world" in content


if __name__ == "__main__":
    test_full_prompt_logged()
    test_short_prompt_still_works()
    print("ALL PASS")
