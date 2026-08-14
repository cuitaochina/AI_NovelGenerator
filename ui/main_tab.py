# ui/main_tab.py
# -*- coding: utf-8 -*-
import customtkinter as ctk
from tkinter import messagebox
from ui.context_menu import TextWidgetContextMenu

def build_main_tab(self):
    """
    主Tab包含左侧的"本章内容"编辑框和输出日志，以及右侧的主要操作和参数设置区
    """
    self.main_tab = self.tabview.add("主要功能")
    self.main_tab.rowconfigure(0, weight=0)
    self.main_tab.rowconfigure(1, weight=1)
    self.main_tab.columnconfigure(0, weight=1)

    self.global_status_frame = ctk.CTkFrame(self.main_tab)
    self.global_status_frame.grid(row=0, column=0, sticky="ew", padx=2, pady=(2, 0))
    self.global_status_frame.columnconfigure(0, weight=1)
    self.global_status_frame.rowconfigure(0, weight=0)
    self.global_status_frame.rowconfigure(1, weight=0)
    self.global_status_frame.rowconfigure(2, weight=0)
    self.global_status_frame.rowconfigure(3, weight=0)

    self.global_status_label = ctk.CTkLabel(
       self.global_status_frame,
       text="全局状态：加载中...",
       font=("Microsoft YaHei", 12, "bold"),
       anchor="w",
    )
    self.global_status_label.grid(row=0, column=0, padx=10, pady=(8, 2), sticky="w")

    self.global_status_text = ctk.CTkTextbox(self.global_status_frame, height=28, wrap="word", font=("Consolas", 11))
    TextWidgetContextMenu(self.global_status_text)
    self.global_status_text.grid(row=1, column=0, sticky="ew", padx=10, pady=(0, 4))
    self.global_status_text.insert("0.0", "正在初始化全局状态")
    self.global_status_text.configure(state="disabled")

    self.global_progress_label = ctk.CTkLabel(
       self.global_status_frame,
       text="生成进度：空闲",
       font=("Microsoft YaHei", 11),
       text_color="gray",
       anchor="w",
    )
    self.global_progress_label.grid(row=2, column=0, padx=10, pady=(0, 2), sticky="w")

    self.global_progressbar = ctk.CTkProgressBar(self.global_status_frame, height=12)
    self.global_progressbar.grid(row=3, column=0, sticky="ew", padx=10, pady=(0, 4))
    self.global_progressbar.set(0)

    self.onboarding_label = ctk.CTkLabel(
       self.global_status_frame,
       text="新手流程：1 配置模型 → 2 填写设定 → 3 生成架构 → 4 生成目录 → 5 生成章节",
       font=("Microsoft YaHei", 11),
       text_color="gray",
       anchor="w",
    )
    self.onboarding_label.grid(row=4, column=0, padx=10, pady=(0, 4), sticky="w")

    self.main_body_frame = ctk.CTkFrame(self.main_tab)
    self.main_body_frame.grid(row=1, column=0, sticky="nsew", padx=2, pady=(0, 2))
    self.main_body_frame.rowconfigure(0, weight=1)
    self.main_body_frame.columnconfigure(0, weight=1)
    self.main_body_frame.columnconfigure(1, weight=1)

    self.left_frame = ctk.CTkFrame(self.main_body_frame)
    self.left_frame.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)

    self.right_frame = ctk.CTkFrame(self.main_body_frame)
    self.right_frame.grid(row=0, column=1, sticky="nsew", padx=2, pady=2)

    build_left_layout(self)
    build_right_layout(self)

