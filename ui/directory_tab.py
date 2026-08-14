# ui/directory_tab.py
# -*- coding: utf-8 -*-
import os
import customtkinter as ctk
from tkinter import messagebox
from utils import read_file, save_string_to_txt, clear_file_content
from ui.context_menu import TextWidgetContextMenu


def _build_blueprint_checklist_text(self) -> str:
    blueprint_text = ""
    chapter_text = ""
    if hasattr(self, "directory_text"):
        blueprint_text = self.directory_text.get("0.0", "end").strip()
    if hasattr(self, "chapter_result"):
        chapter_text = self.chapter_result.get("0.0", "end").strip()

    if not blueprint_text:
        return "暂无章节目标校验结果\n\n请先加载或生成 章节目录。"

    keywords = [
        ("核心冲突", ["核心冲突", "冲突"]),
        ("伏笔", ["伏笔", "埋伏", "暗示"]),
        ("高潮", ["高潮", "爆发", "对决"]),
        ("结尾/过渡", ["结局", "收束", "过渡", "转折"]),
    ]

    lines = ["章节目标完成度（启发式检查）", ""]
    hit_count = 0
    for label, tokens in keywords:
        matched = [token for token in tokens if token in blueprint_text]
        if not matched:
            lines.append(f"- {label}: 未在蓝图中明确识别")
            continue
        if chapter_text and any(token in chapter_text for token in matched):
            lines.append(f"- {label}: 已覆盖（关键词: {', '.join(matched[:3])}）")
            hit_count += 1
        else:
            lines.append(f"- {label}: 蓝图提及，但正文未明显覆盖（关键词: {', '.join(matched[:3])}）")

    total = len(keywords)
    lines.insert(1, f"- 覆盖率: {hit_count}/{total}")
    lines.append("")
    lines.append("提示：这是一份启发式检查，不替代人工审阅。")
    return "\n".join(lines)


def _build_blueprint_diff_text(self) -> str:
    blueprint_text = ""
    chapter_text = ""
    if hasattr(self, "directory_text"):
        blueprint_text = self.directory_text.get("0.0", "end").strip()
    if hasattr(self, "chapter_result"):
        chapter_text = self.chapter_result.get("0.0", "end").strip()

    if not blueprint_text:
        return "暂无蓝图-正文差异报告\n\n请先加载或生成 章节目录。"

    sections = [
        ("核心冲突", ["核心冲突", "冲突"]),
        ("伏笔", ["伏笔", "埋伏", "暗示"]),
        ("高潮", ["高潮", "爆发", "对决"]),
        ("结尾/过渡", ["结局", "收束", "过渡", "转折"]),
    ]
    lines = ["蓝图-正文差异报告", ""]
    for label, tokens in sections:
        blueprint_hits = [token for token in tokens if token in blueprint_text]
        chapter_hits = [token for token in tokens if token in chapter_text]
        if blueprint_hits and chapter_hits:
            lines.append(f"- {label}: 已覆盖")
        elif blueprint_hits and not chapter_hits:
            lines.append(f"- {label}: 蓝图有，正文缺失")
        elif not blueprint_hits and chapter_hits:
            lines.append(f"- {label}: 正文出现，蓝图未明确规划")
        else:
            lines.append(f"- {label}: 蓝图与正文均未识别")

    extra_patterns = ["突然", "然而", "但", "于是", "最终", "不料", "与此同时"]
    extra_hits = [p for p in extra_patterns if p in chapter_text and p not in blueprint_text]
    lines.append("")
    lines.append(f"- 额外叙事信号: {', '.join(extra_hits[:6]) if extra_hits else '未检测到明显额外偏移'}")
    lines.append("")
    lines.append("提示：此报告仅为启发式检查，不可视为严格遵循度结论。")
    return "\n".join(lines)


def _refresh_blueprint_checklist(self):
    if not hasattr(self, "blueprint_checklist_text"):
        return
    content = _build_blueprint_checklist_text(self)
    self.blueprint_checklist_text.configure(state="normal")
    self.blueprint_checklist_text.delete("0.0", "end")
    self.blueprint_checklist_text.insert("0.0", content)
    self.blueprint_checklist_text.configure(state="disabled")
    if hasattr(self, "blueprint_checklist_label"):
        summary = content.splitlines()[1] if "覆盖率" in content else "章节目标完成度：暂无"
        self.blueprint_checklist_label.configure(text=summary)
    if hasattr(self, "blueprint_diff_text"):
        diff_text = _build_blueprint_diff_text(self)
        self.blueprint_diff_text.configure(state="normal")
        self.blueprint_diff_text.delete("0.0", "end")
        self.blueprint_diff_text.insert("0.0", diff_text)
        self.blueprint_diff_text.configure(state="disabled")
    if hasattr(self, "blueprint_diff_label"):
        self.blueprint_diff_label.configure(text="差异报告：已更新")


