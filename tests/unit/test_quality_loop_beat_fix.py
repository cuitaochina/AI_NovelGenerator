# -*- coding: utf-8 -*-
"""Tests for QualityLoopController._fix_missing_beats.

The beat-fix pass runs once before the scoring loop to land any climax/
foreshadow beats the draft dropped, explicitly permitting climax-resolution
adjustment (the regular rewrite cannot, because it is told to preserve plot).
"""
from __future__ import annotations

from typing import cast

from novel_generator.quality_loop_controller import QualityLoopController

_BP = """\
## 4. 伏笔与信息差
本章植入伏笔：古碑拓片边缘残留的“因果逆乱”气息。
## 6. 剧情精要
高潮：顾砚秋现身，切断主角的“溯源”探查。
收尾：主角退让，但将“因果逆乱”气息刻入神魂。
"""


def _controller(tmp_path, *, rewrite_response=""):
    # write a blueprint the method will read
    bp_dir = tmp_path / "chapter_blueprints"
    bp_dir.mkdir(parents=True)
    (bp_dir / "chapter_7.txt").write_text(_BP, encoding="utf-8")

    calls: list[str] = []

    class _Rewrite:
        def __init__(self):
            self.response = rewrite_response

        def invoke(self, prompt):
            calls.append(prompt)
            return self.response

    ctl = cast(
        QualityLoopController,
        cast(
            object,
            type(
                "_Ctl",
                (),
                {
                    "novel_path": str(tmp_path),
                    "_current_chapter": 0,
                    "_current_rewrite_content": "",
                    # _invoke_rewrite routes to rewrite_adapter; stub it so
                    # we capture the prompt and return scripted prose.
                    "_invoke_rewrite": lambda self, prompt: _Rewrite().invoke(prompt)
                    if False
                    else _Rewrite().response,
                },
            )(),
        ),
    )
    # simpler: bind a closure-based stub
    rw = _Rewrite()

    def _stub_invoke(prompt):
        calls.append(prompt)
        return rw.response

    ctl._invoke_rewrite = _stub_invoke  # type: ignore[attr-defined]
    return ctl, calls


def test_fix_missing_beats_noop_when_blueprint_absent(tmp_path):
    # no blueprint file -> return content unchanged, no rewrite call
    ctl = cast(QualityLoopController, cast(object, type("_C", (), {"novel_path": str(tmp_path)})()))
    out = QualityLoopController._fix_missing_beats(ctl, "some content", 99)
    assert out == "some content"


def test_fix_missing_beats_noop_when_beats_landed(tmp_path):
    ctl, calls = _controller(tmp_path)
    # content already contains the anchor -> no missing beats -> no call
    ok = "主角完成了溯源，并将因果逆乱气息刻入神魂。"
    out = QualityLoopController._fix_missing_beats(ctl, ok, 7)
    assert out == ok
    assert calls == []  # _invoke_rewrite never called


def test_fix_missing_beats_invokes_rewrite_when_drifted(tmp_path):
    ctl, calls = _controller(tmp_path)
    drifted = "顾砚秋说蜡没去干净，主角什么都没拿到就走了。"
    QualityLoopController._fix_missing_beats(ctl, drifted, 7)
    # best-of-N: three framing variants each invoke the rewrite
    assert len(calls) == 3
    # the prompt must carry the missing anchor and the anti-help constraint
    assert "因果逆乱" in calls[0]
    assert "放水" in calls[0] or "留门" in calls[0]


def test_fix_missing_beats_accepts_patched_when_beats_land(tmp_path):
    # rewrite returns text that now contains the anchor -> accepted
    ctl, _ = _controller(tmp_path, rewrite_response="主角溯源后，将因果逆乱气息刻入神魂，离开。")
    drifted = "顾砚秋推翻一切，主角空手而归。"
    out = QualityLoopController._fix_missing_beats(ctl, drifted, 7)
    assert "因果逆乱" in out  # patched version kept


def test_fix_missing_beats_keeps_original_when_patch_fails(tmp_path):
    # rewrite returns text STILL missing the anchor -> original kept
    ctl, _ = _controller(tmp_path, rewrite_response="还是什么都没拿到。")
    drifted = "顾砚秋推翻一切，主角空手而归。"
    out = QualityLoopController._fix_missing_beats(ctl, drifted, 7)
    assert out == drifted  # graceful: keep original, do not ship a worse patch
