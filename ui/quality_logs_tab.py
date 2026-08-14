# ui/quality_logs_tab.py
# -*- coding: utf-8 -*-
import os
import re
import time
import customtkinter as ctk
from tkinter import messagebox
from typing import Any

from ui.context_menu import TextWidgetContextMenu


def build_quality_logs_tab(self):
    """质量评分日志面板：展示每轮 raw/critic/final 分数与触发原因。"""
    self.quality_logs_tab = self.tabview.add("评分日志")
    self.quality_logs_tab.rowconfigure(5, weight=1)
    self.quality_logs_tab.columnconfigure(0, weight=1)

    title = ctk.CTkLabel(
        self.quality_logs_tab,
        text="质量闭环评分日志（raw/critic/loop_final；最终放行分见主日志）",
        font=("Microsoft YaHei", 12),
    )
    title.grid(row=0, column=0, padx=8, pady=(8, 4), sticky="w")

    self.quality_summary_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="质量摘要：暂无",
        font=("Microsoft YaHei", 12, "bold"),
    )
    self.quality_summary_label.grid(row=1, column=0, padx=8, pady=(4, 2), sticky="w")

    self.quality_summary_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        height=110,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.quality_summary_text)
    self.quality_summary_text.grid(row=2, column=0, padx=8, pady=(0, 4), sticky="ew")
    self.quality_summary_text.insert("0.0", "暂无质量摘要")
    self.quality_summary_text.configure(state="disabled")

    self.quality_summary_snapshot = {
        "status": "暂无",
        "score": None,
        "block_reason": "",
        "iterations": 0,
        "failure_class": "none",
    }

    precheck_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="批量预检风险面板（红黄绿）",
        font=("Microsoft YaHei", 12),
    )
    precheck_label.grid(row=3, column=0, padx=8, pady=(4, 2), sticky="w")

    self.precheck_risk_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        height=110,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.precheck_risk_text)
    self.precheck_risk_text.grid(row=4, column=0, padx=8, pady=(0, 4), sticky="ew")
    self.precheck_risk_text.insert("0.0", "暂无预检风险数据")
    self.precheck_risk_text.configure(state="disabled")

    stats_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="触发原因统计（实时）",
        font=("Microsoft YaHei", 12),
    )
    stats_label.grid(row=5, column=0, padx=8, pady=(4, 2), sticky="w")

    self.quality_reason_stats_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        height=90,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.quality_reason_stats_text)
    self.quality_reason_stats_text.grid(row=6, column=0, padx=8, pady=(0, 4), sticky="ew")
    self.quality_reason_stats_text.insert("0.0", "暂无统计数据")
    self.quality_reason_stats_text.configure(state="disabled")

    self.quality_summary_box_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="质量摘要定位：看这里能快速判断当前章卡在哪一类问题",
        font=("Microsoft YaHei", 11),
        text_color="gray",
    )
    self.quality_summary_box_label.grid(row=7, column=0, padx=8, pady=(2, 2), sticky="w")

    self.failure_class_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="失败分类面板：暂无",
        font=("Microsoft YaHei", 12, "bold"),
    )
    self.failure_class_label.grid(row=8, column=0, padx=8, pady=(4, 2), sticky="w")

    self.failure_class_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        height=90,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.failure_class_text)
    self.failure_class_text.grid(row=9, column=0, padx=8, pady=(0, 4), sticky="ew")
    self.failure_class_text.insert("0.0", "暂无失败分类数据")
    self.failure_class_text.configure(state="disabled")

    self.replay_panel_label = ctk.CTkLabel(
        self.quality_logs_tab,
        text="生成回放面板：暂无",
        font=("Microsoft YaHei", 12, "bold"),
    )
    self.replay_panel_label.grid(row=10, column=0, padx=8, pady=(4, 2), sticky="w")

    self.replay_panel_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        height=110,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.replay_panel_text)
    self.replay_panel_text.grid(row=11, column=0, padx=8, pady=(0, 4), sticky="ew")
    self.replay_panel_text.insert("0.0", "暂无生成回放数据")
    self.replay_panel_text.configure(state="disabled")

    self.quality_log_text = ctk.CTkTextbox(
        self.quality_logs_tab,
        wrap="word",
        font=("Consolas", 11),
    )
    TextWidgetContextMenu(self.quality_log_text)
    self.quality_log_text.grid(row=12, column=0, padx=8, pady=4, sticky="nsew")
    self.quality_log_text.configure(state="disabled")

    btn_frame = ctk.CTkFrame(self.quality_logs_tab, fg_color="transparent")
    btn_frame.grid(row=13, column=0, padx=8, pady=(4, 8), sticky="w")

    clear_btn = ctk.CTkButton(
        btn_frame,
        text="清空评分日志",
        width=120,
        font=("Microsoft YaHei", 12),
        command=lambda: _clear_quality_logs(self),
    )
    clear_btn.pack(side="left", padx=(0, 8))

    clear_precheck_btn = ctk.CTkButton(
        btn_frame,
        text="清空预检面板",
        width=120,
        font=("Microsoft YaHei", 12),
        command=lambda: _clear_precheck_risk(self),
    )
    clear_precheck_btn.pack(side="left", padx=(0, 8))

    export_precheck_btn = ctk.CTkButton(
        btn_frame,
        text="导出预检报告",
        width=120,
        font=("Microsoft YaHei", 12),
        command=lambda: _export_precheck_risk_markdown(self),
    )
    export_precheck_btn.pack(side="left", padx=(0, 8))

    export_rewrite_attempt_btn = ctk.CTkButton(
        btn_frame,
        text="导出重写Attempt",
        width=140,
        font=("Microsoft YaHei", 12),
        command=lambda: _export_rewrite_attempt_markdown(self),
    )
    export_rewrite_attempt_btn.pack(side="left", padx=(0, 8))

    export_replay_btn = ctk.CTkButton(
        btn_frame,
        text="导出生成回放",
        width=130,
        font=("Microsoft YaHei", 12),
        command=lambda: _export_generation_replay_markdown(self),
    )
    export_replay_btn.pack(side="left", padx=(0, 8))


