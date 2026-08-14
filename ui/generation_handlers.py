# ui/generation_handlers.py
# -*- coding: utf-8 -*-
import os
import logging
import threading
import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk
import traceback
import glob
import datetime
from utils import read_file, save_string_to_txt, clear_file_content
from novel_generator import (
    Novel_architecture_generate,
    Chapter_blueprint_generate,
    generate_chapter_draft,
    finalize_chapter,
    import_knowledge_file,
    clear_vector_store,
    enrich_chapter_text,
    build_chapter_prompt,
)
from consistency_checker import check_consistency
from config_manager import load_config, save_config


def _sync_config_for_generation(self):
    """Reload config from file and sync current UI api_key into loaded_config before generation."""
    try:
        self.loaded_config = load_config(self.config_file)
        _cfg_name = self.interface_config_var.get()
        if _cfg_name and _cfg_name in self.loaded_config.get("llm_configs", {}):
            _ui_key = self.api_key_var.get()
            if _ui_key:
                self.loaded_config["llm_configs"][_cfg_name]["api_key"] = _ui_key
                save_config(self.loaded_config, self.config_file)
    except Exception:
        logging.getLogger(__name__).debug("config sync before generation skipped", exc_info=True)


def _ask_yes_no_threadsafe(master, title: str, message: str, timeout: float = 300.0) -> bool:
    """Marshal messagebox.askyesno to the Tk main thread.

    audit P0-G: Tkinter 非线程安全，在 daemon 线程内直接调用 messagebox.askyesno 会引发
    竞态（窗口无响应、事件丢失、偶发崩溃）。所有 `def task():` 内的 askyesno 必须经此 helper。

    主线程内调用直接转发；非主线程则用 master.after(0, ...) 调度并等待结果。

    Args:
        master: Tk 根 widget（self.master）。
        title: 对话框标题。
        message: 对话框消息正文。
        timeout: 等待用户响应的秒数，超时返回 False（默认 5 分钟，防 UI 死锁）。

    Returns:
        True 表示用户点击 Yes；False 表示 No、超时或 marshal 异常。
    """
    if threading.current_thread() is threading.main_thread():
        return messagebox.askyesno(title, message)
    result = {"yes": False}
    done = threading.Event()

    def _ask():
        try:
            result["yes"] = messagebox.askyesno(title, message)
        except Exception:
            logging.getLogger(__name__).warning(
                "askyesno marshal failed: %s / %s", title, message, exc_info=True
            )
        finally:
            done.set()

    master.after(0, _ask)
    if not done.wait(timeout=timeout):
        logging.getLogger(__name__).warning(
            "askyesno timed out after %.0fs: %s / %s", timeout, title, message
        )
        return False
    return result["yes"]


def _set_generation_progress(self, text: str, value: float | None = None):
    if hasattr(self, "global_progress_label"):
        self.global_progress_label.configure(text=text)
    if value is not None and hasattr(self, "global_progressbar"):
        try:
            self.global_progressbar.set(max(0.0, min(1.0, float(value))))
        except Exception:
            pass


def _reset_generation_progress(self):
    _set_generation_progress(self, "生成进度：空闲", 0.0)


def cancel_current_generation(self):
    token = getattr(self, "_current_generation_cancel_token", None)
    if token is not None:
        try:
            token.request_cancel()
            _set_generation_progress(self, "生成进度：取消请求已发送", 0.0)
            self.safe_log("已请求中止当前生成任务，等待当前步骤结束。")
        except Exception:
            self.safe_log("中止请求失败，但不会影响下一次生成。")
    else:
        self.safe_log("当前没有正在运行的生成任务。")