def build_left_layout(self):
    """
    左侧区域：本章内容(可编辑) + Step流程按钮 + 输出日志(只读)
    """
    self.left_frame.grid_rowconfigure(0, weight=0)
    self.left_frame.grid_rowconfigure(1, weight=3)
    self.left_frame.grid_rowconfigure(2, weight=0)
    self.left_frame.grid_rowconfigure(3, weight=0)
    self.left_frame.grid_rowconfigure(4, weight=0)
    self.left_frame.grid_rowconfigure(5, weight=0)
    self.left_frame.grid_rowconfigure(6, weight=2)
    self.left_frame.columnconfigure(0, weight=1)

    self.chapter_label = ctk.CTkLabel(self.left_frame, text="本章内容（可编辑）  字数：0", font=("Microsoft YaHei", 12))
    self.chapter_label.grid(row=0, column=0, padx=5, pady=(5, 0), sticky="w")

    # 章节文本编辑框
    self.chapter_result = ctk.CTkTextbox(self.left_frame, wrap="word", font=("Microsoft YaHei", 14))
    TextWidgetContextMenu(self.chapter_result)
    self.chapter_result.grid(row=1, column=0, sticky="nsew", padx=5, pady=(0, 5))



    def update_word_count(event=None):
        text = self.chapter_result.get("0.0", "end")
        count = len(text) - 1  # 减去最后一个换行符
        self.chapter_label.configure(text=f"本章内容（可编辑）  字数：{count}")

    self.chapter_result.bind("<KeyRelease>", update_word_count)
    self.chapter_result.bind("<ButtonRelease>", update_word_count)

    # Step 按钮区域
    self.step_buttons_frame = ctk.CTkFrame(self.left_frame)
    self.step_buttons_frame.grid(row=2, column=0, sticky="ew", padx=5, pady=5)
    self.step_buttons_frame.columnconfigure((0, 1, 2), weight=1)

    self.workflow_hint_label = ctk.CTkLabel(
        self.left_frame,
        text="建议先完成 S1→S2→S3→S4，再进入批量生成或一致性审校",
        font=("Microsoft YaHei", 11),
        text_color="gray",
    )
    self.workflow_hint_label.grid(row=3, column=0, padx=5, pady=(0, 3), sticky="w")

    self.pipeline_state_frame = ctk.CTkFrame(self.left_frame)
    self.pipeline_state_frame.grid(row=4, column=0, sticky="ew", padx=5, pady=(0, 5))
    self.pipeline_state_frame.columnconfigure(0, weight=1)

    self.pipeline_state_label = ctk.CTkLabel(
        self.pipeline_state_frame,
        text="生成总状态",
        font=("Microsoft YaHei", 12, "bold"),
    )
    self.pipeline_state_label.grid(row=0, column=0, padx=5, pady=(5, 0), sticky="w")

    self.pipeline_state_text = ctk.CTkTextbox(self.pipeline_state_frame, height=100, wrap="word", font=("Consolas", 11))
    TextWidgetContextMenu(self.pipeline_state_text)
    self.pipeline_state_text.grid(row=1, column=0, sticky="nsew", padx=5, pady=5)
    self.pipeline_state_text.insert("0.0", "暂无状态")
    self.pipeline_state_text.configure(state="disabled")

    self.refresh_pipeline_state_view()

    self.btn_generate_architecture = ctk.CTkButton(
        self.step_buttons_frame,
        text="🔵 S1 架构生成",
        command=self.generate_novel_architecture_ui,
        font=("Microsoft YaHei", 12)
    )
    self.btn_generate_architecture.grid(row=0, column=0, padx=5, pady=2, sticky="ew")

    self.btn_generate_directory = ctk.CTkButton(
        self.step_buttons_frame,
        text="🟣 S2 章节目录",
        command=self.generate_chapter_blueprint_ui,
        font=("Microsoft YaHei", 12)
    )
    self.btn_generate_directory.grid(row=0, column=1, padx=5, pady=2, sticky="ew")

    self.btn_generate_chapter = ctk.CTkButton(
        self.step_buttons_frame,
        text="🟢 S3 单章草稿",
        command=self.generate_chapter_draft_ui,
        font=("Microsoft YaHei", 12)
    )
    self.btn_generate_chapter.grid(row=0, column=2, padx=5, pady=2, sticky="ew")

    self.btn_finalize_chapter = ctk.CTkButton(
        self.step_buttons_frame,
        text="🟠 S4 章节定稿",
        command=self.finalize_chapter_ui,
        font=("Microsoft YaHei", 12)
    )
    self.btn_finalize_chapter.grid(row=1, column=0, padx=5, pady=2, sticky="ew")

    self.btn_batch_generate = ctk.CTkButton(
        self.step_buttons_frame,
        text="🟢 S3 批量章节",
        command=self.generate_batch_ui,
        font=("Microsoft YaHei", 12)
    )
    self.btn_batch_generate.grid(row=1, column=1, padx=5, pady=2, sticky="ew")

    self.btn_cancel_generation = ctk.CTkButton(
        self.step_buttons_frame,
        text="⏹ 中止当前生成",
        command=self.cancel_current_generation,
        font=("Microsoft YaHei", 12),
        fg_color="#B22222",
    )
    self.btn_cancel_generation.grid(row=1, column=2, padx=5, pady=2, sticky="ew")

    self.step_stage_legend_label = ctk.CTkLabel(
        self.step_buttons_frame,
        text="图例：🔵S1架构生成  |  🟣S2章节目录  |  🟢S3章节生成/批量",
        font=("Microsoft YaHei", 11),
        text_color="gray",
    )
    self.step_stage_legend_label.grid(row=2, column=0, columnspan=3, padx=5, pady=(2, 0), sticky="w")

    # Step2 自动修复/续写进度可视化
    self.step2_repair_status_label = ctk.CTkLabel(
        self.step_buttons_frame,
        text="Step2状态：空闲",
        font=("Microsoft YaHei", 11),
        text_color="gray",
    )
    self.step2_repair_status_label.grid(row=3, column=0, columnspan=3, padx=5, pady=(4, 0), sticky="w")

    self.step2_repair_progressbar = ctk.CTkProgressBar(self.step_buttons_frame, height=12)
    self.step2_repair_progressbar.grid(row=4, column=0, columnspan=3, padx=5, pady=(2, 4), sticky="ew")
    self.step2_repair_progressbar.set(0)

    # 日志文本框
    log_label = ctk.CTkLabel(self.left_frame, text="输出日志 (只读，含[S1/S2/S3]阶段标记)", font=("Microsoft YaHei", 12))
    log_label.grid(row=5, column=0, padx=5, pady=(5, 0), sticky="w")

    self.log_text = ctk.CTkTextbox(self.left_frame, wrap="word", font=("Microsoft YaHei", 12))
    TextWidgetContextMenu(self.log_text)
    self.log_text.grid(row=6, column=0, sticky="nsew", padx=5, pady=(0, 5))
    self.log_text.configure(state="disabled")

def build_right_layout(self):
    """
    右侧区域：配置区(tabview) + 小说主参数 + 可选功能按钮
    """
    self.right_frame.grid_rowconfigure(0, weight=1)
    self.right_frame.columnconfigure(0, weight=1)

    # 右侧整体滚动容器
    self.right_scroll = ctk.CTkScrollableFrame(self.right_frame, orientation="vertical")
    self.right_scroll.grid(row=0, column=0, sticky="nsew", padx=2, pady=2)
    self.right_scroll.columnconfigure(0, weight=1)

    # 配置区（AI/Embedding）
    self.config_frame = ctk.CTkFrame(self.right_scroll, corner_radius=10, border_width=2, border_color="gray")
    self.config_frame.grid(row=0, column=0, sticky="ew", padx=5, pady=5)
    self.config_frame.columnconfigure(0, weight=1)
    # 其余部分将在 config_tab.py 与 novel_params_tab.py 中构建
