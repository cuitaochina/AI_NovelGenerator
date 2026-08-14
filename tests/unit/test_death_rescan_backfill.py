"""FIX: deaths missed at generation time are never recovered.

The facts_db is populated incrementally during generation via update_facts().
If a death was missed (extraction code was different, or an edge case slipped
through), the death is permanently absent. This means later chapters can
reference a dead character as alive without triggering a resurrection warning,
and blueprints can include dead characters.

The fix: ConsistencyChecker.__init__ rescans all existing chapter files and
backfills any deaths that are missing from the facts_db.
"""
import json
from pathlib import Path

from novel_generator.consistency_checker import ConsistencyChecker


def _write_chapter(novel_dir: Path, chapter_num: int, text: str):
    """Write a chapter file into the novel directory structure."""
    ch_dir = novel_dir / "chapters"
    ch_dir.mkdir(parents=True, exist_ok=True)
    (ch_dir / f"chapter_{chapter_num}.txt").write_text(text, encoding="utf-8")


def test_rescan_recovers_missed_death(tmp_path):
    """A death in an existing chapter file that is NOT in facts_db should
    be recovered by the init-time rescan."""
    _write_chapter(tmp_path, 6, (
        "秦昭野从凹陷里探出头。\n\n"
        "孟狼的尸体仰面倒在菌毯上，面容已不可辨认。"
    ))
    # Pre-seed a facts_db with NO deaths (simulating a missed extraction)
    (tmp_path / ".facts_db.json").write_text(
        json.dumps({"deaths": {}, "locations": {}, "realms": {},
                     "relationships": {}, "items": {}, "updated_at": None},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    checker = ConsistencyChecker(str(tmp_path))
    assert "孟狼" in checker._facts_db.get("deaths", {}), (
        "Death of 孟狼 was not recovered by init-time rescan"
    )


def test_rescan_does_not_clobber_existing_death(tmp_path):
    """Rescan should not overwrite an existing death record."""
    _write_chapter(tmp_path, 3, "葛彪的尸体躺在矿道中，一动不动。")
    (tmp_path / ".facts_db.json").write_text(
        json.dumps({"deaths": {"葛彪": {"chapter": 3, "context": "manual"}},
                     "locations": {}, "realms": {},
                     "relationships": {}, "items": {}, "updated_at": None},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    checker = ConsistencyChecker(str(tmp_path))
    assert checker._facts_db["deaths"]["葛彪"]["context"] == "manual", (
        "Rescan overwrote an existing manually-set death record"
    )


def test_rescan_handles_missing_chapters_dir(tmp_path):
    """Init should not crash when there is no chapters/ directory yet."""
    (tmp_path / ".facts_db.json").write_text(
        json.dumps({"deaths": {}, "locations": {}, "realms": {},
                     "relationships": {}, "items": {}, "updated_at": None},
                   ensure_ascii=False),
        encoding="utf-8",
    )
    checker = ConsistencyChecker(str(tmp_path))
    assert checker._facts_db.get("deaths") == {}
