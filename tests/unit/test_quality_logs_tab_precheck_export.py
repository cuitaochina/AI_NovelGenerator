from __future__ import annotations

from pathlib import Path

import ui.quality_logs_tab as quality_logs_tab
from ui.quality_logs_tab import (
    _build_precheck_risk_markdown,
    _build_rewrite_attempt_markdown,
    _export_precheck_risk_markdown,
    _export_rewrite_attempt_markdown,
)


def test_build_precheck_risk_markdown_contains_latest_snapshot():
    markdown = _build_precheck_risk_markdown(
        [
            {
                "timestamp": "2026-03-04 10:00:00",
                "chapter_range": "1-20",
                "risk_label": "🟡 中风险",
                "risk_score": 28,
                "metrics": {
                    "placeholder_count": 0,
                    "structure_chapters": 1,
                    "duplicate_pairs": 1,
                    "consistency_chapters": 2,
                    "warnings_count": 2,
                },
                "warnings": ["重复风险"],
            },
            {
                "timestamp": "2026-03-04 10:12:00",
                "chapter_range": "21-40",
                "risk_label": "🔴 高风险",
                "risk_score": 95,
                "metrics": {
                    "placeholder_count": 2,
                    "structure_chapters": 0,
                    "duplicate_pairs": 0,
                    "consistency_chapters": 1,
                    "warnings_count": 1,
                },
                "warnings": ["占位符问题"],
            },
        ]
    )

    assert "# 批量预检风险报告" in markdown
    assert "## 最新风险快照" in markdown
    assert "🔴 高风险" in markdown
    assert "范围 21-40" in markdown
    assert "占位符2" in markdown


def test_export_precheck_risk_markdown_writes_file(tmp_path: Path, monkeypatch):
    class _Var:
        def __init__(self, value: str) -> None:
            self._value = value

        def get(self) -> str:
            return self._value

    class _DummyUI:
        def __init__(self) -> None:
            self.filepath_var = _Var(str(tmp_path))
            self._precheck_risk_history = [
                {
                    "timestamp": "2026-03-04 12:00:00",
                    "chapter_range": "1-5",
                    "risk_label": "🟢 低风险",
                    "risk_score": 8,
                    "metrics": {
                        "placeholder_count": 0,
                        "structure_chapters": 0,
                        "duplicate_pairs": 0,
                        "consistency_chapters": 0,
                        "warnings_count": 0,
                    },
                    "warnings": [],
                }
            ]
            self.logs: list[str] = []

        def safe_log(self, message: str) -> None:
            self.logs.append(message)

    def _fake_strftime(fmt: str) -> str:
        if fmt == "%Y%m%d_%H%M%S":
            return "20260304_120000"
        return "2026-03-04 12:00:00"

    info_calls: list[tuple[str, str]] = []
    error_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(quality_logs_tab.time, "strftime", _fake_strftime)
    monkeypatch.setattr(quality_logs_tab.messagebox, "showinfo", lambda title, msg: info_calls.append((title, msg)))
    monkeypatch.setattr(quality_logs_tab.messagebox, "showerror", lambda title, msg: error_calls.append((title, msg)))

    ui = _DummyUI()
    _export_precheck_risk_markdown(ui)

    output_path = tmp_path / "batch_precheck_risk_report_20260304_120000.md"
    assert output_path.exists()
    content = output_path.read_text(encoding="utf-8")
    assert "🟢 低风险" in content
    assert any("预检风险Markdown报告已导出" in log for log in ui.logs)
    assert info_calls
    assert not error_calls


def test_build_rewrite_attempt_markdown_groups_logs_by_attempt():
    markdown = _build_rewrite_attempt_markdown(
        [
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章闭环",
                "timestamp": "20260313_014534",
                "filename": "iter0_rewrite_attempt_第7章闭环_20260313_014534.md",
            },
            {
                "chapter_num": 7,
                "iteration": 1,
                "stage": "rewrite",
                "attempt": "第7章重新闭环",
                "timestamp": "20260313_015748",
                "filename": "iter1_rewrite_attempt_第7章重新闭环_20260313_015748.md",
            },
            {
                "chapter_num": 8,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020200",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_020200.md",
            },
        ]
    )

    assert "# Rewrite Attempt 诊断报告" in markdown
    assert "## Attempt 分组概览" in markdown
    assert "第7章重新闭环" in markdown
    assert "发布闸门修复" in markdown
    assert "Chapter 7" in markdown
    assert "iter1_rewrite_attempt_第7章重新闭环_20260313_015748.md" in markdown


