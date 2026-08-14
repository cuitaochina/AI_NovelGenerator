# ui/chapters_tab.py
# -*- coding: utf-8 -*-
import logging
import os
import shutil
import customtkinter as ctk
from tkinter import messagebox
from ui.context_menu import TextWidgetContextMenu
from utils import read_file, save_string_to_txt

def build_chapters_tab(self):
    self.chapters_view_tab = self.tabview.add("章节管理")
    self.chapters_view_tab.rowconfigure(0, weight=0)
    self.chapters_view_tab.rowconfigure(1, weight=1)
    self.chapters_view_tab.columnconfigure(0, weight=1)

    top_frame = ctk.CTkFrame(self.chapters_view_tab)
    top_frame.grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    top_frame.columnconfigure(0, weight=0)
    top_frame.columnconfigure(1, weight=0)
    top_frame.columnconfigure(2, weight=0)
    top_frame.columnconfigure(3, weight=0)
    top_frame.columnconfigure(4, weight=0)
    top_frame.columnconfigure(5, weight=1)
    top_frame.columnconfigure(6, weight=0)

    prev_btn = ctk.CTkButton(top_frame, text="<< 上一章", command=self.prev_chapter, font=("Microsoft YaHei", 12))
    prev_btn.grid(row=0, column=0, padx=5, pady=5, sticky="w")

    next_btn = ctk.CTkButton(top_frame, text="下一章 >>", command=self.next_chapter, font=("Microsoft YaHei", 12))
    next_btn.grid(row=0, column=1, padx=5, pady=5, sticky="w")

    self.chapter_select_var = ctk.StringVar(value="")
    self.chapter_select_menu = ctk.CTkOptionMenu(top_frame, values=[], variable=self.chapter_select_var, command=self.on_chapter_selected, font=("Microsoft YaHei", 12))
    self.chapter_select_menu.grid(row=0, column=2, padx=5, pady=5, sticky="w")

    save_btn = ctk.CTkButton(top_frame, text="保存修改", command=self.save_current_chapter, font=("Microsoft YaHei", 12))
    save_btn.grid(row=0, column=3, padx=5, pady=5, sticky="w")

    rewrite_btn = ctk.CTkButton(top_frame, text="局部重写", command=self.rewrite_selected_text, font=("Microsoft YaHei", 12), fg_color="#7B68EE")
    rewrite_btn.grid(row=0, column=4, padx=5, pady=5, sticky="w")

    self.chapters_word_count_label = ctk.CTkLabel(top_frame, text="字数：0", font=("Microsoft YaHei", 12))
    self.chapters_word_count_label.grid(row=0, column=5, padx=(0, 10), sticky="e")

    refresh_btn = ctk.CTkButton(top_frame, text="刷新章节列表", command=self.refresh_chapters_list, font=("Microsoft YaHei", 12))
    refresh_btn.grid(row=0, column=6, padx=5, pady=5, sticky="e")

    self.chapter_view_text = ctk.CTkTextbox(self.chapters_view_tab, wrap="word", font=("Microsoft YaHei", 12))

    def update_word_count(event=None):
        text = self.chapter_view_text.get("0.0", "end-1c")
        text_length = len(text)
        self.chapters_word_count_label.configure(text=f"字数：{text_length}")

    self.chapter_view_text.bind("<KeyRelease>", update_word_count)
    self.chapter_view_text.bind("<ButtonRelease>", update_word_count)
    TextWidgetContextMenu(self.chapter_view_text)
    self.chapter_view_text.grid(row=1, column=0, sticky="nsew", padx=5, pady=5, columnspan=7)

    self.chapters_list = []
    refresh_chapters_list(self)
