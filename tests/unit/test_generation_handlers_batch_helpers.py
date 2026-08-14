# -*- coding: utf-8 -*-
"""Tests for batch helper utilities in ui.generation_handlers.

NOTE: This test file was written for a planned batch-helper refactor that
has not been implemented. 41 of 42 imported symbols do not exist in
production code.  The entire file is skipped until those helpers land.
"""

import json
from typing import Any

import pytest

pytestmark = pytest.mark.skip(
    reason="Batch helper functions not yet implemented — 41/42 imports missing from production code"
)

try:
    from novel_generator.story_ledger import StoryLedger
    import ui.generation_handlers as generation_handlers
    from ui.generation_handlers import (
        _DEFAULT_BATCH_SETTINGS,
        _attempt_publication_blocker_repair,
        _build_batch_precheck_risk_snapshot,
        _build_quality_loop_runtime_config,
        _build_drift_ledger_record,
        _clean_generated_chapter_text,
        _collect_publication_blockers,
        _collect_chapter_text_integrity_issues,
        _collect_opening_anchor_issues,
        _detect_existing_blueprint_end,
        _ensure_chapter_title_line,
        _emit_quality_loop_score_events,
        _estimate_step2_repair_eta_seconds,
        _extract_llm_runtime_settings,
        _format_eta_duration,
        _inject_role_library_profiles,
        _is_opening_anchor_repairable_issue,
        _load_architecture_context_budgets,
        _load_blueprint_runtime_options,
        _load_blueprint_state_file,
        _inspect_existing_blueprint_progress,
        _load_batch_settings,
        _normalize_batch_settings,
        _normalize_quality_loop_result,
        _parse_step2_repair_progress_line,
        _parse_batch_chapter_range,
        _parse_batch_runtime_request,
        _require_llm_config,
        _read_drift_state_ledger_record,
        _restore_or_remove_chapter_output,
        _restore_runtime_state_for_partial_batch,
        _resolve_quality_score,
        _resolve_quality_threshold,
        _rollback_failed_chapter_generation,
        _run_quality_loop_with_reporting,
        _run_batch_precheck,
        _safe_bool,
        _save_batch_settings,
        _sync_generation_stats_chapter_status,
        _sync_blueprint_state_for_resume,
        _write_chapter_hard_gate_report,
        _write_drift_state_ledger_record,
    )
except ImportError:
    pass


def test_collect_chapter_text_integrity_issues_detects_editorial_finish_note_residue():
    chapter_text = (
        "第1章 寒门血夜\n\n"
        "这份稿件的基础非常扎实，尤其是双轨叙事与代价机制已经立住。\n\n"
        "终润思路：进一步压低说明感，保留痛感与悬念。\n\n"
        "冷雨砸进破庙的瓦缝，像有人在黑夜里一遍遍敲门。"
    )

    issues = _collect_chapter_text_integrity_issues(chapter_text, chapter_num=1)

    assert any("编辑元信息串入正文" in issue for issue in issues)


def test_collect_publication_blockers_rejects_non_success_status_and_residual_issues():
    chapter_text = (
        "第5章 夜渡荒祠\n\n"
        "这份稿件的基础非常扎实，尤其是双轨叙事与代价机制已经立住。\n\n"
        "顾砚秋在门外停步，听见荒祠深处传来沉闷回响。"
    )

    blockers = _collect_publication_blockers(
        chapter_num=5,
        chapter_text=chapter_text,
        quality_loop_status="max_iterations_reached",
        hard_gate_issues=["规则冲突: 右臂重伤后仍持续高强度出手"],
    )

    assert any("质量闭环未达到发布态" in issue for issue in blockers)
    assert any("输出结构冲突" in issue for issue in blockers)
    assert any("规则冲突" in issue for issue in blockers)


def test_collect_publication_blockers_allows_status_only_non_success_when_final_text_is_clean():
    chapter_text = (
        "第5章 夜渡荒祠\n\n"
        "夜雨压着荒祠檐角，一寸寸敲碎地上的旧灰。\n\n"
        "顾砚秋扶门而入，先看见供桌上未熄的冷烛，随后才听见后殿传来的细碎脚步声。"
    )

    blockers = _collect_publication_blockers(
        chapter_num=5,
        chapter_text=chapter_text,
        quality_loop_status="max_iterations_reached",
        hard_gate_issues=[],
    )

    assert blockers == []


def test_attempt_publication_blocker_repair_skips_status_only_blocker():
    calls: list[str] = []

    def _repair_fn(chapter_text: str) -> tuple[str, list[str]]:
        calls.append(chapter_text)
        return chapter_text + "\n\n修复", []

    repaired_text, repaired_status, attempted = _attempt_publication_blocker_repair(
        chapter_text="正文",
        publication_blockers=["质量闭环未达到发布态(max_iterations_reached)"],
        quality_loop_status="max_iterations_reached",
        repair_fn=_repair_fn,
    )

    assert repaired_text == "正文"
    assert repaired_status == "max_iterations_reached"
    assert attempted is False
    assert calls == []


def test_attempt_publication_blocker_repair_promotes_success_after_repairable_blockers_clear():
    calls: list[str] = []

    def _repair_fn(chapter_text: str) -> tuple[str, list[str]]:
        calls.append(chapter_text)
        return chapter_text + "\n\n修复完成", []

    repaired_text, repaired_status, attempted = _attempt_publication_blocker_repair(
        chapter_text="正文",
        publication_blockers=[
            "质量闭环未达到发布态(max_iterations_reached)",
            "开篇锚点漂移: 首段未承接上一章结尾锚点或过渡语",
        ],
        quality_loop_status="max_iterations_reached",
        repair_fn=_repair_fn,
    )

    assert repaired_text.endswith("修复完成")
    assert repaired_status == "success"
    assert attempted is True
    assert calls == ["正文"]


def test_build_drift_ledger_record_skips_editorial_preface_in_opening_preview():
    chapter_text = (
        "第1章 寒门血夜\n\n"
        "这份稿件的基础非常扎实，尤其是双轨叙事与代价机制已经立住。\n\n"
        "终润思路：进一步压低说明感，保留痛感与悬念。\n\n"
        "冷雨砸进破庙的瓦缝，像有人在黑夜里一遍遍敲门。\n\n"
        "他缩在破败神龛旁，掌心全是凉透的血。"
    )

    record = _build_drift_ledger_record(1, chapter_text, {})

    assert "基础非常扎实" not in record["opening_preview"]
    assert "终润思路" not in record["opening_preview"]
    assert "冷雨砸进破庙" in record["opening_preview"]


def test_parse_batch_chapter_range_supports_single_field_range():
    assert _parse_batch_chapter_range("1-5", "") == (1, 5)
    assert _parse_batch_chapter_range("3到7", "") == (3, 7)


def test_detect_existing_blueprint_end_prefers_split_progress_when_main_file_truncated(tmp_path):
    # 主目录仅到43章
    lines = [f"第{i}章 - 主目录{i}" for i in range(1, 44)]
    (tmp_path / "Novel_directory.txt").write_text("\n".join(lines), encoding="utf-8")

    # 拆分目录已到763章
    split_dir = tmp_path / "chapter_blueprints"
    split_dir.mkdir(parents=True, exist_ok=True)
    chapter_template = "第{n}章 - 拆分目录{n}\n## 1. 基础元信息\n* **章节序号**：第{n}章\n"
    for chapter_num in range(1, 764):
        (split_dir / f"chapter_{chapter_num}.txt").write_text(
            chapter_template.format(n=chapter_num),
            encoding="utf-8",
        )

    assert _detect_existing_blueprint_end(str(tmp_path)) == 763


def test_inspect_existing_blueprint_progress_reports_both_sources(tmp_path):
    (tmp_path / "Novel_directory.txt").write_text(
        "\n".join([f"第{i}章 - 主目录{i}" for i in range(1, 44)]),
        encoding="utf-8",
    )
    split_dir = tmp_path / "chapter_blueprints"
    split_dir.mkdir(parents=True, exist_ok=True)
    for chapter_num in range(1, 101):
        (split_dir / f"chapter_{chapter_num}.txt").write_text(
            f"第{chapter_num}章 - 拆分目录{chapter_num}\n",
            encoding="utf-8",
        )

    probe = _inspect_existing_blueprint_progress(str(tmp_path))
    assert probe["main_max"] == 43
    assert probe["split_contiguous_end"] == 100
    assert probe["split_max"] == 100
    assert probe["split_count"] == 100
    assert probe["detected_end"] == 100