def test_build_rewrite_attempt_markdown_highlights_cross_attempt_and_over_repair_anomalies():
    markdown = _build_rewrite_attempt_markdown(
        [
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章闭环",
                "timestamp": "20260313_014534",
                "filename": "iter0_rewrite_attempt_第7章闭环_20260313_014534.md",
            },
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章重新闭环",
                "timestamp": "20260313_015748",
                "filename": "iter0_rewrite_attempt_第7章重新闭环_20260313_015748.md",
            },
            {
                "chapter_num": 8,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020200",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_020200.md",
            },
            {
                "chapter_num": 8,
                "iteration": 1,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020500",
                "filename": "iter1_targeted_optimize_attempt_发布闸门修复_20260313_020500.md",
            },
            {
                "chapter_num": 9,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021000",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_021000.md",
            },
        ]
    )

    assert "## 自动异常提示" in markdown
    assert "同一 chapter/stage 出现在多个高层 attempt" in markdown
    assert "Chapter 7 | rewrite | 2 个attempt" in markdown
    assert "发布闸门修复 出现 3 次" in markdown


def test_build_rewrite_attempt_markdown_adds_risk_levels_and_next_actions():
    markdown = _build_rewrite_attempt_markdown(
        [
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章闭环",
                "timestamp": "20260313_014534",
                "filename": "iter0_rewrite_attempt_第7章闭环_20260313_014534.md",
            },
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章重新闭环",
                "timestamp": "20260313_015748",
                "filename": "iter0_rewrite_attempt_第7章重新闭环_20260313_015748.md",
            },
            {
                "chapter_num": 8,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020200",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_020200.md",
            },
            {
                "chapter_num": 8,
                "iteration": 1,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020500",
                "filename": "iter1_targeted_optimize_attempt_发布闸门修复_20260313_020500.md",
            },
            {
                "chapter_num": 9,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021000",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_021000.md",
            },
        ]
    )

    assert "## 风险分级与建议动作" in markdown
    assert "🟡 中风险 | Chapter 7 | rewrite" in markdown
    assert "建议核查这是否属于正常返工链" in markdown
    assert "🔴 高风险 | 发布闸门修复 | 3 次" in markdown
    assert "建议回查前序闭环是否漏检" in markdown


def test_build_rewrite_attempt_markdown_adds_structured_investigation_entries():
    markdown = _build_rewrite_attempt_markdown(
        [
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章闭环",
                "timestamp": "20260313_014534",
                "filename": "iter0_rewrite_attempt_第7章闭环_20260313_014534.md",
            },
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章重新闭环",
                "timestamp": "20260313_015748",
                "filename": "iter0_rewrite_attempt_第7章重新闭环_20260313_015748.md",
            },
            {
                "chapter_num": 8,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020200",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_020200.md",
            },
            {
                "chapter_num": 9,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021000",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_021000.md",
            },
            {
                "chapter_num": 10,
                "iteration": 1,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021500",
                "filename": "iter1_targeted_optimize_attempt_发布闸门修复_20260313_021500.md",
            },
        ]
    )

    assert "## 结构化排查入口" in markdown
    assert "### 🟡 中风险 | Chapter 7 | rewrite" in markdown
    assert "- 日志目录: `llm_logs/chapter_7/`" in markdown
    assert "- 检索关键词: `第7章闭环`, `第7章重新闭环`, `rewrite`" in markdown
    assert "- 代码路径: `ui/generation_handlers.py::_run_quality_loop_with_reporting`" in markdown
    assert "### 🔴 高风险 | 发布闸门修复 | 3 次" in markdown
    assert "- 日志目录: `llm_logs/chapter_8/`, `llm_logs/chapter_9/`, `llm_logs/chapter_10/`" in markdown
    assert "- 检索关键词: `发布闸门修复`, `targeted_optimize`, `HARD_GATE_BLOCK`" in markdown
    assert "- 代码路径: `ui/generation_handlers.py::_attempt_publication_blocker_repair`" in markdown