def _widget_text(self, name: str, default: str = "暂无数据") -> str:
    widget = getattr(self, name, None)
    if widget is None:
        return default
    try:
        value = widget.get("0.0", "end").strip()
    except (RuntimeError, ValueError, TypeError):
        return default
    return value or default


def _build_generation_replay_markdown(self) -> str:
    snapshot = getattr(self, "_last_pipeline_snapshot", {})
    if not isinstance(snapshot, dict):
        snapshot = {}
    lines = [
        "# 生成回放报告",
        "",
        f"- 导出时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 项目: {snapshot.get('project_name', '-')}",
        f"- 章节: {snapshot.get('current_chapter', '-')}",
        f"- 阶段: {snapshot.get('current_stage', '-')}",
        f"- 模型: {snapshot.get('current_model', '-')}",
        f"- 质量分: {snapshot.get('quality_score', '-')}",
        f"- 重试数: {snapshot.get('retry_count', '-')}",
        f"- 可定稿: {'是' if snapshot.get('can_finalize') else '否'}",
        f"- 阻塞原因: {snapshot.get('block_reason', '-') or '-'}",
        "",
        "## 失败分类",
        "",
        _widget_text(self, "failure_class_text"),
        "",
        "## 回放摘要",
        "",
        _widget_text(self, "replay_panel_text"),
        "",
        "## 章节目标检查",
        "",
        _widget_text(self, "blueprint_checklist_text"),
        "",
        "## 蓝图-正文差异",
        "",
        _widget_text(self, "blueprint_diff_text"),
        "",
        "## 触发原因统计",
        "",
        _widget_text(self, "quality_reason_stats_text"),
        "",
        "## 评分日志",
        "",
        _widget_text(self, "quality_log_text"),
        "",
    ]
    return "\n".join(lines).strip() + "\n"


def _export_generation_replay_markdown(self):
    output_dir = _safe_project_dir(self)
    output_path = os.path.join(
        output_dir, f"generation_replay_{time.strftime('%Y%m%d_%H%M%S')}.md"
    )
    try:
        with open(output_path, "w", encoding="utf-8") as file:
            file.write(_build_generation_replay_markdown(self))
        if hasattr(self, "safe_log"):
            self.safe_log(f"生成回放报告已导出: {output_path}")
        messagebox.showinfo("导出成功", f"生成回放报告已导出：\n{output_path}")
    except (OSError, RuntimeError, ValueError, TypeError) as export_error:
        if hasattr(self, "safe_log"):
            self.safe_log(f"导出生成回放报告失败: {export_error}")
        try:
            messagebox.showerror("导出失败", f"生成回放报告导出失败：\n{export_error}")
        except (RuntimeError, ValueError, TypeError):
            pass


