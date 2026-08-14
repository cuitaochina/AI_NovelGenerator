from __future__ import annotations

import json
from pathlib import Path

from novel_generator.story_ledger import StoryLedger


def test_story_ledger_bootstraps_from_legacy_views(tmp_path: Path):
    (tmp_path / "global_summary.txt").write_text("全局摘要A", encoding="utf-8")
    (tmp_path / "character_state.txt").write_text("角色状态A", encoding="utf-8")
    (tmp_path / "world_state.json").write_text(
        json.dumps({"world_flags": {"暴雨夜": True}}, ensure_ascii=False),
        encoding="utf-8",
    )

    ledger = StoryLedger(str(tmp_path))
    ledger.ensure_initialized()

    manifest = json.loads((tmp_path / "story_ledger" / "manifest.json").read_text(encoding="utf-8"))
    views = ledger.load_legacy_views()

    assert manifest["schema_version"] == 1
    assert views["global_summary_text"] == "全局摘要A"
    assert views["character_state_text"] == "角色状态A"
    assert views["world_state"] == {"world_flags": {"暴雨夜": True}}


def test_story_ledger_records_chapter_updates_and_builds_volume_summary(tmp_path: Path):
    ledger = StoryLedger(str(tmp_path), chapters_per_volume=2)
    ledger.ensure_initialized()

    ledger.record_chapter_update(
        chapter_number=1,
        chapter_text="第一章正文",
        global_summary_text="全局摘要1",
        character_state_text="角色状态1",
        chapter_summary="第一章摘要",
    )
    ledger.record_chapter_update(
        chapter_number=2,
        chapter_text="第二章正文",
        global_summary_text="全局摘要2",
        character_state_text="角色状态2",
        chapter_summary="第二章摘要",
    )

    snapshot = ledger.build_context_snapshot(current_chapter_num=2)
    chapter_record = json.loads(
        (tmp_path / "story_ledger" / "chapters" / "chapter_000002.json").read_text(encoding="utf-8")
    )

    assert "第一章摘要" in snapshot["volume_summary_text"]
    assert "第二章摘要" in snapshot["volume_summary_text"]
    assert chapter_record["chapter_summary"] == "第二章摘要"
    assert (tmp_path / "global_summary.txt").read_text(encoding="utf-8") == "全局摘要2"
    assert (tmp_path / "character_state.txt").read_text(encoding="utf-8") == "角色状态2"


def test_story_ledger_rollback_to_chapter_prunes_future_memory(tmp_path: Path):
    ledger = StoryLedger(str(tmp_path), chapters_per_volume=50)
    ledger.ensure_initialized()

    ledger.record_chapter_update(
        chapter_number=93,
        chapter_text="第93章正文",
        global_summary_text="全局摘要93",
        character_state_text="角色状态93",
        chapter_summary="第93章摘要",
        world_state={"last_recorded_chapter": 93},
    )
    ledger.record_chapter_update(
        chapter_number=94,
        chapter_text="第94章正文",
        global_summary_text="全局摘要94",
        character_state_text="角色状态94",
        chapter_summary="第94章摘要",
        world_state={"last_recorded_chapter": 94},
    )
    ledger.record_chapter_update(
        chapter_number=95,
        chapter_text="第95章正文",
        global_summary_text="全局摘要95",
        character_state_text="角色状态95",
        chapter_summary="第95章摘要",
        world_state={"last_recorded_chapter": 95},
    )

    restored = ledger.rollback_to_chapter(
        93,
        global_summary_text="全局摘要93",
        character_state_text="角色状态93",
        world_state={"last_recorded_chapter": 93},
    )

    manifest = json.loads((tmp_path / "story_ledger" / "manifest.json").read_text(encoding="utf-8"))
    legacy_views = json.loads((tmp_path / "story_ledger" / "legacy_views.json").read_text(encoding="utf-8"))
    volume_summary = json.loads((tmp_path / "story_ledger" / "volumes" / "volume_002.json").read_text(encoding="utf-8"))
    snapshot = ledger.build_context_snapshot(current_chapter_num=94)

    assert manifest["last_recorded_chapter"] == 93
    assert legacy_views["last_recorded_chapter"] == 93
    assert legacy_views["global_summary_text"] == "全局摘要93"
    assert legacy_views["character_state_text"] == "角色状态93"
    assert legacy_views["world_state"]["last_recorded_chapter"] == 93
    assert (tmp_path / "story_ledger" / "chapters" / "chapter_000093.json").exists()
    assert not (tmp_path / "story_ledger" / "chapters" / "chapter_000094.json").exists()
    assert not (tmp_path / "story_ledger" / "chapters" / "chapter_000095.json").exists()
    assert "第93章：第93章摘要" in volume_summary["summary_text"]
    assert "第94章" not in volume_summary["summary_text"]
    assert "第95章" not in volume_summary["summary_text"]
    assert snapshot["global_summary_text"] == "全局摘要93"
    assert snapshot["character_state_text"] == "角色状态93"
    assert "第93章：第93章摘要" in snapshot["volume_summary_text"]
    assert any("manifest.json" in item for item in restored)


def test_story_ledger_record_chapter_update_sanitizes_contaminated_opening_before_persist(tmp_path: Path):
    ledger = StoryLedger(str(tmp_path), chapters_per_volume=50)
    ledger.ensure_initialized()

    contaminated = (
        "第10章 猩红婚约的通缉令\n\n"
        "这份稿子的底子很好，冲突紧凑，信息量也足，但部分语言质感略显粗糙，像是未打磨的原石。\n\n"
        "“出版级”意味着不仅要讲清楚故事，更要让读者在阅读时忘记自己在看书。\n\n"
        "第10章 猩红婚约的通缉令\n\n"
        "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
    )

    ledger.record_chapter_update(
        chapter_number=10,
        chapter_text=contaminated,
        global_summary_text="全局摘要10",
        character_state_text="角色状态10",
    )

    chapter_record = json.loads(
        (tmp_path / "story_ledger" / "chapters" / "chapter_000010.json").read_text(encoding="utf-8")
    )

    assert chapter_record["chapter_summary"].startswith("苏醒的过程")
    assert "这份稿子的底子很好" not in chapter_record["chapter_summary"]
    assert "出版级" not in chapter_record["chapter_summary"]
    assert chapter_record["chapter_excerpt"].startswith("第10章 猩红婚约的通缉令\n\n苏醒的过程")
    assert "这份稿子的底子很好" not in chapter_record["chapter_excerpt"]