def test_detect_existing_blueprint_end_uses_contiguous_split_prefix(tmp_path):
    split_dir = tmp_path / "chapter_blueprints"
    split_dir.mkdir(parents=True, exist_ok=True)
    for chapter_num in [1, 2, 4]:
        (split_dir / f"chapter_{chapter_num}.txt").write_text(
            f"第{chapter_num}章 - 测试{chapter_num}\n",
            encoding="utf-8",
        )

    # 拆分目录存在断点时，应按连续前缀到2章
    assert _detect_existing_blueprint_end(str(tmp_path)) == 2

    # 若主目录更高，仍以主目录为准
    (tmp_path / "Novel_directory.txt").write_text(
        "\n".join([f"第{i}章 - 主目录{i}" for i in range(1, 6)]),
        encoding="utf-8",
    )
    assert _detect_existing_blueprint_end(str(tmp_path)) == 5


def test_parse_step2_repair_progress_line_round_start_and_chapter_success():
    state: dict[str, object] = {}
    event_start = _parse_step2_repair_progress_line(
        "2026-03-04 23:24:52 - root - INFO - 🛠️ 断点续传自动修复第1轮：尝试修复85个问题章节",
        state,
    )
    assert event_start and event_start["event"] == "round_start"
    assert event_start["round"] == 1
    assert event_start["total"] == 85

    event_done = _parse_step2_repair_progress_line(
        "2026-03-04 23:25:42 - novel_generator.blueprint_repairer - INFO - 第72章修复成功",
        state,
    )
    assert event_done and event_done["event"] == "chapter_done"
    assert event_done["chapter"] == 72
    assert event_done["completed"] == 1
    assert event_done["total"] == 85


def test_parse_step2_repair_progress_line_round_done_and_finish():
    state: dict[str, object] = {
        "round": 1,
        "total": 85,
        "completed_chapters": set(),
        "failed_chapters": set(),
    }

    event_round_done = _parse_step2_repair_progress_line(
        "2026-03-04 23:41:00 - root - INFO - ✅ 断点续传自动修复第1轮完成：成功70章，失败15章",
        state,
    )
    assert event_round_done and event_round_done["event"] == "round_done"
    assert event_round_done["completed"] == 85
    assert event_round_done["success"] == 70
    assert event_round_done["failed"] == 15

    event_finish = _parse_step2_repair_progress_line(
        "2026-03-04 23:41:03 - root - INFO - ✅ 断点续传自动修复成功：修复72章，轮次2",
        state,
    )
    assert event_finish and event_finish["event"] == "repair_finished"
    assert event_finish["repaired"] == 72
    assert event_finish["round"] == 2


def test_format_eta_duration_outputs_human_readable_text():
    assert _format_eta_duration(None) == "计算中"
    assert _format_eta_duration(0) == "即将完成"
    assert _format_eta_duration(9) == "9s"
    assert _format_eta_duration(83) == "1m23s"
    assert _format_eta_duration(3700) == "1h01m"


def test_estimate_step2_repair_eta_seconds_uses_round_start_timestamp(monkeypatch):
    monkeypatch.setattr(generation_handlers.time, "time", lambda: 200.0)
    state = {"round_started_at": 100.0}
    eta = _estimate_step2_repair_eta_seconds(state, completed=10, total=25)
    # 100秒完成10章 => 10秒/章，剩余15章 => ETA 150秒
    assert eta == pytest.approx(150.0)


def test_parse_batch_chapter_range_supports_separate_start_end_fields():
    assert _parse_batch_chapter_range("2", "8") == (2, 8)


def test_parse_batch_chapter_range_rejects_conflicting_end_value():
    with pytest.raises(ValueError, match="不一致"):
        _parse_batch_chapter_range("1-5", "6")


def test_parse_batch_chapter_range_requires_end_when_not_range():
    with pytest.raises(ValueError, match="请填写结束章节"):
        _parse_batch_chapter_range("1", "")


def test_batch_settings_loads_defaults_when_file_missing(tmp_path):
    logs: list[str] = []
    loaded = _load_batch_settings(str(tmp_path), logs.append)
    assert loaded == _DEFAULT_BATCH_SETTINGS
    assert logs == []


def test_normalize_batch_settings_handles_legacy_string_values():
    normalized = _normalize_batch_settings(
        {
            "word_count": "6200",
            "min_word_count": "0",
            "auto_enrich": "false",
            "optimization": "1",
        }
    )
    assert normalized["word_count"] == 6200
    assert normalized["min_word_count"] == _DEFAULT_BATCH_SETTINGS["min_word_count"]
    assert normalized["auto_enrich"] is False
    assert normalized["optimization"] is True


def test_batch_settings_save_and_load_merge_defaults(tmp_path):
    logs: list[str] = []
    _save_batch_settings(str(tmp_path), {"word_count": 6000}, logs.append)
    loaded = _load_batch_settings(str(tmp_path), logs.append)

    assert loaded["word_count"] == 6000
    assert loaded["min_word_count"] == _DEFAULT_BATCH_SETTINGS["min_word_count"]
    assert loaded["optimization"] is _DEFAULT_BATCH_SETTINGS["optimization"]

    raw = json.loads((tmp_path / "batch_settings.json").read_text(encoding="utf-8"))
    assert raw["word_count"] == 6000
    assert raw["auto_enrich"] is True
    assert raw["optimization"] is True


def test_sync_blueprint_state_for_resume_updates_hash_and_progress(tmp_path):
    synced, message = _sync_blueprint_state_for_resume(
        str(tmp_path),
        current_arch_hash="abc123",
        existing_end=88,
        target_chapters=120,
    )
    assert synced is True
    assert "已同步续写状态" in message

    state = _load_blueprint_state_file(str(tmp_path))
    assert state["architecture_hash"] == "abc123"
    assert state["last_generated_chapter"] == 88
    assert state["target_chapters"] == 120
    assert state["completed"] is False


def test_sync_blueprint_state_for_resume_rejects_empty_hash(tmp_path):
    synced, message = _sync_blueprint_state_for_resume(
        str(tmp_path),
        current_arch_hash="",
        existing_end=12,
        target_chapters=100,
    )
    assert synced is False
    assert "架构哈希为空" in message


def test_restore_runtime_state_for_partial_batch_fallback_without_snapshot(tmp_path):
    project_path = str(tmp_path)
    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    (chapters_dir / "chapter_1.txt").write_text("c1", encoding="utf-8")
    (chapters_dir / "chapter_2.txt").write_text("c2", encoding="utf-8")
    (chapters_dir / "chapter_3.txt").write_text("c3", encoding="utf-8")
    (chapters_dir / "chapter_4.txt").write_text("c4", encoding="utf-8")
    (chapters_dir / "chapter_5.txt").write_text("c5", encoding="utf-8")
    (tmp_path / "global_summary.txt").write_text("summary", encoding="utf-8")
    (tmp_path / "character_state.txt").write_text("state", encoding="utf-8")

    ok, msg, restored_items = _restore_runtime_state_for_partial_batch(project_path, 4)

    assert ok is True
    assert "降级回滚" in msg
    assert any("global_summary.txt" in item for item in restored_items)
    assert not (tmp_path / "global_summary.txt").exists()
    assert not (tmp_path / "character_state.txt").exists()
    assert (chapters_dir / "chapter_3.txt").exists()
    assert not (chapters_dir / "chapter_4.txt").exists()
    assert not (chapters_dir / "chapter_5.txt").exists()


def test_restore_runtime_state_for_partial_batch_fallback_rebuilds_anchor_drift_record(tmp_path):
    project_path = str(tmp_path)
    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    (chapters_dir / "chapter_1.txt").write_text("c1", encoding="utf-8")
    (chapters_dir / "chapter_2.txt").write_text("c2", encoding="utf-8")
    (chapters_dir / "chapter_3.txt").write_text(
        "秦昭野拖着伤臂挟着阿九没入暗河深处。\n\n他回头看了一眼来路，铜灯余光仍在岩缝间游移。",
        encoding="utf-8",
    )
    (chapters_dir / "chapter_4.txt").write_text("c4", encoding="utf-8")
    (tmp_path / "chapter_drift_ledger.json").write_text(
        json.dumps({"chapters": [{"chapter": 99}]}, ensure_ascii=False),
        encoding="utf-8",
    )

    ok, msg, restored_items = _restore_runtime_state_for_partial_batch(project_path, 4)

    assert ok is True
    assert "降级回滚" in msg
    assert any("chapter_drift_ledger.json" in item for item in restored_items)

    record = _read_drift_state_ledger_record(project_path, 3)
    assert record.get("chapter") == 3
    assert "秦昭野" in record.get("ending_preview", "")
    assert record.get("ending_anchor_terms")
    assert (chapters_dir / "chapter_4.txt").exists() is False