def generate_novel_architecture_ui(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先选择保存文件路径")
        return

    def task():
        _sync_config_for_generation(self)
        confirm = _ask_yes_no_threadsafe(self.master, "确认", "确定要生成小说架构吗？")
        if not confirm:
            self.enable_button_safe(self.btn_generate_architecture)
            return

        self.disable_button_safe(self.btn_generate_architecture)
        self._current_generation_cancel_token = None
        _set_generation_progress(self, "生成进度：架构生成中", 0.2)
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(current_stage="architecture", workflow_route="architecture", block_reason="", can_finalize=False, retry_count=0)
        try:
            interface_format = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "interface_format"
            ]
            api_key = self.loaded_config["llm_configs"][self.architecture_llm_var.get()]["api_key"]
            base_url = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "base_url"
            ]
            model_name = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "model_name"
            ]
            temperature = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "temperature"
            ]
            max_tokens = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "max_tokens"
            ]
            timeout_val = self.loaded_config["llm_configs"][self.architecture_llm_var.get()][
                "timeout"
            ]

            topic = self.topic_text.get("0.0", "end").strip()
            genre = self.genre_var.get().strip()
            num_chapters = self.safe_get_int(self.num_chapters_var, 10)
            word_number = self.safe_get_int(self.word_number_var, 3000)
            # 获取内容指导
            user_guidance = self.user_guide_text.get("0.0", "end").strip()

            self.safe_log("开始生成小说架构...")
            Novel_architecture_generate(
                interface_format=interface_format,
                api_key=api_key,
                base_url=base_url,
                llm_model=model_name,
                topic=topic,
                genre=genre,
                number_of_chapters=num_chapters,
                word_number=word_number,
                filepath=filepath,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout_val,
                user_guidance=user_guidance,  # 添加内容指导参数
            )
            if hasattr(self, "sync_pipeline_state"):
                self.sync_pipeline_state(
                    current_stage="architecture_done",
                    workflow_route="architecture_done",
                    last_update=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
            _set_generation_progress(self, "生成进度：架构已完成", 0.25)
            self.safe_log("✅ 小说架构生成完成。请在 '小说设定' 标签页查看或编辑。")
        except Exception:
            self.handle_exception("生成小说架构时出错")
        finally:
            self.enable_button_safe(self.btn_generate_architecture)

    threading.Thread(target=task, daemon=True).start()


def generate_chapter_blueprint_ui(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先选择保存文件路径")
        return

    def task():
        _sync_config_for_generation(self)
        if not _ask_yes_no_threadsafe(self.master, "确认", "确定要生成章节目录吗？"):
            self.enable_button_safe(self.btn_generate_directory)
            return
        self.disable_button_safe(self.btn_generate_directory)
        self._current_generation_cancel_token = None
        _set_generation_progress(self, "生成进度：章节目录生成中", 0.45)
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(current_stage="blueprint", workflow_route="blueprint", block_reason="", can_finalize=False, retry_count=0)
        try:
            number_of_chapters = self.safe_get_int(self.num_chapters_var, 10)

            interface_format = self.loaded_config["llm_configs"][
                self.chapter_outline_llm_var.get()
            ]["interface_format"]
            api_key = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "api_key"
            ]
            base_url = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "base_url"
            ]
            model_name = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "model_name"
            ]
            temperature = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "temperature"
            ]
            max_tokens = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "max_tokens"
            ]
            timeout_val = self.loaded_config["llm_configs"][self.chapter_outline_llm_var.get()][
                "timeout"
            ]

            user_guidance = self.user_guide_text.get("0.0", "end").strip()  # 新增获取用户指导

            self.safe_log("开始生成章节蓝图...")
            Chapter_blueprint_generate(
                interface_format=interface_format,
                api_key=api_key,
                base_url=base_url,
                llm_model=model_name,
                number_of_chapters=number_of_chapters,
                filepath=filepath,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout=timeout_val,
                user_guidance=user_guidance,  # 新增参数
            )
            if hasattr(self, "sync_pipeline_state"):
                self.sync_pipeline_state(
                    current_stage="blueprint_done",
                    workflow_route="blueprint_done",
                    last_update=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
            _set_generation_progress(self, "生成进度：章节目录已完成", 0.55)
            self.safe_log("✅ 章节蓝图生成完成。请在 '章节目录' 标签页查看或编辑。")
        except Exception:
            self.handle_exception("生成章节蓝图时出错")
        finally:
            self.enable_button_safe(self.btn_generate_directory)

    threading.Thread(target=task, daemon=True).start()


def generate_chapter_draft_ui(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先配置保存文件路径。")
        return

    def task():
        _sync_config_for_generation(self)
        self.disable_button_safe(self.btn_generate_chapter)
        self._current_generation_cancel_token = None
        try:
            _draft_model_key = self.prompt_draft_llm_var.get()
            _op = self.loaded_config.get("other_params", {})
            if _op.get("alternating_models"):
                _ch = int(_op.get("chapter_num", "1"))
                _ac = _op.get("alternating_config", {})
                _draft_model_key = _ac.get(
                    "odd_chapters" if _ch % 2 == 1 else "even_chapters", _draft_model_key
                )
            interface_format = self.loaded_config["llm_configs"][_draft_model_key][
                "interface_format"
            ]
            api_key = self.loaded_config["llm_configs"][_draft_model_key]["api_key"]
            base_url = self.loaded_config["llm_configs"][_draft_model_key][
                "base_url"
            ]
            model_name = self.loaded_config["llm_configs"][_draft_model_key][
                "model_name"
            ]
            temperature = self.loaded_config["llm_configs"][_draft_model_key][
                "temperature"
            ]
            max_tokens = self.loaded_config["llm_configs"][_draft_model_key][
                "max_tokens"
            ]
            timeout_val = self.loaded_config["llm_configs"][_draft_model_key][
                "timeout"
            ]

            chap_num = self.safe_get_int(self.chapter_num_var, 1)
            word_number = self.safe_get_int(self.word_number_var, 3000)
            user_guidance = self.user_guide_text.get("0.0", "end").strip()

            char_inv = self.characters_involved_var.get().strip()
            key_items = self.key_items_var.get().strip()
            scene_loc = self.scene_location_var.get().strip()
            time_constr = self.time_constraint_var.get().strip()

            embedding_api_key = self.embedding_api_key_var.get().strip()
            embedding_url = self.embedding_url_var.get().strip()
            embedding_interface_format = self.embedding_interface_format_var.get().strip()
            embedding_model_name = self.embedding_model_name_var.get().strip()
            embedding_k = self.safe_get_int(self.embedding_retrieval_k_var, 4)

            self.safe_log(f"生成第{chap_num}章草稿：准备生成请求提示词...")

            # 调用新添加的 build_chapter_prompt 函数构造初始提示词
            prompt_text = build_chapter_prompt(
                api_key=api_key,
                base_url=base_url,
                model_name=model_name,
                filepath=filepath,
                novel_number=chap_num,
                word_number=word_number,
                temperature=temperature,
                user_guidance=user_guidance,
                characters_involved=char_inv,
                key_items=key_items,
                scene_location=scene_loc,
                time_constraint=time_constr,
                embedding_api_key=embedding_api_key,
                embedding_url=embedding_url,
                embedding_interface_format=embedding_interface_format,
                embedding_model_name=embedding_model_name,
                embedding_retrieval_k=embedding_k,
                interface_format=interface_format,
                max_tokens=max_tokens,
                timeout=timeout_val,
            )

            # 弹出可编辑提示词对话框，等待用户确认或取消
            result = {"prompt": None}
            event = threading.Event()

            def create_dialog():
                dialog = ctk.CTkToplevel(self.master)
                dialog.title("当前章节请求提示词（可编辑）")
                dialog.geometry("600x400")
                text_box = ctk.CTkTextbox(dialog, wrap="word", font=("Microsoft YaHei", 12))
                text_box.pack(fill="both", expand=True, padx=10, pady=10)

                # 字数统计标签
                wordcount_label = ctk.CTkLabel(dialog, text="字数：0", font=("Microsoft YaHei", 12))
                wordcount_label.pack(side="left", padx=(10, 0), pady=5)

                # 插入角色内容
                final_prompt = prompt_text
                role_names = [
                    name.strip()
                    for name in self.char_inv_text.get("0.0", "end").strip().split(",")
                    if name.strip()
                ]
                role_lib_path = os.path.join(filepath, "角色库")
                role_contents = []

                if os.path.exists(role_lib_path):
                    for root, dirs, files in os.walk(role_lib_path):
                        for file in files:
                            if file.endswith(".txt") and os.path.splitext(file)[0] in role_names:
                                file_path = os.path.join(root, file)
                                try:
                                    with open(file_path, "r", encoding="utf-8") as f:
                                        role_contents.append(
                                            f.read().strip()
                                        )  # 直接使用文件内容，不添加重复名字
                                except Exception as e:
                                    self.safe_log(f"读取角色文件 {file} 失败: {str(e)}")

                if role_contents:
                    role_content_str = "\n".join(role_contents)
                    # 更精确的替换逻辑，处理不同情况下的占位符
                    placeholder_variations = [
                        "核心人物(可能未指定)：{characters_involved}",
                        "核心人物：{characters_involved}",
                        "核心人物(可能未指定):{characters_involved}",
                        "核心人物:{characters_involved}",
                    ]

                    for placeholder in placeholder_variations:
                        if placeholder in final_prompt:
                            final_prompt = final_prompt.replace(
                                placeholder, f"核心人物：\n{role_content_str}"
                            )
                            break
                    else:  # 如果没有找到任何已知占位符变体
                        lines = final_prompt.split("\n")
                        for i, line in enumerate(lines):
                            if "核心人物" in line and "：" in line:
                                lines[i] = f"核心人物：\n{role_content_str}"
                                break
                        final_prompt = "\n".join(lines)

                text_box.insert("0.0", final_prompt)

                # 更新字数函数
                def update_word_count(event=None):
                    text = text_box.get("0.0", "end-1c")
                    text_length = len(text)
                    wordcount_label.configure(text=f"字数：{text_length}")

                text_box.bind("<KeyRelease>", update_word_count)
                text_box.bind("<ButtonRelease>", update_word_count)
                update_word_count()  # 初始化统计

                button_frame = ctk.CTkFrame(dialog)
                button_frame.pack(pady=10)

                def on_confirm():
                    result["prompt"] = text_box.get("1.0", "end").strip()
                    dialog.destroy()
                    event.set()

                def on_cancel():
                    result["prompt"] = None
                    dialog.destroy()
                    event.set()

                btn_confirm = ctk.CTkButton(
                    button_frame, text="确认使用", font=("Microsoft YaHei", 12), command=on_confirm
                )
                btn_confirm.pack(side="left", padx=10)
                btn_cancel = ctk.CTkButton(
                    button_frame, text="取消请求", font=("Microsoft YaHei", 12), command=on_cancel
                )
                btn_cancel.pack(side="left", padx=10)
                # 若用户直接关闭弹窗，则调用 on_cancel 处理
                dialog.protocol("WM_DELETE_WINDOW", on_cancel)
                dialog.grab_set()

            self.master.after(0, create_dialog)
            if not event.wait(timeout=3600):
                self.safe_log("⚠️ 等待用户操作超时（1小时），自动取消。")
                return
            edited_prompt = result["prompt"]
            if edited_prompt is None:
                self.safe_log("❌ 用户取消了草稿生成请求。")
                return

            self.safe_log("开始生成章节草稿...")
            if hasattr(self, "sync_pipeline_state"):
                self.sync_pipeline_state(
                    current_stage="drafting",
                    workflow_route="drafting",
                    current_chapter=str(chap_num),
                    current_model=_draft_model_key,
                    quality_score=None,
                    retry_count=0,
                    block_reason="",
                    can_finalize=False,
                    last_update=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
            _set_generation_progress(self, "生成进度：章节草稿生成中", 0.75)
            from novel_generator.chapter import generate_chapter_draft

            self.safe_log(f"   📝 第{chap_num}章草稿生成中...")
            _ts = lambda msg: self.safe_log(
                f"   {datetime.datetime.now().strftime('%H:%M:%S')}    {msg}"
            )
            from novel_generator.draft_sampler import resolve_best_of_n_settings
            _bof_n, _bof_scorer = resolve_best_of_n_settings(
                self.loaded_config, _draft_model_key
            )
            draft_text = generate_chapter_draft(
                api_key=api_key,
                base_url=base_url,
                model_name=model_name,
                filepath=filepath,
                novel_number=chap_num,
                word_number=word_number,
                temperature=temperature,
                user_guidance=user_guidance,
                characters_involved=char_inv,
                key_items=key_items,
                scene_location=scene_loc,
                time_constraint=time_constr,
                embedding_api_key=embedding_api_key,
                embedding_url=embedding_url,
                embedding_interface_format=embedding_interface_format,
                embedding_model_name=embedding_model_name,
                embedding_retrieval_k=embedding_k,
                interface_format=interface_format,
                max_tokens=max_tokens,
                timeout=timeout_val,
                custom_prompt_text=edited_prompt,  # 使用用户编辑后的提示词
                progress_callback=_ts,
                draft_sample_count=_bof_n,
                scorer_llm_config=_bof_scorer,
            )
            if draft_text:
                self.safe_log(f"✅ 第{chap_num}章草稿生成完成。请在左侧查看或编辑。")
                self.master.after(0, lambda: self.show_chapter_in_textbox(draft_text))
                _set_generation_progress(self, "生成进度：章节草稿已完成", 0.82)
            else:
                self.safe_log("⚠️ 本章草稿生成失败或无内容。")
        except Exception:
            self.handle_exception("生成章节草稿时出错")
        finally:
            self.enable_button_safe(self.btn_generate_chapter)

    threading.Thread(target=task, daemon=True).start()


def finalize_chapter_ui(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先配置保存文件路径。")
        return

    def task():
        _sync_config_for_generation(self)
        if not _ask_yes_no_threadsafe(self.master, "确认", "确定要定稿当前章节吗？"):
            self.enable_button_safe(self.btn_finalize_chapter)
            return

        self.disable_button_safe(self.btn_finalize_chapter)
        self._current_generation_cancel_token = None
        _set_generation_progress(self, "生成进度：章节定稿中", 0.9)
        try:
            interface_format = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "interface_format"
            ]
            api_key = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()]["api_key"]
            base_url = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "base_url"
            ]
            model_name = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "model_name"
            ]
            temperature = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "temperature"
            ]
            max_tokens = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "max_tokens"
            ]
            timeout_val = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
                "timeout"
            ]

            embedding_api_key = self.embedding_api_key_var.get().strip()
            embedding_url = self.embedding_url_var.get().strip()
            embedding_interface_format = self.embedding_interface_format_var.get().strip()
            embedding_model_name = self.embedding_model_name_var.get().strip()

            chap_num = self.safe_get_int(self.chapter_num_var, 1)
            word_number = self.safe_get_int(self.word_number_var, 3000)

            self.safe_log(f"开始定稿第{chap_num}章...")

            chapters_dir = os.path.join(filepath, "chapters")
            os.makedirs(chapters_dir, exist_ok=True)
            chapter_file = os.path.join(chapters_dir, f"chapter_{chap_num}.txt")

            edited_text = self.chapter_result.get("0.0", "end").strip()

            if len(edited_text) < 0.7 * word_number:
                ask = _ask_yes_no_threadsafe(
                    self.master,
                    "字数不足",
                    f"当前章节字数 ({len(edited_text)}) 低于目标字数({word_number})的70%，是否要尝试扩写？",
                )
                if ask:
                    self.safe_log("正在扩写章节内容...")
                    enriched = enrich_chapter_text(
                        chapter_text=edited_text,
                        word_number=word_number,
                        api_key=api_key,
                        base_url=base_url,
                        model_name=model_name,
                        temperature=temperature,
                        interface_format=interface_format,
                        max_tokens=max_tokens,
                        timeout=timeout_val,
                    )
                    edited_text = enriched
                    self.master.after(0, lambda: self.chapter_result.delete("0.0", "end"))
                    self.master.after(0, lambda: self.chapter_result.insert("0.0", edited_text))
            clear_file_content(chapter_file)
            save_string_to_txt(edited_text, chapter_file)
            _ts_final = lambda msg: self.safe_log(
                f"   {datetime.datetime.now().strftime('%H:%M:%S')}    {msg}"
            )
            edited_text = _run_quality_loop_with_reporting(
                self,
                chapter_num=chap_num,
                draft_text=edited_text,
                word_number=word_number,
                _ts=_ts_final,
            )
            if not edited_text or len(edited_text) <= 10:
                _ts_final(f"⚠️ 第{chap_num}章质量闭环未通过，跳过定稿。")
                return
            clear_file_content(chapter_file)
            save_string_to_txt(edited_text, chapter_file)

            finalize_chapter(
                novel_number=chap_num,
                word_number=word_number,
                api_key=api_key,
                base_url=base_url,
                model_name=model_name,
                temperature=temperature,
                filepath=filepath,
                embedding_api_key=embedding_api_key,
                embedding_url=embedding_url,
                embedding_interface_format=embedding_interface_format,
                embedding_model_name=embedding_model_name,
                interface_format=interface_format,
                max_tokens=max_tokens,
                timeout=timeout_val,
                progress_callback=lambda msg: self.safe_log(
                    f"   {datetime.datetime.now().strftime('%H:%M:%S')}    {msg}"
                ),
            )
            if hasattr(self, "sync_pipeline_state"):
                self.sync_pipeline_state(
                    current_stage="finalized",
                    workflow_route="finalized",
                    current_chapter=str(chap_num),
                    block_reason="",
                    can_finalize=False,
                    last_update=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                )
            if hasattr(self, "_refresh_blueprint_checklist"):
                self._refresh_blueprint_checklist()
            self.safe_log(f"✅ 第{chap_num}章定稿完成（已更新前文摘要、角色状态、向量库）。")
            _set_generation_progress(self, "生成进度：章节已定稿", 1.0)

            final_text = read_file(chapter_file)
            self.master.after(0, lambda: self.show_chapter_in_textbox(final_text))
        except Exception:
            self.handle_exception("定稿章节时出错")
        finally:
            self.enable_button_safe(self.btn_finalize_chapter)

    threading.Thread(target=task, daemon=True).start()


