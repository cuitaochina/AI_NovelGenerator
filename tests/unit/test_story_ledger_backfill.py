# -*- coding: utf-8 -*-
"""StoryLedger blocked-chapter state backfill 测试"""

import json
from pathlib import Path

import pytest

from novel_generator.story_ledger import StoryLedger, extract_minimal_events_from_text


# ---------------------------------------------------------------------------
# extract_minimal_events_from_text
# ---------------------------------------------------------------------------


class TestExtractMinimalEvents:
    """从中文文本中提取死亡等关键事件"""

    def test_finds_death_by_simple_verb(self):
        text = "赵拓被秦昭野一剑斩杀，倒在血泊中再也没起来。"
        result = extract_minimal_events_from_text(text)
        assert "赵拓" in result["deaths"], f"Expected '赵拓' in deaths, got {result['deaths']}"

    def test_finds_death_by_yunluo(self):
        text = "老关在激战中陨落，魂飞魄散。"
        result = extract_minimal_events_from_text(text)
        assert "老关" in result["deaths"]

    def test_finds_death_by_qijue(self):
        text = "严冲身中数剑，气绝身亡。"
        result = extract_minimal_events_from_text(text)
        assert "严冲" in result["deaths"]

    def test_finds_multiple_deaths(self):
        text = "赵拓被斩杀。后来老关也毙命于沙场。严冲丧命于暗箭之下。"
        result = extract_minimal_events_from_text(text)
        assert "赵拓" in result["deaths"]
        assert "老关" in result["deaths"]
        assert "严冲" in result["deaths"]

    def test_finds_death_by_jisha(self):
        text = "秦昭野将敌人击杀于剑下。"
        result = extract_minimal_events_from_text(text)
        assert result["deaths"] == []

    def test_returns_empty_for_no_events(self):
        text = "这是一个平静的章节，没有任何人死去。"
        result = extract_minimal_events_from_text(text)
        assert result["deaths"] == []
        assert result["key_events"] == []
        assert result["scene_changes"] == []

    def test_returns_empty_for_empty_text(self):
        result = extract_minimal_events_from_text("")
        assert result["deaths"] == []

    def test_no_false_positive_on_similar_words(self):
        text = "他想起了死去的师父，心中感慨万千。"
        result = extract_minimal_events_from_text(text)
        # "师父" should NOT be in deaths — it's a recollection, not a new death
        assert result["deaths"] == []


# ---------------------------------------------------------------------------
# StoryLedger.record_blocked_chapter
# ---------------------------------------------------------------------------


class TestRecordBlockedChapter:
    """测试 blocked chapter 的最小化 ledger 记录"""

    @pytest.fixture()
    def ledger(self, tmp_path: Path) -> StoryLedger:
        sl = StoryLedger(str(tmp_path))
        sl.ensure_initialized()
        return sl

    def test_creates_chapter_record_file(self, ledger: StoryLedger, tmp_path: Path):
        events = {"deaths": ["赵拓"], "key_events": [], "scene_changes": []}
        ledger.record_blocked_chapter(
            chapter_number=6,
            chapter_text="赵拓被秦昭野一剑斩杀。",
            extracted_events=events,
            metadata={"hard_gate_reason": "hard_gate_llm_consistency"},
        )
        record_path = tmp_path / "story_ledger" / "chapters" / "chapter_000006.json"
        assert record_path.exists()
        record = json.loads(record_path.read_text(encoding="utf-8"))
        assert record["chapter_number"] == 6
        assert record["blocked_chapter_derived"] is True
        assert "赵拓" in record["extracted_events"]["deaths"]

    def test_includes_chapter_excerpt(self, ledger: StoryLedger, tmp_path: Path):
        text = "这是一段很长的被阻断章节文本，包含了赵拓被斩杀的情节。"
        ledger.record_blocked_chapter(
            chapter_number=8,
            chapter_text=text,
            extracted_events={"deaths": [], "key_events": [], "scene_changes": []},
        )
        record_path = tmp_path / "story_ledger" / "chapters" / "chapter_000008.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        assert record["chapter_excerpt"] == text
        assert record["blocked_chapter_derived"] is True

    def test_truncates_long_excerpt(self, ledger: StoryLedger, tmp_path: Path):
        text = "字" * 1000
        ledger.record_blocked_chapter(
            chapter_number=13,
            chapter_text=text,
            extracted_events={"deaths": [], "key_events": [], "scene_changes": []},
        )
        record_path = tmp_path / "story_ledger" / "chapters" / "chapter_000013.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        assert len(record["chapter_excerpt"]) <= 503  # 500 + ellipsis char

    def test_updates_manifest_blocked_list(self, ledger: StoryLedger, tmp_path: Path):
        events = {"deaths": ["赵拓"], "key_events": [], "scene_changes": []}
        ledger.record_blocked_chapter(
            chapter_number=6,
            chapter_text="赵拓被斩杀。",
            extracted_events=events,
        )
        manifest_path = tmp_path / "story_ledger" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert 6 in manifest.get("blocked_chapters", [])

    def test_does_not_advance_last_recorded_chapter(self, ledger: StoryLedger, tmp_path: Path):
        # 先正常记录第5章
        ledger.record_chapter_update(
            chapter_number=5,
            chapter_text="第5章正常内容",
            global_summary_text="摘要",
            character_state_text="状态",
        )
        manifest_path = tmp_path / "story_ledger" / "manifest.json"
        manifest_before = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest_before["last_recorded_chapter"] == 5

        # 记录被阻断的第6章
        ledger.record_blocked_chapter(
            chapter_number=6,
            chapter_text="赵拓被斩杀。",
            extracted_events={"deaths": ["赵拓"], "key_events": [], "scene_changes": []},
        )
        manifest_after = json.loads(manifest_path.read_text(encoding="utf-8"))
        # last_recorded_chapter 不应超过 5
        assert manifest_after["last_recorded_chapter"] == 5
        # 但6应在 blocked 列表中
        assert 6 in manifest_after.get("blocked_chapters", [])

    def test_stores_metadata(self, ledger: StoryLedger, tmp_path: Path):
        ledger.record_blocked_chapter(
            chapter_number=6,
            chapter_text="赵拓被斩杀。",
            extracted_events={"deaths": ["赵拓"], "key_events": [], "scene_changes": []},
            metadata={"hard_gate_reason": "hard_gate_llm_consistency", "iteration": 3},
        )
        record_path = tmp_path / "story_ledger" / "chapters" / "chapter_000006.json"
        record = json.loads(record_path.read_text(encoding="utf-8"))
        assert record["metadata"]["hard_gate_reason"] == "hard_gate_llm_consistency"
        assert record["metadata"]["iteration"] == 3

    def test_multiple_blocked_chapters_tracked(self, ledger: StoryLedger, tmp_path: Path):
        for ch_num in (6, 8, 13, 18):
            ledger.record_blocked_chapter(
                chapter_number=ch_num,
                chapter_text=f"第{ch_num}章被阻断的内容。",
                extracted_events={"deaths": [], "key_events": [], "scene_changes": []},
            )
        manifest_path = tmp_path / "story_ledger" / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        blocked = manifest.get("blocked_chapters", [])
        assert set(blocked) == {6, 8, 13, 18}