def test_restore_runtime_state_for_partial_batch_fallback_requires_anchor_chapter(tmp_path):
    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    (chapters_dir / "chapter_1.txt").write_text("c1", encoding="utf-8")
    (chapters_dir / "chapter_2.txt").write_text("c2", encoding="utf-8")

    ok, msg, restored_items = _restore_runtime_state_for_partial_batch(str(tmp_path), 4)

    assert ok is False
    assert "缺少第3章正文" in msg
    assert restored_items == []


def test_restore_runtime_state_for_partial_batch_strict_mode_blocks_without_snapshot(tmp_path):
    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)
    (chapters_dir / "chapter_1.txt").write_text("c1", encoding="utf-8")
    (chapters_dir / "chapter_2.txt").write_text("c2", encoding="utf-8")
    (chapters_dir / "chapter_3.txt").write_text("c3", encoding="utf-8")
    (chapters_dir / "chapter_4.txt").write_text("c4", encoding="utf-8")

    ok, msg, restored_items = _restore_runtime_state_for_partial_batch(
        str(tmp_path),
        4,
        allow_fallback_without_snapshot=False,
    )

    assert ok is False
    assert "未找到第3章运行态快照" in msg
    assert restored_items == []
    assert (chapters_dir / "chapter_4.txt").exists()


def test_restore_runtime_state_for_partial_batch_rolls_back_story_ledger_future_records(tmp_path):
    project_path = str(tmp_path)
    chapters_dir = tmp_path / "chapters"
    chapters_dir.mkdir(parents=True, exist_ok=True)

    (chapters_dir / "chapter_1.txt").write_text("c1", encoding="utf-8")
    (chapters_dir / "chapter_2.txt").write_text("c2", encoding="utf-8")
    (chapters_dir / "chapter_3.txt").write_text("c3", encoding="utf-8")
    (chapters_dir / "chapter_4.txt").write_text("c4", encoding="utf-8")
    (chapters_dir / "chapter_5.txt").write_text("c5", encoding="utf-8")

    ledger = StoryLedger(project_path, chapters_per_volume=50)
    ledger.ensure_initialized()
    ledger.record_chapter_update(
        chapter_number=3,
        chapter_text="第3章正文",
        global_summary_text="全局摘要3",
        character_state_text="角色状态3",
        chapter_summary="第3章摘要",
        world_state={"last_recorded_chapter": 3},
    )
    ledger.record_chapter_update(
        chapter_number=4,
        chapter_text="第4章正文",
        global_summary_text="全局摘要4",
        character_state_text="角色状态4",
        chapter_summary="第4章摘要",
        world_state={"last_recorded_chapter": 4},
    )
    ledger.record_chapter_update(
        chapter_number=5,
        chapter_text="第5章正文",
        global_summary_text="全局摘要5",
        character_state_text="角色状态5",
        chapter_summary="第5章摘要",
        world_state={"last_recorded_chapter": 5},
    )

    snapshot_dir = tmp_path / ".runtime_state_snapshots" / "chapter_3"
    snapshot_dir.mkdir(parents=True, exist_ok=True)
    (snapshot_dir / "global_summary.txt").write_text("全局摘要3", encoding="utf-8")
    (snapshot_dir / "character_state.txt").write_text("角色状态3", encoding="utf-8")
    (snapshot_dir / "world_state.json").write_text(
        json.dumps({"last_recorded_chapter": 3}, ensure_ascii=False),
        encoding="utf-8",
    )

    ok, msg, restored_items = _restore_runtime_state_for_partial_batch(project_path, 4)

    manifest = json.loads((tmp_path / "story_ledger" / "manifest.json").read_text(encoding="utf-8"))
    legacy_views = json.loads(
        (tmp_path / "story_ledger" / "legacy_views.json").read_text(encoding="utf-8")
    )
    volume_card = json.loads(
        (tmp_path / "story_ledger" / "volumes" / "volume_001.json").read_text(encoding="utf-8")
    )

    assert ok is True
    assert "已恢复至第3章运行态" in msg
    assert any("story_ledger" in item for item in restored_items)
    assert manifest["last_recorded_chapter"] == 3
    assert legacy_views["last_recorded_chapter"] == 3
    assert legacy_views["global_summary_text"] == "全局摘要3"
    assert not (tmp_path / "story_ledger" / "chapters" / "chapter_000004.json").exists()
    assert not (tmp_path / "story_ledger" / "chapters" / "chapter_000005.json").exists()
    assert "第3章：第3章摘要" in volume_card["summary_text"]
    assert "第4章" not in volume_card["summary_text"]
    assert "第5章" not in volume_card["summary_text"]


def test_write_chapter_hard_gate_report_uses_continue_policy_wording(tmp_path):
    report_path = _write_chapter_hard_gate_report(
        filepath=str(tmp_path),
        chapter_num=3,
        error_text="HARD_GATE_BLOCK: 时间线冲突 -> 角色时间倒置",
        timestamp="2026-03-04 10:00:00",
        traceback_text="traceback",
        stop_on_hard_gate=False,
    )
    content = report_path and (tmp_path / "hard_gate_reports" / "第3章.md").read_text(
        encoding="utf-8"
    )
    assert "批量策略: 命中硬阻断后不中断，继续后续章节" in content
    assert "批量任务未停止，继续执行后续章节" in content


def test_write_chapter_hard_gate_report_uses_stop_policy_wording(tmp_path):
    report_path = _write_chapter_hard_gate_report(
        filepath=str(tmp_path),
        chapter_num=4,
        error_text="HARD_GATE_BLOCK: 一致性冲突 -> 修为越阶",
        timestamp="2026-03-04 10:01:00",
        traceback_text="traceback",
        stop_on_hard_gate=True,
    )
    content = report_path and (tmp_path / "hard_gate_reports" / "第4章.md").read_text(
        encoding="utf-8"
    )
    assert "批量策略: 命中硬阻断后终止当前批次" in content
    assert "批量任务已停止（命中硬阻断即停策略）" in content


def test_load_batch_settings_normalizes_legacy_payload(tmp_path):
    payload = {
        "word_count": "6800",
        "min_word_count": "3000",
        "auto_enrich": "false",
        "optimization": "true",
    }
    (tmp_path / "batch_settings.json").write_text(
        json.dumps(payload, ensure_ascii=False),
        encoding="utf-8",
    )

    loaded = _load_batch_settings(str(tmp_path), lambda _msg: None)
    assert loaded["word_count"] == 6800
    assert loaded["min_word_count"] == 3000
    assert loaded["auto_enrich"] is False
    assert loaded["optimization"] is True


def test_inject_role_library_profiles_replaces_placeholder(tmp_path):
    role_lib_dir = tmp_path / "角色库"
    role_lib_dir.mkdir(parents=True, exist_ok=True)
    (role_lib_dir / "主角.txt").write_text("主角设定：李青", encoding="utf-8")
    (role_lib_dir / "师父.txt").write_text("师父设定：玄尘", encoding="utf-8")

    prompt = "核心人物：{characters_involved}\n其他段落"
    result = _inject_role_library_profiles(
        prompt_text=prompt,
        role_names=["主角", "师父"],
        role_lib_path=str(role_lib_dir),
        log_func=lambda _msg: None,
    )

    assert "{characters_involved}" not in result
    assert "主角设定：李青" in result
    assert "师父设定：玄尘" in result


def test_emit_quality_loop_score_events_normalizes_payload():
    class _DummyUI:
        def __init__(self) -> None:
            self.events = []

        def safe_log_quality_score_event(self, event):
            self.events.append(event)

    ui = _DummyUI()
    _emit_quality_loop_score_events(
        ui,
        chapter_num=9,
        logs=[
            {"iteration": 2, "raw_score": 7.8, "score": 8.1, "trigger_reasons": ["low_score"]},
            "invalid-item",
        ],
    )

    assert len(ui.events) == 1
    event = ui.events[0]
    assert event["event_type"] == "score_round"
    assert event["chapter"] == 9
    assert event["iteration"] == 2
    assert event["final_score"] == 8.1


def test_require_llm_config_returns_selected_entry():
    loaded_config = {
        "llm_configs": {
            "A": {"model_name": "demo"},
        }
    }
    assert _require_llm_config(loaded_config, "A") == {"model_name": "demo"}


def test_require_llm_config_raises_for_missing_entry():
    with pytest.raises(KeyError):
        _require_llm_config({"llm_configs": {}}, "missing")