def do_consistency_check(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先配置保存文件路径。")
        return

    def task():
        _sync_config_for_generation(self)
        self.disable_button_safe(self.btn_check_consistency)
        try:
            interface_format = self.loaded_config["llm_configs"][
                self.consistency_review_llm_var.get()
            ]["interface_format"]
            api_key = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "api_key"
            ]
            base_url = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "base_url"
            ]
            model_name = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "model_name"
            ]
            temperature = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "temperature"
            ]
            max_tokens = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "max_tokens"
            ]
            timeout = self.loaded_config["llm_configs"][self.consistency_review_llm_var.get()][
                "timeout"
            ]

            chap_num = self.safe_get_int(self.chapter_num_var, 1)
            chap_file = os.path.join(filepath, "chapters", f"chapter_{chap_num}.txt")
            chapter_text = read_file(chap_file)

            if not chapter_text.strip():
                self.safe_log("⚠️ 当前章节文件为空或不存在，无法审校。")
                return

            self.safe_log("开始一致性审校...")
            result = check_consistency(
                novel_setting="",
                character_state=read_file(os.path.join(filepath, "character_state.txt")),
                global_summary=read_file(os.path.join(filepath, "global_summary.txt")),
                chapter_text=chapter_text,
                api_key=api_key,
                base_url=base_url,
                model_name=model_name,
                temperature=temperature,
                interface_format=interface_format,
                max_tokens=max_tokens,
                timeout=timeout,
                plot_arcs="",
            )
            self.safe_log("审校结果：")
            self.safe_log(result)
        except Exception:
            self.handle_exception("审校时出错")
        finally:
            self.enable_button_safe(self.btn_check_consistency)

    threading.Thread(target=task, daemon=True).start()


