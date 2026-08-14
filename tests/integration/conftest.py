"""Shared fixtures for integration tests.

Project convention: per tests/AGENTS.md, conftest.py is the canonical home for
project-wide fixtures. The root tests/conftest.py only installs module stubs;
it deliberately has zero @pytest.fixture definitions. Integration-specific
fixtures live here.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest


@pytest.fixture
def tmp_project_dir(tmp_path: Path) -> Path:
    """Empty novel project directory (no files inside)."""
    project_dir = tmp_path / "test_novel"
    project_dir.mkdir()
    return project_dir


@pytest.fixture
def minimal_architecture_content() -> str:
    """Minimal architecture text that ArchitectureParser can ingest."""
    return (
        "# 测试小说架构\n\n"
        "## 角色列表\n"
        "- 主角：秦昭野\n"
        "- 女主：宁照雪\n\n"
        "## 世界观\n"
        "修仙世界\n"
    )


@pytest.fixture
def fake_llm_adapter():
    """Plain fake LLM adapter following the project's call convention.

    Avoids unittest.mock.MagicMock per tests/AGENTS.md guidance
    ("use monkeypatch instead"). Tests that need per-call behavior can
    monkeypatch the `invoke` attribute on this object.
    """

    class _FakeLLMAdapter:
        def __init__(self, response: str = "LLM 桩响应") -> None:
            self._response = response
            self.calls: list[str] = []

        def invoke(self, prompt: str, *_args: Any, **_kwargs: Any) -> str:
            self.calls.append(prompt)
            return self._response

    return _FakeLLMAdapter()


@pytest.fixture
def sample_chapter_text() -> str:
    """Minimal valid chapter body for use in ledger / state-manager flows."""
    return (
        "第1章 测试章节标题\n\n"
        "这是测试正文。主角秦昭野站在矿场入口，望向远方。\n"
        "他握紧拳头，感受到丹田中的灵气流转。\n"
    )


@pytest.fixture
def populated_project(tmp_project_dir: Path, minimal_architecture_content: str) -> Path:
    """Project dir pre-populated with architecture + config.json."""
    (tmp_project_dir / "Novel_architecture.txt").write_text(
        minimal_architecture_content, encoding="utf-8"
    )
    config = {
        "llm_configs": {
            "test_llm": {
                "interface_format": "openai",
                "api_key": "test-key",
                "base_url": "https://api.test.com",
                "model_name": "test-model",
            }
        },
        "choose_configs": {"architecture_llm": "test_llm"},
        "filepath": str(tmp_project_dir),
    }
    (tmp_project_dir / "config.json").write_text(
        json.dumps(config, ensure_ascii=False), encoding="utf-8"
    )
    return tmp_project_dir