def test_build_rewrite_attempt_markdown_adds_prioritized_triage_flow():
    markdown = _build_rewrite_attempt_markdown(
        [
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章闭环",
                "timestamp": "20260313_014534",
                "filename": "iter0_rewrite_attempt_第7章闭环_20260313_014534.md",
            },
            {
                "chapter_num": 7,
                "iteration": 0,
                "stage": "rewrite",
                "attempt": "第7章重新闭环",
                "timestamp": "20260313_015748",
                "filename": "iter0_rewrite_attempt_第7章重新闭环_20260313_015748.md",
            },
            {
                "chapter_num": 8,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_020200",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_020200.md",
            },
            {
                "chapter_num": 9,
                "iteration": 0,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021000",
                "filename": "iter0_targeted_optimize_attempt_发布闸门修复_20260313_021000.md",
            },
            {
                "chapter_num": 10,
                "iteration": 1,
                "stage": "targeted_optimize",
                "attempt": "发布闸门修复",
                "timestamp": "20260313_021500",
                "filename": "iter1_targeted_optimize_attempt_发布闸门修复_20260313_021500.md",
            },
        ]
    )

    assert "## 优先级排查流" in markdown
    assert "1. 🔴 先检查 `发布闸门修复` 链路（3 次）" in markdown
    assert "优先目录：`llm_logs/chapter_8/`, `llm_logs/chapter_9/`, `llm_logs/chapter_10/`" in markdown
    assert "优先代码：`ui/generation_handlers.py::_attempt_publication_blocker_repair`" in markdown
    assert "2. 🟡 再检查 Chapter 7 的多 attempt rewrite 重入" in markdown
    assert "优先目录：`llm_logs/chapter_7/`" in markdown
    assert "优先代码：`ui/generation_handlers.py::_run_quality_loop_with_reporting`" in markdown


def test_export_rewrite_attempt_markdown_writes_grouped_report(tmp_path: Path, monkeypatch):
    class _Var:
        def __init__(self, value: str) -> None:
            self._value = value

        def get(self) -> str:
            return self._value

    class _DummyUI:
        def __init__(self) -> None:
            self.filepath_var = _Var(str(tmp_path))
            self.logs: list[str] = []

        def safe_log(self, message: str) -> None:
            self.logs.append(message)

    chapter_dir = tmp_path / "llm_logs" / "chapter_7"
    chapter_dir.mkdir(parents=True)
    log_path = chapter_dir / "iter1_rewrite_attempt_第7章重新闭环_20260313_015748.md"
    log_path.write_text(
        "# Chapter 7 - Attempt 第7章重新闭环 - Iteration 1 - rewrite\n\n"
        "**Time**: 2026-03-13 01:57:48\n"
        "**Attempt**: 第7章重新闭环\n\n"
        "## Prompt\n\n```\nprompt\n```\n\n"
        "## Response\n\n```\nresponse\n```\n",
        encoding="utf-8",
    )

    def _fake_strftime(fmt: str) -> str:
        if fmt == "%Y%m%d_%H%M%S":
            return "20260314_090000"
        return "2026-03-14 09:00:00"

    info_calls: list[tuple[str, str]] = []
    error_calls: list[tuple[str, str]] = []
    monkeypatch.setattr(quality_logs_tab.time, "strftime", _fake_strftime)
    monkeypatch.setattr(quality_logs_tab.messagebox, "showinfo", lambda title, msg: info_calls.append((title, msg)))
    monkeypatch.setattr(quality_logs_tab.messagebox, "showerror", lambda title, msg: error_calls.append((title, msg)))

    ui = _DummyUI()
    _export_rewrite_attempt_markdown(ui)

    output_path = tmp_path / "rewrite_attempt_report_20260314_090000.md"
    assert output_path.exists()
    content = output_path.read_text(encoding="utf-8")
    assert "第7章重新闭环" in content
    assert "iter1_rewrite_attempt_第7章重新闭环_20260313_015748.md" in content
    assert any("Rewrite Attempt 报告已导出" in log for log in ui.logs)
    assert info_calls
    assert not error_calls