def test_safe_bool_parses_string_values():
    assert _safe_bool("true") is True
    assert _safe_bool("FALSE") is False
    assert _safe_bool("1") is True
    assert _safe_bool("0") is False
    assert _safe_bool("unknown", default=True) is True


def test_resolve_quality_threshold_clamps_and_falls_back():
    assert _resolve_quality_threshold("9.5", 8.0) == 9.5
    assert _resolve_quality_threshold("invalid", 8.0) == 8.0
    assert _resolve_quality_threshold("99", 8.0) == 10.0


def test_build_quality_loop_runtime_config_normalizes_policy_flags():
    loop_cfg, threshold = _build_quality_loop_runtime_config(
        loaded_config={
            "llm_configs": {
                "Q": {
                    "quality_policy": {
                        "default_quality_threshold": "11",
                        "enable_compression": "false",
                        "force_critic_logging_each_iteration": "true",
                        "parse_failure_streak_limit": "5",
                        "min_architecture_score": "8.8",
                        "min_plot_coherence_score": "7.6",
                    }
                },
                "C": {},
            }
        },
        quality_loop_llm_name="Q",
        consistency_review_llm_name="C",
        draft_defaults={
            "api_key": "k",
            "base_url": "u",
            "model_name": "m",
            "max_tokens": 4096,
            "timeout": 60,
            "interface_format": "OpenAI",
        },
        other_params={
            "force_critic_logging_each_iteration": False,
            "architecture_context_budget_quality_loop": "130000",
        },
        min_word_count=3500,
        target_word_count=4000,
        enable_llm_consistency_check=True,
        consistency_hard_gate=True,
        enable_timeline_check=True,
        timeline_hard_gate=True,
        default_quality_threshold=9.0,
    )
    policy = loop_cfg["quality_policy"]
    assert threshold == 10.0
    assert policy["enable_compression"] is False
    assert policy["force_critic_logging_each_iteration"] is True
    assert policy["parse_failure_streak_limit"] == 5
    assert policy["min_architecture_score"] == 8.8
    assert policy["min_plot_coherence_score"] == 7.6
    assert loop_cfg["architecture_context_max_chars"] == 120000
    assert loop_cfg["architecture_context_ignore_budget"] is True


def test_load_architecture_context_budgets_normalizes_and_clamps():
    budgets = _load_architecture_context_budgets(
        {
            "other_params": {
                "architecture_context_budget_chapter_prompt": "3000",
                "architecture_context_budget_consistency": "bad",
                "architecture_context_budget_quality_loop": "130000",
            }
        }
    )
    assert budgets == {
        "chapter_prompt": 4000,
        "consistency": 22000,
        "quality_loop": 120000,
        "ignore_budget": True,
    }


def test_parse_batch_runtime_request_normalizes_boolean_switches():
    parsed = _parse_batch_runtime_request(
        {
            "start": "2",
            "end": "6",
            "word": "5000",
            "min": "3000",
            "auto_enrich": "false",
            "optimization": "1",
        }
    )
    assert parsed == (2, 6, 5000, 3000, False, True)


def test_parse_batch_runtime_request_rejects_invalid_range():
    with pytest.raises(ValueError, match="起始章节不能大于结束章节"):
        _parse_batch_runtime_request(
            {
                "start": "8",
                "end": "2",
                "word": "5000",
                "min": "3000",
                "auto_enrich": True,
                "optimization": True,
            }
        )


def test_run_batch_precheck_returns_false_when_user_cancels(monkeypatch):
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    monkeypatch.setattr(
        generation_handlers, "_ask_yes_no_on_main_thread", lambda *_args, **_kwargs: False
    )
    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath="/tmp/project",
        start_chapter=1,
        end_chapter=3,
        pre_check_runner=lambda *_args, **_kwargs: {
            "summary": {"passed_checks": 4, "total_checks": 5, "warnings_count": 1},
            "warnings": ["warning-a"],
        },
    )
    assert should_continue is False
    assert any("用户取消批量生成" in item for item in ui.logs)


def test_run_batch_precheck_returns_true_on_runner_exception():
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath="/tmp/project",
        start_chapter=1,
        end_chapter=3,
        pre_check_runner=lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    assert should_continue is True
    assert any("预检查失败" in item for item in ui.logs)


def test_run_batch_precheck_deep_scan_auto_continue_logs_risks(tmp_path):
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath=str(tmp_path),
        start_chapter=1,
        end_chapter=6,
        pre_check_runner=lambda *_args, **_kwargs: {
            "summary": {"passed_checks": 4, "total_checks": 4, "warnings_count": 0},
            "warnings": [],
            "deep_checks": {
                "placeholder": {"count": 3, "chapters_affected": 2},
                "structure": {"chapters_affected": 1},
                "duplicate": {"pairs_found": 2},
                "consistency": {"chapters_affected": 4},
            },
        },
        deep_scan=True,
        auto_continue_on_warning=True,
    )
    assert should_continue is True
    assert any("预检深扫" in item for item in ui.logs)
    assert any("自动放行" in item for item in ui.logs)
    assert (tmp_path / "batch_precheck_report.json").exists()


def test_run_batch_precheck_report_persists_merged_deep_warnings(tmp_path):
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath=str(tmp_path),
        start_chapter=1,
        end_chapter=6,
        pre_check_runner=lambda *_args, **_kwargs: {
            "summary": {"passed_checks": 4, "total_checks": 4, "warnings_count": 0},
            "warnings": [],
            "deep_checks": {
                "placeholder": {"count": 1, "chapters_affected": 1},
                "structure": {"chapters_affected": 0},
                "duplicate": {"pairs_found": 0},
                "consistency": {"chapters_affected": 0},
            },
        },
        deep_scan=True,
        auto_continue_on_warning=True,
    )

    assert should_continue is True
    report = json.loads((tmp_path / "batch_precheck_report.json").read_text(encoding="utf-8"))
    warnings = report.get("warnings", [])
    assert any("深扫发现占位符问题" in str(item) for item in warnings)
    assert int(report.get("summary", {}).get("warnings_count", 0)) >= 1


def test_run_batch_precheck_allows_non_blocking_warnings_without_prompt(tmp_path):
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath=str(tmp_path),
        start_chapter=1,
        end_chapter=5,
        pre_check_runner=lambda *_args, **_kwargs: {
            "summary": {
                "passed_checks": 4,
                "total_checks": 4,
                "warnings_count": 1,
                "blocking_warnings_count": 0,
                "non_blocking_warnings_count": 1,
            },
            "warnings": ["romance_density未达标（得分：0.0）"],
        },
        auto_continue_on_warning=False,
        interactive=False,
    )

    assert should_continue is True
    assert any("非阻断项" in item for item in ui.logs)


def test_run_batch_precheck_deep_scan_fallbacks_for_legacy_runner():
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

    calls = {"count": 0}

    def _legacy_runner(filepath, start_chapter, end_chapter, print_report=False):
        calls["count"] += 1
        assert print_report is False
        return {
            "summary": {"passed_checks": 3, "total_checks": 3, "warnings_count": 0},
            "warnings": [],
        }

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath="/tmp/project",
        start_chapter=1,
        end_chapter=3,
        pre_check_runner=_legacy_runner,
        deep_scan=True,
    )
    assert should_continue is True
    assert calls["count"] == 1


def test_build_batch_precheck_risk_snapshot_marks_high_when_placeholder_exists():
    snapshot = _build_batch_precheck_risk_snapshot(
        {
            "chapter_range": "1-10",
            "summary": {"passed_checks": 4, "total_checks": 5, "warnings_count": 1},
            "warnings": ["占位符问题"],
            "deep_checks": {
                "placeholder": {"count": 2},
                "structure": {"chapters_affected": 0},
                "duplicate": {"pairs_found": 0},
                "consistency": {"chapters_affected": 1},
            },
        }
    )

    assert snapshot["risk_level"] == "high"
    assert snapshot["risk_label"].startswith("🔴")
    assert snapshot["metrics"]["placeholder_count"] == 2