def generate_batch_ui(self):

    # PenBo 优化界面，使用customtkinter进行批量生成章节界面
    def open_batch_dialog():
        dialog = ctk.CTkToplevel()
        dialog.title("批量生成章节")

        chapter_file = os.path.join(self.filepath_var.get().strip(), "chapters")
        files = glob.glob(os.path.join(chapter_file, "chapter_*.txt"))
        if not files:
            num = 1
        else:
            num = max(int(os.path.basename(f).split("_")[1].split(".")[0]) for f in files) + 1

        dialog.geometry("400x200")
        dialog.resizable(False, False)

        # 创建网格布局
        dialog.grid_columnconfigure(0, weight=0)
        dialog.grid_columnconfigure(1, weight=1)
        dialog.grid_columnconfigure(2, weight=0)
        dialog.grid_columnconfigure(3, weight=1)

        # 起始章节
        ctk.CTkLabel(dialog, text="起始章节:").grid(row=0, column=0, padx=10, pady=10, sticky="w")
        entry_start = ctk.CTkEntry(dialog)
        entry_start.grid(row=0, column=1, padx=10, pady=10, sticky="ew")
        entry_start.insert(0, str(num))

        # 结束章节
        ctk.CTkLabel(dialog, text="结束章节:").grid(row=0, column=2, padx=10, pady=10, sticky="w")
        entry_end = ctk.CTkEntry(dialog)
        entry_end.grid(row=0, column=3, padx=10, pady=10, sticky="ew")

        # 期望字数
        ctk.CTkLabel(dialog, text="期望字数:").grid(row=1, column=0, padx=10, pady=10, sticky="w")
        entry_word = ctk.CTkEntry(dialog)
        entry_word.grid(row=1, column=1, padx=10, pady=10, sticky="ew")
        entry_word.insert(0, self.word_number_var.get())

        # 最低字数
        ctk.CTkLabel(dialog, text="最低字数:").grid(row=1, column=2, padx=10, pady=10, sticky="w")
        entry_min = ctk.CTkEntry(dialog)
        entry_min.grid(row=1, column=3, padx=10, pady=10, sticky="ew")
        entry_min.insert(0, self.word_number_var.get())

        # 自动扩写选项
        auto_enrich_bool = ctk.BooleanVar()
        auto_enrich_bool_ck = ctk.CTkCheckBox(
            dialog, text="低于最低字数时自动扩写", variable=auto_enrich_bool
        )
        auto_enrich_bool_ck.grid(row=2, column=0, columnspan=2, padx=10, pady=10, sticky="w")

        result = {
            "start": None,
            "end": None,
            "word": None,
            "min": None,
            "auto_enrich": None,
            "close": False,
        }

        def on_confirm():
            nonlocal result
            if (
                not entry_start.get()
                or not entry_end.get()
                or not entry_word.get()
                or not entry_min.get()
            ):
                messagebox.showwarning("警告", "请填写完整信息。")
                return

            result = {
                "start": entry_start.get(),
                "end": entry_end.get(),
                "word": entry_word.get(),
                "min": entry_min.get(),
                "auto_enrich": auto_enrich_bool.get(),
                "close": False,
            }
            dialog.destroy()

        def on_cancel():
            nonlocal result
            result["close"] = True
            dialog.destroy()

        # 按钮框架
        button_frame = ctk.CTkFrame(dialog)
        button_frame.grid(row=3, column=0, columnspan=4, padx=10, pady=10, sticky="ew")
        button_frame.grid_columnconfigure(0, weight=1)
        button_frame.grid_columnconfigure(1, weight=1)

        ctk.CTkButton(button_frame, text="确认", command=on_confirm).grid(
            row=0, column=0, padx=10, pady=10, sticky="e"
        )
        ctk.CTkButton(button_frame, text="取消", command=on_cancel).grid(
            row=0, column=1, padx=10, pady=10, sticky="w"
        )

        dialog.protocol("WM_DELETE_WINDOW", on_cancel)
        dialog.transient(self.master)
        dialog.wait_visibility()
        dialog.grab_set()
        dialog.wait_window(dialog)
        return result

    def generate_chapter_batch(self, i, word, min, auto_enrich):
        _batch_model_key = self.prompt_draft_llm_var.get()
        _op = self.loaded_config.get("other_params", {})
        if _op.get("alternating_models"):
            _ac = _op.get("alternating_config", {})
            _batch_model_key = _ac.get(
                "odd_chapters" if i % 2 == 1 else "even_chapters", _batch_model_key
            )
        draft_interface_format = self.loaded_config["llm_configs"][_batch_model_key][
            "interface_format"
        ]
        draft_api_key = self.loaded_config["llm_configs"][_batch_model_key][
            "api_key"
        ]
        draft_base_url = self.loaded_config["llm_configs"][_batch_model_key][
            "base_url"
        ]
        draft_model_name = self.loaded_config["llm_configs"][_batch_model_key][
            "model_name"
        ]
        draft_temperature = self.loaded_config["llm_configs"][_batch_model_key][
            "temperature"
        ]
        draft_max_tokens = self.loaded_config["llm_configs"][_batch_model_key][
            "max_tokens"
        ]
        draft_timeout = self.loaded_config["llm_configs"][_batch_model_key][
            "timeout"
        ]
        user_guidance = self.user_guide_text.get("0.0", "end").strip()

        char_inv = self.characters_involved_var.get().strip()
        key_items = self.key_items_var.get().strip()
        scene_loc = self.scene_location_var.get().strip()
        time_constr = self.time_constraint_var.get().strip()

        embedding_api_key = self.embedding_api_key_var.get().strip()
        embedding_url = self.embedding_url_var.get().strip()
        embedding_interface_format = self.embedding_interface_format_var.get().strip()
        embedding_model_name = self.embedding_model_name_var.get().strip()
        embedding_k = self.safe_get_int(self.embedding_retrieval_k_var, 4)

        prompt_text = build_chapter_prompt(
            api_key=draft_api_key,
            base_url=draft_base_url,
            model_name=draft_model_name,
            filepath=self.filepath_var.get().strip(),
            novel_number=i,
            word_number=word,
            temperature=draft_temperature,
            user_guidance=user_guidance,
            characters_involved=char_inv,
            key_items=key_items,
            scene_location=scene_loc,
            time_constraint=time_constr,
            embedding_api_key=embedding_api_key,
            embedding_url=embedding_url,
            embedding_interface_format=embedding_interface_format,
            embedding_model_name=embedding_model_name,
            embedding_retrieval_k=embedding_k,
            interface_format=draft_interface_format,
            max_tokens=draft_max_tokens,
            timeout=draft_timeout,
        )
        final_prompt = prompt_text
        role_names = [name.strip() for name in self.char_inv_text.get("0.0", "end").split("\n")]
        role_lib_path = os.path.join(self.filepath_var.get().strip(), "角色库")
        role_contents = []
        if os.path.exists(role_lib_path):
            for root, dirs, files in os.walk(role_lib_path):
                for file in files:
                    if file.endswith(".txt") and os.path.splitext(file)[0] in role_names:
                        file_path = os.path.join(root, file)
                        try:
                            with open(file_path, "r", encoding="utf-8") as f:
                                role_contents.append(
                                    f.read().strip()
                                )  # 直接使用文件内容，不添加重复名字
                        except Exception as e:
                            self.safe_log(f"读取角色文件 {file} 失败: {str(e)}")
        if role_contents:
            role_content_str = "\n".join(role_contents)
            # 更精确的替换逻辑，处理不同情况下的占位符
            placeholder_variations = [
                "核心人物(可能未指定)：{characters_involved}",
                "核心人物：{characters_involved}",
                "核心人物(可能未指定):{characters_involved}",
                "核心人物:{characters_involved}",
            ]

            for placeholder in placeholder_variations:
                if placeholder in final_prompt:
                    final_prompt = final_prompt.replace(
                        placeholder, f"核心人物：\n{role_content_str}"
                    )
                    break
            else:  # 如果没有找到任何已知占位符变体
                lines = final_prompt.split("\n")
                for i, line in enumerate(lines):
                    if "核心人物" in line and "：" in line:
                        lines[i] = f"核心人物：\n{role_content_str}"
                        break
                final_prompt = "\n".join(lines)
        self.safe_log(f"   📝 第{i}章草稿生成中...")
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(
                current_stage="batch_drafting",
                current_chapter=str(i),
                current_model=_batch_model_key,
                quality_score=None,
                retry_count=0,
                block_reason="",
                can_finalize=False,
                last_update=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            )
        _ts = lambda msg: self.safe_log(
            f"   {datetime.datetime.now().strftime('%H:%M:%S')}    {msg}"
        )
        from novel_generator.draft_sampler import resolve_best_of_n_settings
        _bof_n, _bof_scorer = resolve_best_of_n_settings(
            self.loaded_config, _batch_model_key
        )
        draft_text = generate_chapter_draft(
            api_key=draft_api_key,
            base_url=draft_base_url,
            model_name=draft_model_name,
            filepath=self.filepath_var.get().strip(),
            novel_number=i,
            word_number=word,
            temperature=draft_temperature,
            user_guidance=user_guidance,
            characters_involved=char_inv,
            key_items=key_items,
            scene_location=scene_loc,
            time_constraint=time_constr,
            embedding_api_key=embedding_api_key,
            embedding_url=embedding_url,
            embedding_interface_format=embedding_interface_format,
            embedding_model_name=embedding_model_name,
            embedding_retrieval_k=embedding_k,
            interface_format=draft_interface_format,
            max_tokens=draft_max_tokens,
            timeout=draft_timeout,
            custom_prompt_text=final_prompt,
            progress_callback=_ts,
            draft_sample_count=_bof_n,
            scorer_llm_config=_bof_scorer,
        )
        self.safe_log(f"   ✅ 第{i}章草稿完成 ({len(draft_text)}字)")

        finalize_interface_format = self.loaded_config["llm_configs"][
            self.final_chapter_llm_var.get()
        ]["interface_format"]
        finalize_api_key = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "api_key"
        ]
        finalize_base_url = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "base_url"
        ]
        finalize_model_name = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "model_name"
        ]
        finalize_temperature = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "temperature"
        ]
        finalize_max_tokens = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "max_tokens"
        ]
        finalize_timeout = self.loaded_config["llm_configs"][self.final_chapter_llm_var.get()][
            "timeout"
        ]

        chapters_dir = os.path.join(self.filepath_var.get().strip(), "chapters")
        os.makedirs(chapters_dir, exist_ok=True)
        chapter_path = os.path.join(chapters_dir, f"chapter_{i}.txt")
        if len(draft_text) < 0.7 * min and auto_enrich:
            self.safe_log(
                f"第{i}章草稿字数 ({len(draft_text)}) 低于目标字数({min})的70%，正在扩写..."
            )
            enriched = enrich_chapter_text(
                chapter_text=draft_text,
                word_number=word,
                api_key=draft_api_key,
                base_url=draft_base_url,
                model_name=draft_model_name,
                temperature=draft_temperature,
                interface_format=draft_interface_format,
                max_tokens=draft_max_tokens,
                timeout=draft_timeout,
            )
            draft_text = enriched
            self.safe_log(f"   ✅ 第{i}章扩写完成 ({len(draft_text)}字)")
        self.safe_log(f"   💾 第{i}章保存草稿")
        clear_file_content(chapter_path)
        save_string_to_txt(draft_text, chapter_path)
        draft_text = _run_quality_loop_with_reporting(
            self,
            chapter_num=i,
            draft_text=draft_text,
            word_number=word,
            _ts=_ts,
        )
        if not draft_text or len(draft_text) <= 10:
            self.safe_log(f"⚠️ 第{i}章质量闭环未通过，跳过定稿。")
            return
        clear_file_content(chapter_path)
        save_string_to_txt(draft_text, chapter_path)
        self.safe_log(f"   📝 第{i}章定稿中...")
        finalize_chapter(
            novel_number=i,
            word_number=word,
            api_key=finalize_api_key,
            base_url=finalize_base_url,
            model_name=finalize_model_name,
            temperature=finalize_temperature,
            filepath=self.filepath_var.get().strip(),
            embedding_api_key=embedding_api_key,
            embedding_url=embedding_url,
            embedding_interface_format=embedding_interface_format,
            embedding_model_name=embedding_model_name,
            interface_format=finalize_interface_format,
            max_tokens=finalize_max_tokens,
            timeout=finalize_timeout,
            progress_callback=_ts,
        )
        self.safe_log(f"✅ 第{i}章定稿完成（已更新前文摘要、角色状态、向量库）。")

    result = open_batch_dialog()
    if result["close"]:
        return

    self.disable_button_safe(self.btn_batch_generate)

    def batch_task():
        _sync_config_for_generation(self)
        failed_chapters = []
        total = int(result["end"]) - int(result["start"]) + 1
        self.safe_log(f"🔄 开始批量生成 (第{result['start']}~{result['end']}章，共{total}章)")
        try:
            for i in range(int(result["start"]), int(result["end"]) + 1):
                try:
                    generate_chapter_batch(
                        self, i, int(result["word"]), int(result["min"]), result["auto_enrich"]
                    )
                except Exception as e:
                    logging.error(f"[Batch] 第{i}章生成失败: {e}", exc_info=True)
                    self.safe_log(f"❌ 第{i}章生成失败: {str(e)[:100]}")
                    failed_chapters.append(i)

            if failed_chapters:
                self.safe_log(f"⚠️ 批量生成完成，{len(failed_chapters)} 章失败: {failed_chapters}")
            else:
                self.safe_log("✅ 批量生成全部完成")
        except Exception:
            self.handle_exception("批量生成时出错")
        finally:
            self.enable_button_safe(self.btn_batch_generate)

    threading.Thread(target=batch_task, daemon=True).start()