def _clear_quality_logs(self):
    if not hasattr(self, "quality_log_text"):
        return
    if hasattr(self, "_quality_event_keys"):
        self._quality_event_keys.clear()
    if hasattr(self, "_quality_reason_counts"):
        self._quality_reason_counts.clear()
    self.quality_log_text.configure(state="normal")
    self.quality_log_text.delete("0.0", "end")
    self.quality_log_text.configure(state="disabled")
    if hasattr(self, "quality_reason_stats_text"):
        self.quality_reason_stats_text.configure(state="normal")
        self.quality_reason_stats_text.delete("0.0", "end")
        self.quality_reason_stats_text.insert("0.0", "暂无统计数据")
        self.quality_reason_stats_text.configure(state="disabled")
    if hasattr(self, "failure_class_text"):
        self.failure_class_text.configure(state="normal")
        self.failure_class_text.delete("0.0", "end")
        self.failure_class_text.insert("0.0", "暂无失败分类数据")
        self.failure_class_text.configure(state="disabled")
    if hasattr(self, "failure_class_label"):
        self.failure_class_label.configure(text="失败分类面板：暂无")
    if hasattr(self, "replay_panel_text"):
        self.replay_panel_text.configure(state="normal")
        self.replay_panel_text.delete("0.0", "end")
        self.replay_panel_text.insert("0.0", "暂无生成回放数据")
        self.replay_panel_text.configure(state="disabled")
    if hasattr(self, "replay_panel_label"):
        self.replay_panel_label.configure(text="生成回放面板：暂无")
    if hasattr(self, "_last_pipeline_snapshot"):
        self._last_pipeline_snapshot = {}


def _clear_precheck_risk(self):
    if hasattr(self, "_precheck_risk_history"):
        self._precheck_risk_history.clear()
    if hasattr(self, "precheck_risk_text"):
        self.precheck_risk_text.configure(state="normal")
        self.precheck_risk_text.delete("0.0", "end")
        self.precheck_risk_text.insert("0.0", "暂无预检风险数据")
        self.precheck_risk_text.configure(state="disabled")


def _safe_project_dir(self) -> str:
    filepath_var = getattr(self, "filepath_var", None)
    if filepath_var is not None:
        try:
            project_dir = str(filepath_var.get()).strip()
            if project_dir and os.path.isdir(project_dir):
                return project_dir
        except (RuntimeError, ValueError, TypeError, OSError):
            pass
    return os.getcwd()


def _build_precheck_risk_markdown(history: list[dict[str, Any]]) -> str:
    records = [item for item in history if isinstance(item, dict)]
    lines = [
        "# 批量预检风险报告",
        "",
        f"- 导出时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 记录条数: {len(records)}",
        "",
    ]
    if not records:
        lines.extend(
            [
                "## 结论",
                "暂无预检风险数据。",
                "",
            ]
        )
        return "\n".join(lines).strip() + "\n"

    latest = records[-1]
    latest_metrics = latest.get("metrics", {}) if isinstance(latest.get("metrics"), dict) else {}
    lines.extend(
        [
            "## 最新风险快照",
            f"- 风险等级: {latest.get('risk_label', '未知')}",
            f"- 扫描范围: {latest.get('chapter_range', '-')}",
            f"- 风险分值: {int(latest.get('risk_score', 0) or 0)}",
            (
                "- 关键指标: "
                f"占位符{int(latest_metrics.get('placeholder_count', 0) or 0)} | "
                f"结构异常章{int(latest_metrics.get('structure_chapters', 0) or 0)} | "
                f"重复对{int(latest_metrics.get('duplicate_pairs', 0) or 0)} | "
                f"一致性提示章{int(latest_metrics.get('consistency_chapters', 0) or 0)} | "
                f"警告{int(latest_metrics.get('warnings_count', 0) or 0)}"
            ),
            "",
            "## 最近记录（最多20条）",
        ]
    )

    for item in records[-20:]:
        metrics = item.get("metrics", {}) if isinstance(item.get("metrics"), dict) else {}
        warnings = item.get("warnings", []) if isinstance(item.get("warnings"), list) else []
        lines.extend(
            [
                (
                    f"- [{item.get('timestamp', '-')}] "
                    f"{item.get('risk_label', '未知')} | "
                    f"范围 {item.get('chapter_range', '-')} | "
                    f"score={int(item.get('risk_score', 0) or 0)}"
                ),
                (
                    "  - 指标: "
                    f"占位符{int(metrics.get('placeholder_count', 0) or 0)} | "
                    f"结构异常章{int(metrics.get('structure_chapters', 0) or 0)} | "
                    f"重复对{int(metrics.get('duplicate_pairs', 0) or 0)} | "
                    f"一致性提示章{int(metrics.get('consistency_chapters', 0) or 0)} | "
                    f"警告{int(metrics.get('warnings_count', 0) or 0)}"
                ),
            ]
        )
        if warnings:
            for warning in warnings[:3]:
                lines.append(f"  - 告警: {warning}")
    lines.append("")
    return "\n".join(lines).strip() + "\n"