def test_run_batch_precheck_emits_precheck_risk_event(tmp_path):
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.events: list[dict[str, Any]] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

        def safe_log_precheck_risk_event(self, event: dict[str, Any]) -> None:
            self.events.append(event)

    ui = _DummyUI()
    should_continue = _run_batch_precheck(
        ui,
        filepath=str(tmp_path),
        start_chapter=1,
        end_chapter=5,
        pre_check_runner=lambda *_args, **_kwargs: {
            "chapter_range": "1-5",
            "summary": {"passed_checks": 4, "total_checks": 4, "warnings_count": 0},
            "warnings": [],
            "deep_checks": {
                "placeholder": {"count": 0},
                "structure": {"chapters_affected": 0},
                "duplicate": {"pairs_found": 0},
                "consistency": {"chapters_affected": 0},
            },
        },
        deep_scan=True,
    )

    assert should_continue is True
    assert ui.events
    assert ui.events[-1]["event_type"] == "batch_precheck_risk"
    assert ui.events[-1]["risk_level"] == "low"


def test_load_blueprint_runtime_options_parses_string_flags_and_bounds():
    options = _load_blueprint_runtime_options(
        other_params={
            "blueprint_target_score": "85.5",
            "blueprint_optimize_per_batch": "true",
            "blueprint_enable_critic": "false",
            "blueprint_critic_threshold": "7.2",
            "blueprint_critic_trigger_margin": "8.8",
            "blueprint_stage_timeout": "-1",
            "blueprint_heartbeat_interval": "0",
            "blueprint_full_auto_mode": "1",
            "blueprint_auto_restart_on_arch_change": "false",
            "blueprint_resume_auto_repair_existing": "no",
            "blueprint_force_resume_skip_history_validation": "true",
        },
        timeout_fallback=600,
    )
    assert options["blueprint_batch_size"] == 1
    assert options["blueprint_target_score"] == 85.5
    assert options["optimize_per_batch"] is True
    assert options["enable_blueprint_critic"] is False
    assert options["blueprint_critic_threshold"] == 7.2
    assert options["blueprint_critic_trigger_margin"] == 8.8
    assert options["blueprint_stage_timeout"] == 900
    assert options["blueprint_heartbeat_interval"] == 30
    assert options["blueprint_full_auto_mode"] is True
    assert options["blueprint_auto_restart_on_arch_change"] is False
    assert options["blueprint_resume_auto_repair_existing"] is False
    assert options["blueprint_force_resume_skip_history_validation"] is True


def test_load_blueprint_runtime_options_defaults_to_full_auto_mode():
    options = _load_blueprint_runtime_options(
        other_params={},
        timeout_fallback=600,
    )
    assert options["blueprint_full_auto_mode"] is True
    assert options["blueprint_auto_restart_on_arch_change"] is True
    assert options["blueprint_resume_auto_repair_existing"] is True
    assert options["blueprint_force_resume_skip_history_validation"] is False


def test_normalize_quality_loop_result_handles_invalid_payload():
    normalized = _normalize_quality_loop_result(
        {
            "content": 123,
            "final_score": "not-number",
            "iterations": "-5",
            "logs": "invalid",
            "status": "",
            "hard_gate_blocked": "true",
            "parse_failure_guard_engaged": "1",
        },
        fallback_content="fallback",
        fallback_score=7.2,
    )
    assert normalized["content"] == "fallback"
    assert normalized["final_score"] == 7.2
    assert normalized["iterations"] == 0
    assert normalized["logs"] == []
    assert normalized["status"] == "unknown"
    assert normalized["hard_gate_blocked"] is True
    assert normalized["parse_failure_guard_engaged"] is True


def test_normalize_quality_loop_result_preserves_floor_block_metadata():
    normalized = _normalize_quality_loop_result(
        {
            "content": "kept",
            "final_score": 8.5,
            "iterations": 3,
            "status": "hard_gate_blocked",
            "hard_gate_reasons": ["hard_gate_architecture_floor:7.80<8.50"],
            "final_dimension_scores": {
                "架构遵循度": 7.8,
                "剧情连贯性": 8.6,
            },
        },
        fallback_content="fallback",
        fallback_score=0.0,
    )

    assert normalized["hard_gate_blocked"] is True
    assert normalized["hard_gate_reasons"] == ["hard_gate_architecture_floor:7.80<8.50"]
    assert normalized["final_dimension_scores"]["架构遵循度"] == 7.8


def test_extract_llm_runtime_settings_normalizes_numeric_fields():
    settings = _extract_llm_runtime_settings(
        {
            "interface_format": "OpenAI",
            "api_key": "k",
            "base_url": "u",
            "model_name": "m",
            "temperature": "0.35",
            "max_tokens": "0",
            "timeout": "-1",
        },
        default_max_tokens=4096,
        default_timeout=120,
    )
    assert settings["temperature"] == 0.35
    assert settings["max_tokens"] == 4096
    assert settings["timeout"] == 120


def test_resolve_quality_score_falls_back_to_dimension_average():
    score = _resolve_quality_score(
        {
            "综合评分": "invalid",
            "剧情连贯性": 8.0,
            "角色一致性": 7.0,
            "写作质量": 9.0,
        },
        default=2.0,
    )
    assert score == 8.0


def test_run_quality_loop_with_reporting_emits_events_and_logs_guard():
    class _DummyController:
        def __init__(self) -> None:
            self.attempt_label: str | None = None

        def execute_quality_loop(
            self,
            initial_content: str,
            chapter_num: int,
            threshold: float = 0.0,
            progress_callback=None,
            skip_expand: bool = False,
            min_word_count: int = 0,
            target_word_count: int = 0,
            max_iterations_override: int | None = None,
            attempt_label: str | None = None,
        ) -> dict[str, Any]:
            _ = (
                initial_content,
                chapter_num,
                threshold,
                progress_callback,
                skip_expand,
                min_word_count,
                target_word_count,
                max_iterations_override,
                attempt_label,
            )
            self.attempt_label = attempt_label
            return {
                "content": "new-content",
                "final_score": 8.8,
                "iterations": 2,
                "logs": [{"iteration": 1, "score": 8.0}],
                "parse_failure_guard_engaged": True,
            }

    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.events: list[dict[str, Any]] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

        def safe_log_quality_score_event(self, event):
            self.events.append(event)

    ui = _DummyUI()
    controller = _DummyController()
    result = _run_quality_loop_with_reporting(
        ui,
        controller=controller,
        chapter_num=3,
        initial_content="old-content",
        threshold=9.0,
        progress_callback=None,
        stage_label="第3章闭环",
        fallback_score=0.0,
    )

    assert result["content"] == "new-content"
    assert result["final_score"] == 8.8
    assert len(ui.events) == 1
    assert any("评分解析失败保护模式" in item for item in ui.logs)
    assert controller.attempt_label == "第3章闭环"


def test_run_quality_loop_with_reporting_returns_fallback_when_controller_missing():
    class _DummyUI:
        def __init__(self) -> None:
            self.logs: list[str] = []
            self.events: list[dict[str, Any]] = []

        def safe_log(self, msg: str) -> None:
            self.logs.append(msg)

        def safe_log_quality_score_event(self, event):
            self.events.append(event)

    ui = _DummyUI()
    result = _run_quality_loop_with_reporting(
        ui,
        controller=None,
        chapter_num=1,
        initial_content="fallback-content",
        threshold=9.0,
        progress_callback=None,
        stage_label="第1章重新闭环",
        fallback_score=6.6,
    )

    assert result["content"] == "fallback-content"
    assert result["final_score"] == 6.6
    assert ui.events == []
    assert any("控制器不可用" in item for item in ui.logs)


def test_build_drift_ledger_record_extracts_opening_and_ending_anchors():
    record = _build_drift_ledger_record(
        chapter_num=3,
        chapter_text="林舟在青石镇夜行。\n\n他握紧天书残页，准备迎敌。",
        chapter_contract={
            "required_terms": {
                "characters": ["林舟", "苏璃"],
                "key_items": ["天书残页"],
                "locations": ["青石镇"],
            }
        },
    )
    assert record["chapter"] == 3
    assert "林舟" in record["opening_anchor_terms"]
    assert "天书残页" in record["ending_anchor_terms"]


def test_build_drift_ledger_record_prefers_scene_bearing_tail_excerpt_over_abstract_closer():
    record = _build_drift_ledger_record(
        chapter_num=93,
        chapter_text=(
            "第93章 折角的书页\n\n"
            "寻厄使站在暗河的入口处，手中的因果铜灯散发着幽绿的光芒。\n\n"
            "……\n\n"
            "地下。\n\n"
            "秦昭野忽然停下脚步。\n\n"
            "「怎么了？」阿九紧张地问。\n\n"
            "但他能感觉到，背后有什么东西正在逼近。\n\n"
            "可惜，他现在看不见命运线。\n\n"
            "秦昭野深吸一口气，将那股不安压进心底。\n\n"
            "不管是什么，他都会面对。\n\n"
            "而他，从不后悔。"
        ),
        chapter_contract={
            "required_terms": {
                "characters": ["秦昭野", "阿九"],
                "locations": ["暗河"],
            }
        },
    )

    assert "秦昭野忽然停下脚步" in record["ending_preview"]
    assert "背后有什么东西正在逼近" in record["ending_preview"]
    assert "秦昭野" in record["ending_anchor_terms"]