def build_directory_tab(self):
    self.directory_tab = self.tabview.add("章节目录")
    self.directory_tab.rowconfigure(0, weight=0)
    self.directory_tab.rowconfigure(1, weight=0)
    self.directory_tab.rowconfigure(2, weight=0)
    self.directory_tab.rowconfigure(3, weight=1)
    self.directory_tab.rowconfigure(4, weight=0)
    self.directory_tab.rowconfigure(5, weight=1)
    self.directory_tab.columnconfigure(0, weight=1)

    toolbar = ctk.CTkFrame(self.directory_tab, fg_color="transparent")
    toolbar.grid(row=0, column=0, padx=5, pady=5, sticky="ew", columnspan=3)
    toolbar.columnconfigure(0, weight=0)
    toolbar.columnconfigure(1, weight=0)
    toolbar.columnconfigure(2, weight=1)
    toolbar.columnconfigure(3, weight=0)

    load_btn = ctk.CTkButton(toolbar, text="加载 Novel_directory.txt", command=self.load_chapter_blueprint, font=("Microsoft YaHei", 12))
    load_btn.grid(row=0, column=0, padx=(0, 8), sticky="w")

    self.directory_word_count_label = ctk.CTkLabel(toolbar, text="字数：0", font=("Microsoft YaHei", 12))
    self.directory_word_count_label.grid(row=0, column=1, padx=(0, 8), sticky="w")

    save_btn = ctk.CTkButton(toolbar, text="保存修改", command=self.save_chapter_blueprint, font=("Microsoft YaHei", 12))
    save_btn.grid(row=0, column=3, padx=(8, 0), sticky="e")

    self.blueprint_checklist_label = ctk.CTkLabel(self.directory_tab, text="章节目标完成度：暂无", font=("Microsoft YaHei", 12, "bold"))
    self.blueprint_checklist_label.grid(row=1, column=0, padx=5, pady=(0, 2), sticky="w", columnspan=3)

    self.blueprint_checklist_text = ctk.CTkTextbox(self.directory_tab, height=120, wrap="word", font=("Consolas", 11))
    TextWidgetContextMenu(self.blueprint_checklist_text)
    self.blueprint_checklist_text.grid(row=2, column=0, sticky="nsew", padx=5, pady=5, columnspan=3)
    self.blueprint_checklist_text.insert("0.0", "暂无章节目标校验结果")
    self.blueprint_checklist_text.configure(state="disabled")

    self.blueprint_diff_label = ctk.CTkLabel(self.directory_tab, text="差异报告：暂无", font=("Microsoft YaHei", 12, "bold"))
    self.blueprint_diff_label.grid(row=4, column=0, padx=5, pady=(0, 2), sticky="w", columnspan=3)

    self.blueprint_diff_text = ctk.CTkTextbox(self.directory_tab, height=150, wrap="word", font=("Consolas", 11))
    TextWidgetContextMenu(self.blueprint_diff_text)
    self.blueprint_diff_text.grid(row=5, column=0, sticky="nsew", padx=5, pady=5, columnspan=3)
    self.blueprint_diff_text.insert("0.0", "暂无蓝图-正文差异报告")
    self.blueprint_diff_text.configure(state="disabled")

    self.directory_text = ctk.CTkTextbox(self.directory_tab, wrap="word", font=("Microsoft YaHei", 12))

    def update_word_count(event=None):
        text = self.directory_text.get("0.0", "end")
        count = len(text) - 1
        self.directory_word_count_label.configure(text=f"字数：{count}")

    self.directory_text.bind("<KeyRelease>", update_word_count)
    self.directory_text.bind("<ButtonRelease>", update_word_count)
    TextWidgetContextMenu(self.directory_text)
    self.directory_text.grid(row=3, column=0, sticky="nsew", padx=5, pady=5, columnspan=3)

def load_chapter_blueprint(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先设置保存文件路径")
        return
    candidates = ["Novel_directory.txt", "novel_directory.txt", "chapter_blueprint.txt"]
    filename = None
    for name in candidates:
        path = os.path.join(filepath, name)
        if os.path.exists(path):
            filename = path
            break
    if filename is None:
        filename = os.path.join(filepath, "Novel_directory.txt")
    content = read_file(filename)
    self.directory_text.delete("0.0", "end")
    self.directory_text.insert("0.0", content)
    self._refresh_blueprint_checklist() if hasattr(self, "_refresh_blueprint_checklist") else None
    self.log(f"已加载章节目录文件：{os.path.basename(filename)} 到编辑区。")

def save_chapter_blueprint(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先设置保存文件路径")
        return
    content = self.directory_text.get("0.0", "end").strip()
    filename = os.path.join(filepath, "Novel_directory.txt")
    clear_file_content(filename)
    save_string_to_txt(content, filename)
    self._refresh_blueprint_checklist() if hasattr(self, "_refresh_blueprint_checklist") else None
    self.log("已保存对 Novel_directory.txt 的修改。")
