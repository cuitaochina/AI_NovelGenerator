# -*- coding: utf-8 -*-
"""Regression: a programming error inside execute_quality_loop must not
silently return the raw draft as if quality control passed.

Root cause (ch25/ch28 batch): ui.generation_handlers._run_quality_loop_with_reporting
wrapped the entire execute_quality_loop call in ``except Exception`` and
``return draft_text`` on ANY exception. When check_semantic_duplication raised
TypeError (bad kwarg current_chapter_label), the broad except swallowed it,
returned the raw draft, and the caller finalized the chapter with ZERO quality
iteration -- exactly the silent-finalize failure mode the user rejects.

Contract:
  - Programming errors (TypeError, NameError, AttributeError, KeyError,
    ImportError) must NOT silently return draft_text. They must propagate so
    the crash is visible and the chapter is not silently finalized as "pass".
  - Transient/operational errors (LLMError subclasses, OSError/network) may
    keep the draft fallback -- losing a chapter to a network blip is worse
    than a degraded-quality finalize, and the loop will have logged it.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import ui.generation_handlers as gh
from llm_adapters import LLMError

pytestmark = pytest.mark.unit


class _Var:
    def __init__(self, value):
        self._v = value
    def get(self):
        return self._v


class _FakeSelf:
    """Minimal stand-in for the GUI object the helper reads off ``self``."""
    def __init__(self, tmp_path):
        self.quality_loop_llm_var = _Var("ql_slot")
        self.critique_llm_var = _Var("")
        self.loaded_config = {
            "llm_configs": {
                "ql_slot": {
                    "api_key": "sk-test",
                    "interface_format": "openai",
                    "base_url": "x",
                    "model_name": "m",
                    "temperature": 0.7,
                    "max_tokens": 4000,
                    "timeout": 60,
                    "quality_policy": {"default_quality_threshold": 8.5},
                }
            },
            "choose_configs": {},
        }
        self.filepath_var = _Var(str(tmp_path))
        self.logged = []
        self.quality_score_events = []

    def safe_log_quality_score_event(self, payload):
        self.quality_score_events.append(payload)

    def sync_pipeline_state(self, **kwargs):
        pass


def _ts_factory(log_list):
    def _ts(msg):
        log_list.append(msg)
    return _ts


def _patch_loop_to_raise(monkeypatch, exc):
    import novel_generator.quality_loop_controller as qlc
    monkeypatch.setattr(
        qlc.QualityLoopController, "__init__", lambda self, **kw: None
    )
    def _boom(self, *args, **kwargs):
        raise exc
    monkeypatch.setattr(qlc.QualityLoopController, "execute_quality_loop", _boom)


@pytest.mark.parametrize(
    "bug_exc",
    [
        TypeError("check_semantic_duplication() got bad kwarg"),
        NameError("name 'chapter_body' is not defined"),
        AttributeError("'NoneType' object has no attribute 'foo'"),
        KeyError("missing"),
    ],
)
def test_programming_error_does_not_silently_return_draft(
    tmp_path, monkeypatch, bug_exc
):
    _patch_loop_to_raise(monkeypatch, bug_exc)
    fake = _FakeSelf(tmp_path)
    _ts = _ts_factory(fake.logged)
    draft = "di yi zhang\n\n" + ("zheng wen." * 50)

    with pytest.raises((TypeError, NameError, AttributeError, KeyError)):
        gh._run_quality_loop_with_reporting(
            fake, chapter_num=1, draft_text=draft, word_number=3000, _ts=_ts
        )


def test_transient_llm_error_falls_back_to_draft(tmp_path, monkeypatch):
    _patch_loop_to_raise(monkeypatch, LLMError("network timeout"))
    fake = _FakeSelf(tmp_path)
    _ts = _ts_factory(fake.logged)
    draft = "di yi zhang\n\n" + ("zheng wen." * 50)

    result = gh._run_quality_loop_with_reporting(
        fake, chapter_num=1, draft_text=draft, word_number=3000, _ts=_ts
    )
    assert result == draft
    assert any("异常" in m or "降级" in m or "跳过" in m for m in fake.logged), (
        "transient fallback must log a visible notice, got: " + repr(fake.logged)
    )