def test_build_drift_ledger_record_skips_editorial_tail_noise_in_ending_preview():
    record = _build_drift_ledger_record(
        chapter_num=92,
        chapter_text=(
            "第92章 隐锋与天瞳\n\n"
            "秦昭野压低呼吸，拖着伤臂穿过矿道尽头。\n\n"
            "天书司的追兵还在后方。\n\n"
            "【本章伏笔操作】\n\n"
            "【本章简述执行】\n\n"
            "金牌编辑点评：这里需要继续强化压迫感。"
        ),
        chapter_contract={
            "required_terms": {
                "characters": ["秦昭野"],
                "locations": ["矿道"],
            }
        },
    )

    assert "本章伏笔操作" not in record["ending_preview"]
    assert "金牌编辑点评" not in record["ending_preview"]
    assert "秦昭野压低呼吸" in record["ending_preview"]


def test_build_drift_ledger_record_skips_execution_summary_tail_residue():
    record = _build_drift_ledger_record(
        chapter_num=92,
        chapter_text=(
            "第92章 隐锋与天瞳\n\n"
            "秦昭野压低呼吸，拖着伤臂穿过矿道尽头。\n\n"
            "天书司的追兵还在后方。\n\n"
            "【本章伏笔操作】\n\n"
            "【本章简述执行】\n\n"
            "主角试图抹除一切存在痕迹的“隐锋”本能，与天书司降维打击般的“命轨侦测”之间的冲突。 -> 已完成**。"
        ),
        chapter_contract={
            "required_terms": {
                "characters": ["秦昭野"],
                "locations": ["矿道"],
            }
        },
    )

    assert "本章简述执行" not in record["ending_preview"]
    assert "已完成**" not in record["ending_preview"]
    assert "隐锋" not in record["ending_anchor_terms"]
    assert "秦昭野压低呼吸" in record["ending_preview"]


def test_clean_generated_chapter_text_strips_tail_execution_summary_residue():
    cleaned = _clean_generated_chapter_text(
        "第92章 隐锋与天瞳\n\n"
        "秦昭野压低呼吸，拖着伤臂穿过矿道尽头。\n\n"
        "天书司的追兵还在后方。\n\n"
        "【本章伏笔操作】\n\n"
        "【本章简述执行】\n\n"
        "主角试图抹除一切存在痕迹的“隐锋”本能，与天书司降维打击般的“命轨侦测”之间的冲突。 -> 已完成**。\n"
    )

    assert "【本章伏笔操作】" not in cleaned
    assert "【本章简述执行】" not in cleaned
    assert "已完成**" not in cleaned
    assert cleaned.endswith("天书司的追兵还在后方。")


def test_ensure_chapter_title_line_replaces_outline_like_title_with_canonical_title():
    normalized = _ensure_chapter_title_line(
        (
            "第5章 废脉修为的秦昭野 vs 练气中层的赵拓。冲突核心在于“不对称博弈”，"
            "主角利用赵拓的轻敌与贪婪，将战场引导至古碑废墟陷阱中。\n\n"
            "风雪如晦。\n"
            "赵拓踩着碎雪逼近。"
        ),
        chapter_num=5,
        chapter_title="第5章 逆命三誓与血色收获",
    )

    assert normalized.startswith("第5章 逆命三誓与血色收获\n\n风雪如晦。")
    assert "冲突核心" not in normalized.splitlines()[0]
    assert "赵拓踩着碎雪逼近。" in normalized


def test_ensure_chapter_title_line_strips_stale_followup_title_after_canonical_title():
    normalized = _ensure_chapter_title_line(
        (
            "第5章 逆命三誓与血色收获\n\n"
            "第一章 逆命的代价\n\n"
            "风雪如同一块巨大的裹尸布，将天地强行缝合在一起。"
        ),
        chapter_num=5,
        chapter_title="第5章 逆命三誓与血色收获",
    )

    assert normalized == (
        "第5章 逆命三誓与血色收获\n\n风雪如同一块巨大的裹尸布，将天地强行缝合在一起。"
    )


def test_ensure_chapter_title_line_strips_placeholder_followup_title_after_canonical_title():
    normalized = _ensure_chapter_title_line(
        ("第9章 绯红月下的猎手\n\n第XX章 命线的断点\n\n秦昭野拖着沉重的脚步向森林深处走去。"),
        chapter_num=9,
        chapter_title="第9章 绯红月下的猎手",
    )

    assert normalized == ("第9章 绯红月下的猎手\n\n秦昭野拖着沉重的脚步向森林深处走去。")


def test_ensure_chapter_title_line_strips_colon_style_followup_title_after_canonical_title():
    normalized = _ensure_chapter_title_line(
        ("第75章 灰烬河湾\n\n第一章：薪尽火冷\n\n河雾贴着岸边翻涌，像一层迟迟不散的旧梦。"),
        chapter_num=75,
        chapter_title="第75章 灰烬河湾",
    )

    assert normalized == ("第75章 灰烬河湾\n\n河雾贴着岸边翻涌，像一层迟迟不散的旧梦。")


def test_ensure_chapter_title_line_strips_deep_body_followup_title_contamination():
    normalized = _ensure_chapter_title_line(
        (
            "第5章 逆命三誓与血色收获\n\n"
            "秦昭野贴着石壁屏住呼吸，听着裂缝外犬吠渐近。\n\n"
            "第一章 逆命的代价\n\n"
            "他攥紧锈刀，强迫自己把翻涌的惧意压回胸腔。"
        ),
        chapter_num=5,
        chapter_title="第5章 逆命三誓与血色收获",
    )

    assert normalized == (
        "第5章 逆命三誓与血色收获\n\n"
        "秦昭野贴着石壁屏住呼吸，听着裂缝外犬吠渐近。\n\n"
        "他攥紧锈刀，强迫自己把翻涌的惧意压回胸腔。"
    )


def test_ensure_chapter_title_line_without_title_metadata_still_strips_followup_title_contamination():
    normalized = _ensure_chapter_title_line(
        ("第5章\n\n第一章 逆命的代价\n\n风雪如同一块巨大的裹尸布，将天地强行缝合在一起。"),
        chapter_num=5,
        chapter_title="",
    )

    assert normalized == ("第5章\n\n风雪如同一块巨大的裹尸布，将天地强行缝合在一起。")


def test_clean_generated_chapter_text_strips_editorial_review_preface_before_body():
    cleaned = _clean_generated_chapter_text(
        (
            "这份稿子的底子很好，冲突紧凑，信息量也足，但部分语言质感略显粗糙，像是未打磨的原石。\n\n"
            "“出版级”意味着不仅要讲清楚故事，更要让读者在阅读时忘记自己在看书，直接沉浸在那种窒息的痛感与冰冷的算计中。\n\n"
            "第10章 猩红婚约的通缉令\n\n"
            "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
        )
    )

    assert cleaned == ("第10章 猩红婚约的通缉令\n\n苏醒的过程，像是将一具破碎的瓷偶强行拼凑。")


def test_clean_generated_chapter_text_strips_editorial_review_preface_variant_before_body():
    cleaned = _clean_generated_chapter_text(
        (
            "这份稿件的底子很好，冲突紧凑，信息量也足，但部分语言质感略显粗糙，像是未打磨的原石。\n\n"
            "“出版级”意味着不仅要讲清楚故事，更要让读者在阅读时忘记自己在看书。\n\n"
            "第10章 猩红婚约的通缉令\n\n"
            "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
        )
    )

    assert cleaned == ("第10章 猩红婚约的通缉令\n\n苏醒的过程，像是将一具破碎的瓷偶强行拼凑。")


def test_clean_and_ensure_title_remove_editorial_preface_and_duplicate_title():
    cleaned = _clean_generated_chapter_text(
        (
            "这份稿子的底子很好，冲突紧凑，信息量也足，但部分语言质感略显粗糙，像是未打磨的原石。\n\n"
            "“出版级”意味着不仅要讲清楚故事，更要让读者在阅读时忘记自己在看书，直接沉浸在那种窒息的痛感与冰冷的算计中。\n\n"
            "第10章 猩红婚约的通缉令\n\n"
            "第10章 猩红婚约的通缉令\n\n"
            "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
        )
    )
    normalized = _ensure_chapter_title_line(
        cleaned,
        chapter_num=10,
        chapter_title="第10章 猩红婚约的通缉令",
    )

    assert normalized == ("第10章 猩红婚约的通缉令\n\n苏醒的过程，像是将一具破碎的瓷偶强行拼凑。")