def import_knowledge_handler(self):
    selected_file = tk.filedialog.askopenfilename(
        title="选择要导入的知识库文件", filetypes=[("Text Files", "*.txt"), ("All Files", "*.*")]
    )
    if selected_file:

        def task():
            self.disable_button_safe(self.btn_import_knowledge)
            try:
                emb_api_key = self.embedding_api_key_var.get().strip()
                emb_url = self.embedding_url_var.get().strip()
                emb_format = self.embedding_interface_format_var.get().strip()
                emb_model = self.embedding_model_name_var.get().strip()

                # 尝试不同编码读取文件
                content = None
                encodings = ["utf-8", "gbk", "gb2312", "ansi"]
                for encoding in encodings:
                    try:
                        with open(selected_file, "r", encoding=encoding) as f:
                            content = f.read()
                            break
                    except UnicodeDecodeError:
                        continue
                    except Exception as e:
                        self.safe_log(f"读取文件时发生错误: {str(e)}")
                        raise

                if content is None:
                    raise Exception("无法以任何已知编码格式读取文件")

                # 创建临时UTF-8文件
                import tempfile
                import os

                with tempfile.NamedTemporaryFile(
                    mode="w", encoding="utf-8", delete=False, suffix=".txt"
                ) as temp:
                    temp.write(content)
                    temp_path = temp.name

                try:
                    self.safe_log(f"开始导入知识库文件: {selected_file}")
                    import_knowledge_file(
                        embedding_api_key=emb_api_key,
                        embedding_url=emb_url,
                        embedding_interface_format=emb_format,
                        embedding_model_name=emb_model,
                        file_path=temp_path,
                        filepath=self.filepath_var.get().strip(),
                    )
                    self.safe_log("✅ 知识库文件导入完成。")
                finally:
                    # 清理临时文件
                    try:
                        os.unlink(temp_path)
                    except OSError:
                        pass

            except Exception:
                self.handle_exception("导入知识库时出错")
            finally:
                self.enable_button_safe(self.btn_import_knowledge)

        try:
            thread = threading.Thread(target=task, daemon=True)
            thread.start()
        except Exception as e:
            self.enable_button_safe(self.btn_import_knowledge)
            messagebox.showerror("错误", f"线程启动失败: {str(e)}")