def _export_precheck_risk_markdown(self):
    history = getattr(self, "_precheck_risk_history", [])
    if not isinstance(history, list):
        history = []
    output_dir = _safe_project_dir(self)
    filename = f"batch_precheck_risk_report_{time.strftime('%Y%m%d_%H%M%S')}.md"
    output_path = os.path.join(output_dir, filename)

    try:
        content = _build_precheck_risk_markdown(history)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        if hasattr(self, "safe_log"):
            self.safe_log(f"🧾 预检风险Markdown报告已导出: {output_path}")
        try:
            messagebox.showinfo("导出成功", f"预检风险报告已导出：\n{output_path}")
        except (RuntimeError, ValueError, TypeError):
            pass
    except (OSError, RuntimeError, ValueError, TypeError) as export_error:
        if hasattr(self, "safe_log"):
            self.safe_log(f"❌ 导出预检风险报告失败: {export_error}")
        try:
            messagebox.showerror("导出失败", f"预检风险报告导出失败：\n{export_error}")
        except (RuntimeError, ValueError, TypeError):
            pass


_REWRITE_LOG_FILENAME_PATTERN = re.compile(
    r"iter(?P<iteration>\d+)_(?P<stage>[a-z_]+?)(?:_attempt_(?P<attempt>.+?))?_(?P<timestamp>\d{8}_\d{6})\.md$"
)
_ATTEMPT_LINE_PATTERN = re.compile(r"^\*\*Attempt\*\*: (?P<attempt>.+)$", re.MULTILINE)


def _collect_rewrite_attempt_records(project_dir: str) -> list[dict[str, Any]]:
    llm_logs_dir = os.path.join(project_dir, "llm_logs")
    if not project_dir or not os.path.isdir(llm_logs_dir):
        return []

    records: list[dict[str, Any]] = []
    for chapter_name in sorted(os.listdir(llm_logs_dir)):
        chapter_dir = os.path.join(llm_logs_dir, chapter_name)
        if not os.path.isdir(chapter_dir):
            continue
        chapter_match = re.fullmatch(r"chapter_(\d+)", chapter_name)
        if chapter_match is None:
            continue
        chapter_num = int(chapter_match.group(1))
        for filename in sorted(os.listdir(chapter_dir)):
            match = _REWRITE_LOG_FILENAME_PATTERN.fullmatch(filename)
            if match is None:
                continue
            stage = match.group("stage")
            if stage not in {"rewrite", "targeted_optimize"}:
                continue
            attempt = (match.group("attempt") or "").strip()
            if not attempt:
                file_path = os.path.join(chapter_dir, filename)
                try:
                    content = open(file_path, encoding="utf-8").read()
                except OSError:
                    content = ""
                attempt_match = _ATTEMPT_LINE_PATTERN.search(content)
                attempt = attempt_match.group("attempt").strip() if attempt_match else "未标记attempt"
            records.append(
                {
                    "chapter_num": chapter_num,
                    "iteration": int(match.group("iteration")),
                    "stage": stage,
                    "attempt": attempt,
                    "timestamp": match.group("timestamp"),
                    "filename": filename,
                }
            )
    return records