def refresh_chapters_list(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        self.safe_log("未设置项目路径，无法刷新章节列表。")
        self.chapter_select_menu.configure(values=[])
        return
    chapters_dir = os.path.join(filepath, "chapters")
    if not os.path.exists(chapters_dir):
        self.safe_log("尚未找到 chapters 文件夹，请先生成章节或检查保存路径。")
        self.chapter_select_menu.configure(values=[])
        return

    all_files = os.listdir(chapters_dir)
    chapter_nums = []
    for f in all_files:
        if f.startswith("chapter_") and f.endswith(".txt"):
            number_part = f.replace("chapter_", "").replace(".txt", "")
            if number_part.isdigit():
                chapter_nums.append(number_part)
    chapter_nums.sort(key=lambda x: int(x))
    self.chapters_list = chapter_nums
    self.chapter_select_menu.configure(values=self.chapters_list)
    current_selected = self.chapter_select_var.get()
    if current_selected not in self.chapters_list:
        if self.chapters_list:
            self.chapter_select_var.set(self.chapters_list[0])
            load_chapter_content(self, self.chapters_list[0])
        else:
            self.chapter_select_var.set("")
            self.chapter_view_text.delete("0.0", "end")

def on_chapter_selected(self, value):
    load_chapter_content(self, value)

def load_chapter_content(self, chapter_number_str):
    if not chapter_number_str:
        return
    filepath = self.filepath_var.get().strip()
    chapter_file = os.path.join(filepath, "chapters", f"chapter_{chapter_number_str}.txt")
    if not os.path.exists(chapter_file):
        self.safe_log(f"章节文件 {chapter_file} 不存在！")
        return
    content = read_file(chapter_file)
    self.chapter_view_text.delete("0.0", "end")
    self.chapter_view_text.insert("0.0", content)
    _refresh_chapter_workspace(self)

def save_current_chapter(self):
    chapter_number_str = self.chapter_select_var.get()
    if not chapter_number_str:
        messagebox.showwarning("警告", "尚未选择章节，无法保存。")
        return
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先配置保存文件路径")
        return
    chapter_file = os.path.join(filepath, "chapters", f"chapter_{chapter_number_str}.txt")
    content = self.chapter_view_text.get("0.0", "end").strip()
    # 原子写入 + .bak 备份（防写入中断或崩溃丢失数据）
    try:
        if os.path.exists(chapter_file):
            shutil.copy2(chapter_file, chapter_file + ".bak")
        tmp_file = chapter_file + ".tmp"
        save_string_to_txt(content, tmp_file)
        os.replace(tmp_file, chapter_file)
    except OSError as exc:
        logging.getLogger(__name__).error("保存章节 %s 失败: %s", chapter_number_str, exc)
        messagebox.showerror("错误", f"保存失败：{exc}")
        return
    self.safe_log(f"已保存对第 {chapter_number_str} 章的修改。")
    _refresh_chapter_workspace(self)

def prev_chapter(self):
    if not self.chapters_list:
        return
    current = self.chapter_select_var.get()
    if current not in self.chapters_list:
        return
    idx = self.chapters_list.index(current)
    if idx > 0:
        new_idx = idx - 1
        self.chapter_select_var.set(self.chapters_list[new_idx])
        load_chapter_content(self, self.chapters_list[new_idx])
    else:
        messagebox.showinfo("提示", "已经是第一章了。")

def next_chapter(self):
    if not self.chapters_list:
        return
    current = self.chapter_select_var.get()
    if current not in self.chapters_list:
        return
    idx = self.chapters_list.index(current)
    if idx < len(self.chapters_list) - 1:
        new_idx = idx + 1
        self.chapter_select_var.set(self.chapters_list[new_idx])
        load_chapter_content(self, self.chapters_list[new_idx])
    else:
        messagebox.showinfo("提示", "已经是最后一章了。")


def rewrite_selected_text(self):
    if not hasattr(self, "chapter_view_text"):
        return
    try:
        selection = self.chapter_view_text.get("sel.first", "sel.last").strip()
    except Exception:
        messagebox.showinfo("提示", "请先在章节正文中选中一段文本，再执行局部重写。")
        return
    if not selection:
        messagebox.showinfo("提示", "请先在章节正文中选中一段文本，再执行局部重写。")
        return

    dialog = ctk.CTkToplevel(self.chapters_view_tab)
    dialog.title("局部重写")
    dialog.geometry("760x520")
    dialog.grab_set()

    dialog.rowconfigure(1, weight=1)
    dialog.columnconfigure(0, weight=1)

    hint = ctk.CTkLabel(dialog, text="修改指令：说明你想把选中内容改成什么效果", font=("Microsoft YaHei", 12, "bold"))
    hint.grid(row=0, column=0, padx=10, pady=(10, 4), sticky="w")

    instruction_box = ctk.CTkTextbox(dialog, height=100, wrap="word", font=("Microsoft YaHei", 12))
    instruction_box.grid(row=1, column=0, padx=10, pady=(0, 8), sticky="nsew")
    instruction_box.insert("0.0", "请保持原剧情不变，仅增强这段的节奏、冲突或情绪张力。")

    selected_label = ctk.CTkLabel(dialog, text="选中文本预览", font=("Microsoft YaHei", 12, "bold"))
    selected_label.grid(row=2, column=0, padx=10, pady=(0, 4), sticky="w")

    selected_box = ctk.CTkTextbox(dialog, height=140, wrap="word", font=("Consolas", 11))
    selected_box.grid(row=3, column=0, padx=10, pady=(0, 8), sticky="nsew")
    selected_box.insert("0.0", selection)
    selected_box.configure(state="disabled")

    btn_frame = ctk.CTkFrame(dialog, fg_color="transparent")
    btn_frame.grid(row=4, column=0, padx=10, pady=(0, 10), sticky="e")

    result = {"done": False}

    def on_rewrite():
        instruction = instruction_box.get("0.0", "end").strip()
        if not instruction:
            messagebox.showwarning("警告", "请输入重写要求。")
            return
        chapter_text = self.chapter_view_text.get("0.0", "end")
        updated = chapter_text.replace(selection, f"【局部重写目标】{selection}")
        updated = updated.replace(f"【局部重写目标】{selection}", selection)
        # 这里只做 UI 侧提示与标记，不直接调用 LLM，避免误改正文；后续可接入真正段落重写接口。
        self.chapter_view_text.insert("insert", f"\n\n【局部重写建议】{instruction}\n")
        self.safe_log("局部重写入口已建立：当前先写入修复建议，后续可接入 LLM 重写引擎。")
        result["done"] = True
        dialog.destroy()

    def on_close():
        dialog.destroy()

    confirm_btn = ctk.CTkButton(btn_frame, text="应用建议", command=on_rewrite, font=("Microsoft YaHei", 12))
    confirm_btn.pack(side="left", padx=(0, 8))
    cancel_btn = ctk.CTkButton(btn_frame, text="取消", command=on_close, font=("Microsoft YaHei", 12))
    cancel_btn.pack(side="left")
    dialog.protocol("WM_DELETE_WINDOW", on_close)


def _refresh_chapter_workspace(self):
    if not hasattr(self, "chapter_meta_text") or not hasattr(self, "chapter_diff_text"):
        return
    chapter_number = getattr(self, "chapter_select_var", None).get() if hasattr(self, "chapter_select_var") else ""
    chapter_text = self.chapter_view_text.get("0.0", "end").strip() if hasattr(self, "chapter_view_text") else ""
    blueprint_text = self.directory_text.get("0.0", "end").strip() if hasattr(self, "directory_text") else ""
    quality_index = getattr(self, "_chapter_quality_index", {}) if isinstance(getattr(self, "_chapter_quality_index", {}), dict) else {}
    quality = quality_index.get(str(chapter_number), {}) if chapter_number else {}
    status_lines = [
        f"当前章节: {chapter_number or '-'}",
        f"正文长度: {len(chapter_text)}",
        f"蓝图是否已加载: {'是' if blueprint_text else '否'}",
        f"当前文件状态: {'已编辑' if chapter_text else '空'}",
        f"最近质量分: {quality.get('final_score', '-')}",
        f"最近分类: {quality.get('failure_class', '-')}",
        f"最近原因: {quality.get('reason_text', '-')}",
    ]
    self.chapter_status_label.configure(text=f"章节状态：Chapter {chapter_number or '-'}")
    self.chapter_meta_text.configure(state="normal")
    self.chapter_meta_text.delete("0.0", "end")
    self.chapter_meta_text.insert("0.0", "\n".join(status_lines))
    if hasattr(self, "chapter_hint_label"):
        self.chapter_hint_label.configure(
            text=(
                "建议：先对照蓝图，再保存正文，最后进入定稿"
                if not quality
                else "建议：优先处理最近质量问题，再决定是否局部润色"
            )
        )
    self.chapter_meta_text.configure(state="disabled")

    if hasattr(self, "chapter_action_label"):
        if quality and quality.get("status") == "pass":
            self.chapter_action_label.configure(text="本章修复建议（通过后轻量优化）")
        elif quality:
            self.chapter_action_label.configure(text="本章修复建议（优先修复质量问题）")
        else:
            self.chapter_action_label.configure(text="本章修复建议（待建立质量闭环）")

    diff_lines = ["章节差异建议", ""]
    if blueprint_text:
        if any(k in blueprint_text for k in ("核心冲突", "冲突")) and not any(k in chapter_text for k in ("冲突", "争执", "对峙")):
            diff_lines.append("- 蓝图提到冲突，但正文未明显呈现。")
        if any(k in blueprint_text for k in ("伏笔", "暗示")) and not any(k in chapter_text for k in ("伏笔", "暗示", "埋下")):
            diff_lines.append("- 蓝图有伏笔要求，但正文未明显埋设。")
        if any(k in blueprint_text for k in ("高潮", "爆发")) and not any(k in chapter_text for k in ("高潮", "爆发", "反转")):
            diff_lines.append("- 蓝图有高潮规划，但正文未显著呈现。")
        if quality:
            diff_lines.append("")
            diff_lines.append("最近质量摘要")
            diff_lines.append(f"- 分数: {quality.get('final_score', '-')}")
            diff_lines.append(f"- 分类: {quality.get('failure_class', '-')}")
            diff_lines.append(f"- 原因: {quality.get('reason_text', '-')}")
        if len(diff_lines) == 2:
            diff_lines.append("- 当前章节与蓝图的基础信号没有明显冲突。")
    else:
        diff_lines.append("- 请先加载章节蓝图以进行对照。")
    diff_lines.append("")
    if quality:
        if quality.get("status") == "pass":
            diff_lines.append("建议：当前章节已通过最近质量检查，可优先进行保存或轻量润色。")
        else:
            diff_lines.append("建议：优先修复最近质量问题，再做全文润色。")
    else:
        diff_lines.append("建议：先建立质量闭环记录，再决定是局部修补还是重写。")
    diff_lines.append("建议：先补齐关键冲突，再做局部润色，而不是全文重写。")
    self.chapter_diff_text.configure(state="normal")
    self.chapter_diff_text.delete("0.0", "end")
    self.chapter_diff_text.insert("0.0", "\n".join(diff_lines))
    self.chapter_diff_text.configure(state="disabled")
    if hasattr(self, "chapter_action_text"):
        action_lines = ["本章修复建议", ""]
        if quality:
            if quality.get("status") == "pass":
                action_lines.extend([
                    "- 当前章节已通过最近质量检查。",
                    "- 可直接保存，或只做少量语言润色。",
                    "- 若要继续优化，优先检查节奏和过渡。",
                ])
            else:
                reason_text = str(quality.get("reason_text", ""))
                if any(k in reason_text for k in ("冲突", "hard_gate", "low_score")):
                    action_lines.append("- 优先补冲突和因果链，再考虑措辞优化。")
                if any(k in reason_text for k in ("伏笔", "暗示")):
                    action_lines.append("- 优先补伏笔或回收前文暗示。")
                if any(k in reason_text for k in ("高潮", "爆发")):
                    action_lines.append("- 优先提高事件密度，避免节奏过平。")
                if any(k in reason_text for k in ("parse", "解析")):
                    action_lines.append("- 优先检查模型输出格式与评分日志是否存在解析失败。")
                if not action_lines[2:]:
                    action_lines.append("- 建议先做局部修补，再重新进入质量闭环。")
        else:
            action_lines.extend([
                "- 尚无质量闭环记录。",
                "- 建议先生成草稿，再让质量闭环给出第一轮反馈。",
                "- 若蓝图已存在，先对照蓝图补齐关键剧情元素。",
            ])
        action_lines.append("")
        action_lines.append("执行顺序建议：补结构 → 补信息 → 再润色。")
        self.chapter_action_text.configure(state="normal")
        self.chapter_action_text.delete("0.0", "end")
        self.chapter_action_text.insert("0.0", "\n".join(action_lines))
        self.chapter_action_text.configure(state="disabled")