def clear_vectorstore_handler(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先配置保存文件路径。")
        return

    first_confirm = messagebox.askyesno("警告", "确定要清空本地向量库吗？此操作不可恢复！")
    if first_confirm:
        second_confirm = messagebox.askyesno(
            "二次确认", "你确定真的要删除所有向量数据吗？此操作不可恢复！"
        )
        if second_confirm:
            if clear_vector_store(filepath):
                self.log("已清空向量库。")
            else:
                self.log(
                    f"未能清空向量库，请关闭程序后手动删除 {filepath} 下的 vectorstore 文件夹。"
                )


def show_plot_arcs_ui(self):
    filepath = self.filepath_var.get().strip()
    if not filepath:
        messagebox.showwarning("警告", "请先在主Tab中设置保存文件路径")
        return

    plot_arcs_file = os.path.join(filepath, "plot_arcs.txt")
    if not os.path.exists(plot_arcs_file):
        messagebox.showinfo("剧情要点", "当前还未生成任何剧情要点或冲突记录。")
        return

    arcs_text = read_file(plot_arcs_file).strip()
    if not arcs_text:
        arcs_text = "当前没有记录的剧情要点或冲突。"

    top = ctk.CTkToplevel(self.master)
    top.title("剧情要点/未解决冲突")
    top.geometry("600x400")
    text_area = ctk.CTkTextbox(top, wrap="word", font=("Microsoft YaHei", 12))
    text_area.pack(fill="both", expand=True, padx=10, pady=10)
    text_area.insert("0.0", arcs_text)
    text_area.configure(state="disabled")


def _run_quality_loop_with_reporting(
    self, chapter_num: int, draft_text: str, word_number: int, _ts
) -> str:
    """运行质量闭环，评分事件实时推送至 评分日志Tab，主日志同步打印进度。

    :param chapter_num: 章节号
    :param draft_text: 待评分的草稿文本
    :param word_number: 目标字数（用于设定闭环字数阈值）
    :param _ts: 带时间戳的日志 lambda
    :return: 经过质量闭环优化后的文本（若闭环被跳过则返回原文）
    """
    from novel_generator.quality_loop_controller import QualityLoopController

    # ---- 1. 读取 quality_loop LLM 配置 ----
    quality_loop_llm_name = (
        self.quality_loop_llm_var.get() if hasattr(self, "quality_loop_llm_var") else ""
    )
    if not quality_loop_llm_name:
        _ts("⚠️ [质量闭环] 未配置质量闭环LLM，跳过质量循环评分")
        return draft_text

    ql_config = self.loaded_config.get("llm_configs", {}).get(quality_loop_llm_name, {})
    if not isinstance(ql_config, dict) or not ql_config.get("api_key"):
        _ts("⚠️ [质量闭环] 质量闭环LLM配置不完整，跳过质量循环评分")
        return draft_text

    # ---- 2. 构造 quality_policy 子配置 ----
    quality_policy = ql_config.get("quality_policy", {})
    llm_config_for_ql = {
        "interface_format": ql_config.get("interface_format", "openai"),
        "api_key": ql_config.get("api_key", ""),
        "base_url": ql_config.get("base_url", ""),
        "model_name": ql_config.get("model_name", ""),
        "temperature": ql_config.get("temperature", 0.7),
        "max_tokens": ql_config.get("max_tokens", 4000),
        "timeout": ql_config.get("timeout", 60),
        "architecture_context_budget_quality_loop": ql_config.get(
            "architecture_context_budget_quality_loop", 16000
        ),
        "quality_policy": quality_policy,
    }

    # ---- 2.5 构造 critic_llm_config（独立毒舌评审模型）----
    critic_llm_config_for_ql = None
    critique_llm_name = (
        self.critique_llm_var.get() if hasattr(self, "critique_llm_var") else ""
    )
    if critique_llm_name:
        critic_raw_cfg = self.loaded_config.get("llm_configs", {}).get(critique_llm_name, {})
        if isinstance(critic_raw_cfg, dict) and critic_raw_cfg.get("api_key"):
            critic_llm_config_for_ql = {
                "interface_format": critic_raw_cfg.get("interface_format", "openai"),
                "api_key": critic_raw_cfg.get("api_key", ""),
                "base_url": critic_raw_cfg.get("base_url", ""),
                "model_name": critic_raw_cfg.get("model_name", ""),
                "timeout": critic_raw_cfg.get("timeout", 60),
            }

    # ---- 2.6 构造 polish_llm_config（独立润色模型）----
    polish_llm_config_for_ql = None
    polish_cfg = self.loaded_config.get("choose_configs", {}).get("polish_llm", "")
    if polish_cfg:
        polish_raw = self.loaded_config.get("llm_configs", {}).get(polish_cfg, {})
        if isinstance(polish_raw, dict) and polish_raw.get("api_key"):
            polish_llm_config_for_ql = {
                "interface_format": polish_raw.get("interface_format", "openai"),
                "api_key": polish_raw.get("api_key", ""),
                "base_url": polish_raw.get("base_url", ""),
                "model_name": polish_raw.get("model_name", ""),
                "temperature": polish_raw.get("temperature", 0.9),
                "max_tokens": polish_raw.get("max_tokens", 4096),
                "timeout": polish_raw.get("timeout", 120),
            }

    # ---- 2.7 构造 rewrite_llm_config（独立长文重写模型）----
    # GLM coding 端点会截断整章重写，所以重写单独走一个能稳定输出长文的模型
    # (DeepSeek)。评分/诊断/压缩仍用主 quality_loop_llm (GLM, 跨模型评审)。
    rewrite_llm_config_for_ql = None
    rewrite_cfg_name = self.loaded_config.get("choose_configs", {}).get("rewrite_llm", "")
    if rewrite_cfg_name:
        rewrite_raw = self.loaded_config.get("llm_configs", {}).get(rewrite_cfg_name, {})
        if isinstance(rewrite_raw, dict) and rewrite_raw.get("api_key"):
            rewrite_llm_config_for_ql = {
                "interface_format": rewrite_raw.get("interface_format", "openai"),
                "api_key": rewrite_raw.get("api_key", ""),
                "base_url": rewrite_raw.get("base_url", ""),
                "model_name": rewrite_raw.get("model_name", ""),
                "temperature": rewrite_raw.get("temperature", 0.7),
                "max_tokens": rewrite_raw.get("max_tokens", 32768),
                "timeout": rewrite_raw.get("timeout", 600),
            }

    # ---- 3. 创建 progress_callback 桥接 ----
    def _quality_progress_callback(step_name: str, progress: float, payload=None):
        """桥接 QualityLoopController 的 3-arg callback 到 UI 日志 + 评分事件。"""
        # 所有进度都输出到主日志（带时间戳）
        _ts(f"🔄 [质量闭环] {step_name} ({progress:.0%})")

        # 当 payload 是评分事件时，推送到评分日志Tab
        if isinstance(payload, dict) and payload.get("event_type") == "score_round":
            try:
                self.safe_log_quality_score_event(payload)
            except Exception:
                logging.debug("quality_score_event 推送失败", exc_info=True)

    # ---- 4. 创建 QualityLoopController 并执行 ----
    _ts(f"📊 [质量闭环] 第{chapter_num}章启动质量循环评分...")
    if hasattr(self, "sync_pipeline_state"):
        self.sync_pipeline_state(
            current_stage="quality_loop",
            current_chapter=str(chapter_num),
            block_reason="",
            can_finalize=False,
        )
    try:
        controller = QualityLoopController(
            novel_path=self.filepath_var.get().strip(),
            llm_config=llm_config_for_ql,
            critic_llm_config=critic_llm_config_for_ql,
            polish_llm_config=polish_llm_config_for_ql,
            rewrite_llm_config=rewrite_llm_config_for_ql,
        )
        threshold = (
            quality_policy.get("default_quality_threshold", 8.5) if quality_policy else 8.5
        )
        result = controller.execute_quality_loop(
            initial_content=draft_text,
            chapter_num=chapter_num,
            threshold=threshold,
            progress_callback=_quality_progress_callback,
            target_word_count=word_number,
        )
    except Exception as e:
        _ts(f"❌ [质量闭环] 第{chapter_num}章质量循环异常: {str(e)[:120]}")
        logging.error("[quality_loop] 第%s章异常: %s", chapter_num, e, exc_info=True)
        return draft_text

    # ---- 5. 汇报结果 ----
    final_score = result.get("final_score", 0.0)
    iterations = result.get("iterations", 0)
    status = result.get("status", "unknown")
    failure_class = result.get("failure_class", "none")
    hard_gate_blocked = result.get("hard_gate_blocked", False)
    hard_gate_reasons = result.get("hard_gate_reasons", [])

    if hasattr(self, "_refresh_failure_class_panel"):
        self._refresh_failure_class_panel(failure_class=failure_class, status=status, reasons=hard_gate_reasons)

    if hard_gate_blocked:
        reasons_str = ", ".join(hard_gate_reasons[:5]) if hard_gate_reasons else "未知"
        _ts(
            f"🚫 [质量闭环] 第{chapter_num}章被硬门控拦截 "
            f"(最终分={final_score:.2f}, {iterations}轮, 原因: {reasons_str})"
        )
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(
                current_stage="quality_blocked",
                current_chapter=str(chapter_num),
                quality_score=final_score,
                retry_count=iterations,
                block_reason=reasons_str,
                can_finalize=False,
            )
        if hasattr(self, "_refresh_blueprint_checklist"):
            self._refresh_blueprint_checklist()
    elif status == "pass":
        _ts(f"✅ [质量闭环] 第{chapter_num}章通过 (最终分={final_score:.2f}, {iterations}轮)")
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(
                current_stage="quality_pass",
                current_chapter=str(chapter_num),
                quality_score=final_score,
                retry_count=iterations,
                block_reason="",
                can_finalize=True,
            )
        if hasattr(self, "_refresh_blueprint_checklist"):
            self._refresh_blueprint_checklist()
    else:
        _ts(
            f"⚠️ [质量闭环] 第{chapter_num}章结束 "
            f"(最终分={final_score:.2f}, {iterations}轮, 状态: {status})"
        )
        block_text = reasons_str if hard_gate_blocked else status
        if hasattr(self, "sync_pipeline_state"):
            self.sync_pipeline_state(
                current_stage=f"quality_{status}",
                current_chapter=str(chapter_num),
                quality_score=final_score,
                retry_count=iterations,
                block_reason=block_text,
                can_finalize=False,
            )
        if hasattr(self, "_refresh_blueprint_checklist"):
            self._refresh_blueprint_checklist()

    # P1-D fix: Block finalization when the quality loop cannot rescue the
    # chapter (hard_rejected=critical-low score, hard_gate_blocked=consistency
    # hard-gate like rule_conflict/llm_consistency, llm_auth_failure=auth broke).
    if status in ("hard_rejected", "hard_gate_blocked", "llm_auth_failure"):
        _ts(
            f"⛔ [质量闭环] 第{chapter_num}章最终分 {final_score:.2f} 未达最低门槛，"
            f"跳过定稿（需人工审核或重新生成）"
        )
        # Return empty string so callers (single-chapter + batch) skip finalization
        return ""

    # 返回优化后的内容（若闭环失败则返回原文）
    optimized_content = result.get("content", "")
    if optimized_content:
        from novel_generator.chapter import _detect_text_garbled

        if _detect_text_garbled(optimized_content):
            _ts(f"⚠️ [质量闭环] 第{chapter_num}章优化结果疑似乱码，使用原文")
            return draft_text
        # FIX: quality loop rewrites body text and strips the chapter
        # title added at draft time. Re-add it before returning.
        try:
            from chapter_title_utils import add_chapter_title_if_missing
            from chapter_directory_parser import load_chapter_info

            _novel_path = self.filepath_var.get().strip()
            _ci = load_chapter_info(_novel_path, chapter_num)
            _ch_title = _ci.get("chapter_title", f"第{chapter_num}章")
            optimized_content = add_chapter_title_if_missing(
                optimized_content, chapter_num, _ch_title
            )
        except Exception:
            logging.warning(
                "[quality_loop] 第%s章标题补全失败", chapter_num, exc_info=True
            )
        return optimized_content
    return draft_text