def _build_rewrite_attempt_markdown(records: list[dict[str, Any]]) -> str:
    normalized = [item for item in records if isinstance(item, dict)]
    lines = [
        "# Rewrite Attempt 诊断报告",
        "",
        f"- 导出时间: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"- 记录条数: {len(normalized)}",
        "",
    ]
    if not normalized:
        lines.extend(["## 结论", "暂无 rewrite/targeted_optimize attempt 日志。", ""])
        return "\n".join(lines).strip() + "\n"

    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in normalized:
        attempt = str(record.get("attempt") or "未标记attempt").strip() or "未标记attempt"
        grouped.setdefault(attempt, []).append(record)

    attempt_order: list[str] = []
    for record in normalized:
        attempt = str(record.get("attempt") or "未标记attempt").strip() or "未标记attempt"
        if attempt not in attempt_order:
            attempt_order.append(attempt)

    anomaly_lines: list[str] = []
    risk_action_lines: list[str] = []
    investigation_lines: list[str] = []
    triage_lines: list[str] = []

    chapter_stage_attempts: dict[tuple[int, str], set[str]] = {}
    for record in normalized:
        chapter_num = int(record.get("chapter_num", 0) or 0)
        stage = str(record.get("stage") or "unknown").strip() or "unknown"
        attempt = str(record.get("attempt") or "未标记attempt").strip() or "未标记attempt"
        chapter_stage_attempts.setdefault((chapter_num, stage), set()).add(attempt)

    cross_attempt_items: list[str] = []
    for (chapter_num, stage), attempts in sorted(chapter_stage_attempts.items(), key=lambda item: (item[0][0], item[0][1])):
        if chapter_num <= 0 or len(attempts) < 2:
            continue
        attempt_list = "、".join(sorted(attempts))
        cross_attempt_items.append(
            f"- Chapter {chapter_num} | {stage} | {len(attempts)} 个attempt: {attempt_list}"
        )

    if cross_attempt_items:
        anomaly_lines.extend([
            "- 同一 chapter/stage 出现在多个高层 attempt，可能存在重复重入、返工链过长，或需要进一步核查的流程分叉：",
            *cross_attempt_items,
            "",
        ])
        for (chapter_num, stage), attempts in sorted(chapter_stage_attempts.items(), key=lambda item: (item[0][0], item[0][1])):
            if chapter_num <= 0 or len(attempts) < 2:
                continue
            attempt_keywords = ", ".join(
                f"`{attempt}`" for attempt in attempt_order if attempt in attempts
            )
            risk_action_lines.append(
                "- "
                f"🟡 中风险 | Chapter {chapter_num} | {stage} | "
                "建议核查这是否属于正常返工链；若并非预期重入，请回查闭环触发条件与日志链路。"
            )
            investigation_lines.extend(
                [
                    f"### 🟡 中风险 | Chapter {chapter_num} | {stage}",
                    f"- 日志目录: `llm_logs/chapter_{chapter_num}/`",
                    f"- 检索关键词: {attempt_keywords}, `{stage}`",
                    "- 代码路径: `ui/generation_handlers.py::_run_quality_loop_with_reporting`",
                    "- 次级代码路径: `novel_generator/quality_loop_controller.py::execute_quality_loop`",
                    "",
                ]
            )

    publication_attempt_count = len(grouped.get("发布闸门修复", []))
    if publication_attempt_count >= 3:
        anomaly_lines.extend([
            f"- 发布闸门修复 出现 {publication_attempt_count} 次，说明章节在最终放行前多次依赖定向修复，建议重点检查是否存在前序闭环漏检或上下文污染。",
            "",
        ])
        risk_action_lines.append(
            "- "
            f"🔴 高风险 | 发布闸门修复 | {publication_attempt_count} 次 | "
            "建议回查前序闭环是否漏检，并检查上下文污染、硬闸门前移与章节任务漂移。"
        )
        publication_chapters = sorted(
            {
                int(entry.get("chapter_num", 0) or 0)
                for entry in grouped.get("发布闸门修复", [])
                if int(entry.get("chapter_num", 0) or 0) > 0
            }
        )
        chapter_dirs = ", ".join(f"`llm_logs/chapter_{chapter}/`" for chapter in publication_chapters) or "`llm_logs/`"
        investigation_lines.extend(
            [
                f"### 🔴 高风险 | 发布闸门修复 | {publication_attempt_count} 次",
                f"- 日志目录: {chapter_dirs}",
                "- 检索关键词: `发布闸门修复`, `targeted_optimize`, `HARD_GATE_BLOCK`",
                "- 代码路径: `ui/generation_handlers.py::_attempt_publication_blocker_repair`",
                "- 次级代码路径: `ui/generation_handlers.py::_attempt_hard_gate_repair`, `novel_generator/quality_loop_controller.py::_targeted_optimize`",
                "",
            ]
        )
        triage_lines.extend(
            [
                f"1. 🔴 先检查 `发布闸门修复` 链路（{publication_attempt_count} 次）",
                f"   - 优先目录：{chapter_dirs}",
                "   - 优先代码：`ui/generation_handlers.py::_attempt_publication_blocker_repair`",
                "   - 快速检索：`发布闸门修复`, `targeted_optimize`, `HARD_GATE_BLOCK`",
                "",
            ]
        )

    cross_attempt_triage_index = 2 if triage_lines else 1
    for (chapter_num, stage), attempts in sorted(chapter_stage_attempts.items(), key=lambda item: (item[0][0], item[0][1])):
        if chapter_num <= 0 or len(attempts) < 2:
            continue
        triage_lines.extend(
            [
                f"{cross_attempt_triage_index}. 🟡 再检查 Chapter {chapter_num} 的多 attempt {stage} 重入",
                f"   - 优先目录：`llm_logs/chapter_{chapter_num}/`",
                "   - 优先代码：`ui/generation_handlers.py::_run_quality_loop_with_reporting`",
                "   - 快速检索：`rewrite`, `重新闭环`, `execute_quality_loop`",
                "",
            ]
        )
        cross_attempt_triage_index += 1

    lines.extend(["## Attempt 分组概览", ""])
    for attempt, items in sorted(grouped.items(), key=lambda item: (-len(item[1]), item[0])):
        chapters = sorted({int(entry.get("chapter_num", 0) or 0) for entry in items})
        chapter_label = ", ".join(f"Chapter {chapter}" for chapter in chapters if chapter > 0) or "未知章节"
        lines.append(f"- {attempt}: {len(items)} 条 | {chapter_label}")
    lines.append("")

    lines.append("## 自动异常提示")
    lines.append("")
    if anomaly_lines:
        lines.extend(anomaly_lines)
    else:
        lines.extend(["- 暂未发现命中当前规则的异常模式。", ""])

    lines.append("## 风险分级与建议动作")
    lines.append("")
    if risk_action_lines:
        lines.extend(risk_action_lines)
        lines.append("")
    else:
        lines.extend(["- 当前未发现需要升级处置的风险项。", ""])

    lines.append("## 结构化排查入口")
    lines.append("")
    if investigation_lines:
        lines.extend(investigation_lines)
    else:
        lines.extend(["- 当前未生成需要展开的排查入口。", ""])

    lines.append("## 优先级排查流")
    lines.append("")
    if triage_lines:
        lines.extend(triage_lines)
    else:
        lines.extend(["- 当前未生成需要优先处理的排查流。", ""])

    lines.append("## 明细（按 attempt 分组）")
    lines.append("")
    for attempt, items in sorted(grouped.items(), key=lambda item: item[0]):
        lines.append(f"### {attempt}")
        for entry in sorted(items, key=lambda item: (int(item.get("chapter_num", 0) or 0), str(item.get("timestamp") or ""))):
            lines.append(
                "- "
                f"Chapter {int(entry.get('chapter_num', 0) or 0)} | "
                f"iter{int(entry.get('iteration', 0) or 0)} | "
                f"{entry.get('stage', 'unknown')} | "
                f"{entry.get('timestamp', '-')} | "
                f"{entry.get('filename', '-') }"
            )
        lines.append("")
    return "\n".join(lines).strip() + "\n"


def _export_rewrite_attempt_markdown(self):
    output_dir = _safe_project_dir(self)
    filename = f"rewrite_attempt_report_{time.strftime('%Y%m%d_%H%M%S')}.md"
    output_path = os.path.join(output_dir, filename)

    try:
        records = _collect_rewrite_attempt_records(output_dir)
        content = _build_rewrite_attempt_markdown(records)
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        if hasattr(self, "safe_log"):
            self.safe_log(f"🧾 Rewrite Attempt 报告已导出: {output_path}")
        try:
            messagebox.showinfo("导出成功", f"Rewrite Attempt 报告已导出：\n{output_path}")
        except (RuntimeError, ValueError, TypeError):
            pass
    except OSError as export_error:
        if hasattr(self, "safe_log"):
            self.safe_log(f"❌ 导出 Rewrite Attempt 报告失败: {export_error}")
        try:
            messagebox.showerror("导出失败", f"Rewrite Attempt 报告导出失败：\n{export_error}")
        except (RuntimeError, ValueError, TypeError):
            pass