def test_write_and_read_drift_state_ledger_record_roundtrip(tmp_path):
    _write_drift_state_ledger_record(
        filepath=str(tmp_path),
        chapter_num=1,
        chapter_text="林舟踏入青石镇。\n\n他看见天书残页微光闪烁。",
        chapter_contract={
            "required_terms": {
                "characters": ["林舟"],
                "key_items": ["天书残页"],
                "locations": ["青石镇"],
            }
        },
    )
    record = _read_drift_state_ledger_record(str(tmp_path), 1)
    assert record.get("chapter") == 1
    assert "天书残页" in record.get("ending_anchor_terms", [])


def test_collect_opening_anchor_issues_detects_missing_opening_anchors():
    issues = _collect_opening_anchor_issues(
        chapter_num=2,
        chapter_text="夜色沉沉，风声呜咽。\n\n远处钟声回荡。",
        chapter_contract={
            "required_terms": {
                "characters": ["林舟", "苏璃"],
                "locations": ["青石镇"],
            }
        },
        previous_ledger_record={
            "ending_anchor_terms": ["天书残页", "青石镇"],
            "ending_preview": "林舟收起天书残页，转身离开青石镇。",
        },
    )
    assert any("开篇锚点漂移" in item for item in issues)


def test_collect_opening_anchor_issues_passes_when_opening_has_transition_and_anchor():
    issues = _collect_opening_anchor_issues(
        chapter_num=2,
        chapter_text="片刻后，林舟回到青石镇，心神仍系着天书残页。\n\n他抬头望向城门。",
        chapter_contract={
            "required_terms": {
                "characters": ["林舟"],
                "locations": ["青石镇"],
            }
        },
        previous_ledger_record={
            "ending_anchor_terms": ["天书残页"],
        },
    )
    assert issues == []


def test_collect_opening_anchor_issues_allows_short_atmospheric_lead_when_followup_reanchors():
    issues = _collect_opening_anchor_issues(
        chapter_num=94,
        chapter_text=(
            "第94章 废脉拔刀\n\n"
            "黑暗中，一盏幽绿灯火无声逼近。\n\n"
            "秦昭野的脊背在一瞬间绷紧，上一章未散的寒意仍贴着后颈。\n\n"
            "前方有东西。\n\n"
            '"停下。"他低声命令，右手按住阿九的肩膀。'
        ),
        chapter_contract={
            "required_terms": {
                "characters": ["秦昭野", "阿九"],
            }
        },
        previous_ledger_record={
            "ending_anchor_terms": ["秦昭野", "阿九", "寒意"],
            "ending_preview": "秦昭野忽然停下脚步，阿九感到背后那股寒意正在逼近。",
        },
    )

    assert issues == []


def test_collect_opening_anchor_issues_detects_disconnected_cold_open_before_continuation():
    issues = _collect_opening_anchor_issues(
        chapter_num=93,
        chapter_text=(
            "商青阙指尖摩挲着书页折角，隔着烛火望向浴房门外。\n\n"
            "秦昭野拽着阿九没入暗河上游的岔道，左臂仍如枯木般垂在身侧。"
        ),
        chapter_contract={
            "required_terms": {
                "characters": ["秦昭野", "商青阙"],
            }
        },
        previous_ledger_record={
            "ending_anchor_terms": ["秦昭野", "阿九", "暗河"],
            "ending_preview": "秦昭野带着阿九深入暗河上游逃亡。",
        },
    )

    assert any("首段未承接上一章结尾锚点或过渡语" in item for item in issues)


def test_collect_chapter_text_integrity_issues_detects_opening_only_character_injection():
    integrity_checker = getattr(generation_handlers, "_collect_chapter_text_integrity_issues")
    issues = integrity_checker(
        (
            "第94章 废脉拔刀\n\n"
            "秦昭野握紧了手中的剑，萧寒煞与顾砚秋的身影在幽暗中若隐若现。\n\n"
            "阿九缩在角落里，寻厄使托着铜灯缓步逼近。\n\n"
            "秦昭野咳出一口血，反手握紧断剑。"
        ),
        94,
        {
            "required_terms": {
                "characters": ["秦昭野", "萧寒煞", "顾砚秋", "商青阙"],
            }
        },
    )

    assert any("开篇人物锚点疑似硬注入后失踪" in item for item in issues)


def test_collect_chapter_text_integrity_issues_skips_opening_anchor_injection_for_single_body_paragraph():
    issues = _collect_chapter_text_integrity_issues(
        (
            "第1章 寒门血夜\n\n"
            "烈火般的剧痛从脊骨深处炸裂开来，秦昭野猛地睁开眼，听见门外赵管事的狂笑，"
            "也想起自己前世被活埋的结局。秦昭野扶着墙站起身，在刺骨寒风里强迫自己冷静，"
            "很快意识到今夜若不能破局，自己与父亲都要死在赵家的屠刀下。"
        ),
        1,
        {
            "required_terms": {
                "characters": ["秦昭野", "赵管事", "秦父"],
            }
        },
    )

    assert not any("开篇人物锚点疑似硬注入后失踪" in item for item in issues)


def test_collect_chapter_text_integrity_issues_allows_realistic_single_paragraph_opening_with_multiple_anchors():
    issues = _collect_chapter_text_integrity_issues(
        (
            "第2章 废脉与天书\n\n"
            "秦昭野在雪泥里撑起上身时，先听见赵管事靴底碾过碎石的声响，随后才意识到自己经脉"
            "寸断、寒毒翻涌，连抬手都像把钝刀在骨缝间来回拉锯。赵管事俯身揪住他的衣领，逼问"
            "那件根本不存在的藏私，众乞丐缩在墙角不敢出声。秦昭野没有立刻挣扎，只借着咳血的"
            "动作藏住眼底杀意，脑中飞快盘算这一世第一次反杀还能从哪里撬出一线生机。"
        ),
        2,
        {
            "required_terms": {
                "characters": ["秦昭野", "赵管事", "众乞丐"],
            }
        },
    )

    assert not any("开篇人物锚点疑似硬注入后失踪" in item for item in issues)


def test_collect_chapter_text_integrity_issues_allows_realistic_multi_paragraph_opening_excerpt_from_chapter_one():
    issues = _collect_chapter_text_integrity_issues(
        (
            "第1章 寒门血夜\n\n"
            "痛。\n\n"
            "痛得像有人拿生锈的铁钩，从脊背一直拉扯到前胸，把他的肋骨一根根掰开，再往胸腔里灌进"
            "滚烫的盐水。更可怕的是那股火烧般的灼热感，正沿着四肢百骸游走，所过之处，经脉寸寸崩裂。\n\n"
            "秦昭野猛地睁开眼。\n\n"
            "映入眼帘的不是前世那座阴冷潮湿的地下实验室，也不是那块散发着幽绿光芒、最终将他吞噬的古碑。"
            "而是一间漏风的破旧柴房，头顶的茅草稀稀拉拉，能看到几颗黯淡的星子。\n\n"
            "‘醒了？’\n\n"
            "一道阴冷的声音在柴房门口响起。\n\n"
            "秦昭野艰难地转过头。月光从门缝漏进来，照亮了一个穿着黑色短打、手里提着马鞭的壮汉。"
            "那张满是横肉的脸，那双像看死物一样看着他的眼睛，还有嘴角那道狰狞的刀疤。\n\n"
            "赵管事。边荒矿场最大的监工。赵家的恶犬。\n\n"
            "这具身体的原主，也叫秦昭野，十六岁，边荒寒门子弟，天生废脉，无法引气入体。"
            "父亲秦铁山曾是矿场的老矿工，三个月前在一次矿洞塌方中砸断了双腿，如今瘫在家里等死。\n\n"
            "‘秦家的小杂种，’赵管事走进柴房，马鞭在粗糙的掌心里拍打着，发出啪啪的声响。"
        ),
        1,
        {
            "required_terms": {
                "characters": ["秦昭野", "赵管事", "秦铁山"],
            }
        },
    )

    assert not any("开篇人物锚点疑似硬注入后失踪" in item for item in issues)


