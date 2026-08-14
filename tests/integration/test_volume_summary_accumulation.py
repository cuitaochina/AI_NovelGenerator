"""Integration test: StoryLedger volume-summary accumulation across volumes.

Audit finding (P0, software-architecture + generation-quality):
``wxhyj/global_summary.txt`` (production data) only reflects Ch.10 content —
Ch.4-9 events (三儿/沼气/废市/孟狼/七号坑道/暴雨) are entirely absent. This
suggests either:
  (a) the LLM caller builds a fresh ``global_summary_text`` for each chapter
      without preserving prior context, and StoryLedger faithfully overwrites
      with the latest, OR
  (b) the volume_summary accumulation logic itself drops data.

Existing ``test_story_ledger.py:29-57`` covers chapters 1-2 in a single
volume and asserts ``global_summary.txt`` overwrite semantics (latest wins).

This integration test extends to 4 chapters across a volume boundary
(chapters_per_volume=2) and asserts that:
  - ``global_summary.txt`` overwrite semantics still hold (contract test), AND
  - ``volume_summary_text`` in the snapshot accumulates per-chapter summaries
    from BOTH volumes, AND
  - rolling back to an earlier chapter prunes later summaries (no orphans).

If this test fails, the StoryLedger is dropping chapter history.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.integration


def test_volume_summary_accumulates_across_volumes_and_survives_rollback(tmp_path: Path) -> None:
    """Per-chapter summaries must accumulate and rollback must prune cleanly."""
    from novel_generator.story_ledger import StoryLedger

    ledger = StoryLedger(str(tmp_path), chapters_per_volume=2)
    ledger.ensure_initialized()

    # Record 4 chapters → spans volumes 1 (ch 1-2) and 2 (ch 3-4).
    # Each chapter_summary uses a distinctive marker so we can grep for it.
    for n in range(1, 5):
        ledger.record_chapter_update(
            chapter_number=n,
            chapter_text=f"第{n}章正文内容。",
            global_summary_text=f"全局摘要_{n}_marker",
            character_state_text=f"角色状态_{n}",
            chapter_summary=f"剧情转折点_{n}",
        )

    snapshot = ledger.build_context_snapshot(current_chapter_num=4)

    # Contract: global_summary.txt overwrites with latest.
    persisted_global = (tmp_path / "global_summary.txt").read_text(encoding="utf-8")
    assert persisted_global == "全局摘要_4_marker", (
        "StoryLedger overwrites global_summary.txt with the latest chapter's "
        "global_summary_text argument — this is the documented contract. "
        "Accumulation logic must live in the LLM caller that builds "
        "global_summary_text, not in StoryLedger."
    )

    # Contract: volume_summary_text MUST contain every chapter's summary marker.
    for n in range(1, 5):
        marker = f"剧情转折点_{n}"
        assert marker in snapshot["volume_summary_text"], (
            f"Chapter {n} summary marker '{marker}' missing from "
            f"volume_summary_text. snapshot volume_summary_text was:\n"
            f"{snapshot['volume_summary_text'][:500]}..."
        )

    # Contract: rollback to ch 2 must prune ch 3 & 4 from snapshot and disk.
    restored = ledger.rollback_to_chapter(
        2,
        global_summary_text="全局摘要_2_marker",
        character_state_text="角色状态_2",
        world_state={"last_recorded_chapter": 2},
    )
    assert any("manifest.json" in path for path in restored), (
        "rollback_to_chapter must return the list of files it touched."
    )

    post_rollback = ledger.build_context_snapshot(current_chapter_num=3)
    assert "剧情转折点_3" not in post_rollback["volume_summary_text"], (
        "Chapter 3 summary survived rollback to ch 2 — ledger is leaking future state."
    )
    assert "剧情转折点_4" not in post_rollback["volume_summary_text"], (
        "Chapter 4 summary survived rollback to ch 2 — ledger is leaking future state."
    )
    assert "剧情转折点_1" in post_rollback["volume_summary_text"]
    assert "剧情转折点_2" in post_rollback["volume_summary_text"]

    # Disk state must match: chapters 3 & 4 records must be gone.
    chapters_dir = tmp_path / "story_ledger" / "chapters"
    assert (chapters_dir / "chapter_000002.json").exists()
    assert not (chapters_dir / "chapter_000003.json").exists()
    assert not (chapters_dir / "chapter_000004.json").exists()

    # And the manifest must reflect the rollback.
    manifest = json.loads((tmp_path / "story_ledger" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["last_recorded_chapter"] == 2


def test_record_chapter_update_silently_rewrites_legacy_views(tmp_path: Path) -> None:
    """Contract: record_chapter_update writes legacy global_summary.txt etc.

    This pins the current overwrite behavior so refactors know what they're
    changing. If you intentionally switch to merge semantics, update this test.
    """
    from novel_generator.story_ledger import StoryLedger

    ledger = StoryLedger(str(tmp_path))
    ledger.ensure_initialized()

    ledger.record_chapter_update(
        chapter_number=1,
        chapter_text="正文A",
        global_summary_text="摘要A",
        character_state_text="角色A",
        chapter_summary="第一章剧情",
    )
    ledger.record_chapter_update(
        chapter_number=2,
        chapter_text="正文B",
        global_summary_text="摘要B",
        character_state_text="角色B",
        chapter_summary="第二章剧情",
    )

    assert (tmp_path / "global_summary.txt").read_text(encoding="utf-8") == "摘要B"
    assert (tmp_path / "character_state.txt").read_text(encoding="utf-8") == "角色B"
