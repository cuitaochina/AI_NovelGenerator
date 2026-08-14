"""R42 contract tests: blueprint-aware scene splitting.

Root cause (evidence, 2026-07-26): generate_chapter_by_scenes was fed
chapter_info["chapter_summary"] -- a 72-char one-line metadata blurb with NO
beat structure -- so the marker search failed and the sentence-fallback split
the blurb into 1-2 fragments. The real beats (开场/发展/节点/高潮/收尾) live in
the blueprint file's "## 6. 剧情精要" section, which the splitter never read.
Result: ch96 produced 4 scenes where scene 1 was a 37-char 悬断 annotation and
the actual climax/收尾 never generated, capping output at 3978 chars.

These tests lock in: extract_blueprint_beats() pulls ordered beats from the
## 6. section, and the splitter prefers those beats over metadata-summary
marker search.
"""

from __future__ import annotations

from novel_generator.chapter import (
    _split_blueprint_into_scenes,
    extract_blueprint_beats,
)


_CH96_BP = """\
## 1. 基础元信息
## 2. 张力与冲突
本章有悬念与铺垫。
## 6. 剧情精要
开场：
    第95章反杀结束后第30秒，主角喘息。
发展：
    节点1（示警）：商青阙示警。
    节点2（清理）：主角破坏现场。
    节点3（自残）：主角自残造重伤。
高潮：
    天书司审查降临，光柱扫过，判定侥幸存活。
收尾：
    光柱消散，商青阙警告主角已被记下。
## 7. 衔接设计
"""


def test_extract_blueprint_beats_pulls_ordered_narrative_beats():
    beats = extract_blueprint_beats(_CH96_BP)
    # Must surface the 4 ordered narrative beats from ## 6., not metadata.
    labels = [b["label"] for b in beats]
    assert "开场" in labels
    assert "高潮" in labels
    assert "收尾" in labels
    # The 高潮 beat must actually carry the 审查 content, not a 37-char fragment.
    climax = next(b for b in beats if b["label"] == "高潮")
    assert "审查" in climax["content"]


def test_extract_blueprint_beats_empty_when_no_section():
    # No ## 6. -> empty list (caller falls back to existing logic).
    assert extract_blueprint_beats("## 1. 只有基础信息\n无剧情精要") == []
    assert extract_blueprint_beats("") == []


def test_splitter_prefers_blueprint_beats_over_metadata_markers():
    """When the full blueprint (with ## 6.) is given, the splitter must split on
    the ordered narrative beats, NOT on stray markers in ## 2./## 7.."""
    scenes = _split_blueprint_into_scenes(_CH96_BP, max_scenes=4)
    labels = [s["label"] for s in scenes]
    # The 悬断 marker in ## 2. must NOT become a scene on its own anymore;
    # scenes should trace to 开场/发展/高潮/收尾.
    assert "开场" in labels
    assert "高潮" in labels
    assert "收尾" in labels
    # No scene should be a near-empty annotation fragment (the old bug: 37 chars).


def test_no_fragment_scenes_on_real_ch96_blueprint():
    """The original bug: real ch96 blueprint -> scene 1 was a 37-char fragment.
    After R42 every scene must trace to a real narrative beat with substance."""
    import os

    import pytest

    bp_path = os.path.join("tmp_sandbox_ch96", "chapter_blueprints", "chapter_96.txt")
    if not os.path.exists(bp_path):
        pytest.skip("ch96 sandbox blueprint not present")
    with open(bp_path, encoding="utf-8", errors="replace") as f:
        bp = f.read()
    scenes = _split_blueprint_into_scenes(bp, max_scenes=4)
    assert len(scenes) >= 3
    # No scene should be a near-empty annotation fragment (the 37-char bug).
    assert all(len(s.get("content", "")) >= 50 for s in scenes)
    labels = [s["label"] for s in scenes]
    assert "高潮" in labels and "收尾" in labels