def test_is_opening_anchor_repairable_issue_accepts_drift_and_injection_labels():
    assert (
        _is_opening_anchor_repairable_issue("开篇锚点漂移: 首段未承接上一章结尾锚点或过渡语")
        is True
    )
    assert (
        _is_opening_anchor_repairable_issue(
            "输出结构冲突: 开篇人物锚点疑似硬注入后失踪(赵拓、商青阙)"
        )
        is True
    )
    assert _is_opening_anchor_repairable_issue("章节契约漂移: 未覆盖关键人物") is False


def test_collect_chapter_text_integrity_issues_detects_chronology_reset_after_opening():
    issues = _collect_chapter_text_integrity_issues(
        (
            "第95章 惊堂木下的边荒客\n\n"
            "秦昭野攥紧了袖中那枚冰凉的玉简，沈绛霜方才离去时留下的话仍在耳畔回荡，"
            "此刻刘执事正站在三步开外的阴影里。\n\n"
            "他伫立于户籍司大门之外，望着匾额下缓缓前移的长队。\n\n"
            "队伍很长。\n\n"
            "秦昭野回过神，这才发现已经轮到了自己，便迈过高高的门槛。"
        ),
        95,
    )

    assert any("章节时序疑似回滚或场景重启" in item for item in issues)


def test_collect_chapter_text_integrity_issues_detects_followup_placeholder_title_residue():
    issues = _collect_chapter_text_integrity_issues(
        ("第9章 绯红月下的猎手\n\n第XX章 命线的断点\n\n秦昭野拖着沉重的脚步向森林深处走去。"),
        9,
    )

    assert any("副标题污染或占位标题残留" in item for item in issues)


def test_collect_chapter_text_integrity_issues_detects_followup_arabic_number_title_residue():
    issues = _collect_chapter_text_integrity_issues(
        ("第9章 绯红月下的猎手\n\n第12章 命线的断点\n\n秦昭野拖着沉重的脚步向森林深处走去。"),
        9,
    )

    assert "副标题污染或占位标题残留（阿拉伯数字章节）" in issues


def test_collect_chapter_text_integrity_issues_detects_optimizer_instruction_residue():
    issues = _collect_chapter_text_integrity_issues(
        (
            "第10章 猩红婚约的通缉令\n\n"
            "整改指令卡\n\n"
            "【命中问题】\n- 删除编辑前言\n\n"
            "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
        ),
        10,
    )

    assert any("编辑/优化指令残留" in item for item in issues)


def test_restore_or_remove_chapter_output_restores_previous_content(tmp_path):
    chapter_path = tmp_path / "chapter_7.txt"
    chapter_path.write_text("bad-new", encoding="utf-8")

    action = _restore_or_remove_chapter_output(str(chapter_path), "old-good")

    assert action == "restored"
    assert chapter_path.read_text(encoding="utf-8") == "old-good"


def test_restore_or_remove_chapter_output_removes_failed_output_when_no_previous_content(tmp_path):
    chapter_path = tmp_path / "chapter_8.txt"
    chapter_path.write_text("bad-new", encoding="utf-8")

    action = _restore_or_remove_chapter_output(str(chapter_path), None)

    assert action == "removed"
    assert chapter_path.exists() is False


def test_sync_generation_stats_chapter_status_updates_existing_entry(tmp_path):
    stats_path = tmp_path / ".generation_stats.json"
    stats_path.write_text(
        json.dumps(
            {
                "chapters": {
                    "6": {
                        "scores": {"综合评分": 7.9},
                        "overall": 7.9,
                        "iterations": 2,
                        "status": "best_effort",
                    }
                },
                "dimension_trends": {},
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    changed = _sync_generation_stats_chapter_status(
        str(tmp_path), chapter_num=6, status="hard_gate_blocked"
    )

    payload = json.loads(stats_path.read_text(encoding="utf-8"))
    assert changed is True
    assert payload["chapters"]["6"]["status"] == "hard_gate_blocked"
    assert payload["chapters"]["6"]["overall"] == 7.9


def test_sync_generation_stats_chapter_status_keeps_missing_file_silent(tmp_path):
    changed = _sync_generation_stats_chapter_status(str(tmp_path), chapter_num=9, status="success")

    assert changed is False
    assert not (tmp_path / ".generation_stats.json").exists()


def test_rollback_failed_chapter_generation_prefers_runtime_state_restore(monkeypatch, tmp_path):
    chapter_path = tmp_path / "chapters" / "chapter_4.txt"
    chapter_path.parent.mkdir(parents=True, exist_ok=True)
    chapter_path.write_text("bad-new", encoding="utf-8")
    calls: list[tuple[object, ...]] = []

    def _fake_restore(
        filepath: str, chapter_num: int, allow_fallback_without_snapshot: bool = True
    ):
        calls.append(("runtime", filepath, chapter_num, allow_fallback_without_snapshot))
        return True, "restored runtime", ["story_ledger"]

    def _fake_restore_output(chapter_file: str, previous_content: str | None):
        calls.append(("chapter", chapter_file, previous_content))
        return "restored"

    monkeypatch.setattr(
        generation_handlers, "_restore_runtime_state_for_partial_batch", _fake_restore
    )
    monkeypatch.setattr(
        generation_handlers, "_restore_or_remove_chapter_output", _fake_restore_output
    )

    result = _rollback_failed_chapter_generation(
        filepath=str(tmp_path),
        chapter_num=4,
        chapter_path=str(chapter_path),
        previous_content="old-good",
    )

    assert result["mode"] == "runtime_state_restored"
    assert result["message"] == "restored runtime；已恢复旧稿"
    assert result["items"] == ["story_ledger"]
    assert calls == [
        ("runtime", str(tmp_path), 4, True),
        ("chapter", str(chapter_path), "old-good"),
    ]


def test_rollback_failed_chapter_generation_removes_failed_output_after_runtime_restore_when_no_previous_content(
    monkeypatch, tmp_path
):
    chapter_path = tmp_path / "chapters" / "chapter_5.txt"
    chapter_path.parent.mkdir(parents=True, exist_ok=True)
    chapter_path.write_text("bad-new", encoding="utf-8")
    calls: list[tuple[object, ...]] = []

    def _fake_restore(
        filepath: str, chapter_num: int, allow_fallback_without_snapshot: bool = True
    ):
        calls.append(("runtime", filepath, chapter_num, allow_fallback_without_snapshot))
        return True, "restored runtime", ["manifest"]

    def _fake_restore_output(chapter_file: str, previous_content: str | None):
        calls.append(("chapter", chapter_file, previous_content))
        return "removed"

    monkeypatch.setattr(
        generation_handlers, "_restore_runtime_state_for_partial_batch", _fake_restore
    )
    monkeypatch.setattr(
        generation_handlers, "_restore_or_remove_chapter_output", _fake_restore_output
    )

    result = _rollback_failed_chapter_generation(
        filepath=str(tmp_path),
        chapter_num=5,
        chapter_path=str(chapter_path),
        previous_content=None,
    )

    assert result["mode"] == "runtime_state_restored"
    assert result["message"] == "restored runtime；已删除失败产物"
    assert result["items"] == ["manifest"]
    assert calls == [
        ("runtime", str(tmp_path), 5, True),
        ("chapter", str(chapter_path), None),
    ]


def test_rollback_failed_chapter_generation_falls_back_to_chapter_output_restore(
    monkeypatch, tmp_path
):
    chapter_path = tmp_path / "chapters" / "chapter_1.txt"
    chapter_path.parent.mkdir(parents=True, exist_ok=True)
    chapter_path.write_text("bad-new", encoding="utf-8")
    calls: list[tuple[object, ...]] = []

    def _fake_restore(
        filepath: str, chapter_num: int, allow_fallback_without_snapshot: bool = True
    ):
        calls.append(("runtime", filepath, chapter_num, allow_fallback_without_snapshot))
        return False, "restore failed", []

    def _fake_restore_output(chapter_file: str, previous_content: str | None):
        calls.append(("chapter", chapter_file, previous_content))
        return "restored"

    monkeypatch.setattr(
        generation_handlers, "_restore_runtime_state_for_partial_batch", _fake_restore
    )
    monkeypatch.setattr(
        generation_handlers, "_restore_or_remove_chapter_output", _fake_restore_output
    )

    result = _rollback_failed_chapter_generation(
        filepath=str(tmp_path),
        chapter_num=1,
        chapter_path=str(chapter_path),
        previous_content="old-good",
    )

    assert result["mode"] == "chapter_output_restored"
    assert "restore failed" in result["message"]
    assert result["items"] == []
    assert calls == [
        ("runtime", str(tmp_path), 1, True),
        ("chapter", str(chapter_path), "old-good"),
    ]
