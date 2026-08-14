import json
import logging
import re
from pathlib import Path
from typing import Optional, Dict, Any

from chapter_quality_analyzer import ChapterQualityAnalyzer
from llm_adapters import create_llm_adapter

# Configure logging if not already configured
if not logging.getLogger().handlers:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")

FORESHADOW_LOCK_TEMPLATE = (
    "\n\n【本章最高优先级硬约束·系统机制锁定·前置伏笔章（蓝图权威，零容忍）】\n"
    "本章蓝图明确写明：「__MECH_LINE__」。\n"
    "即：本章是系统的「前置伏笔章」，系统本身不正式开启，只通过物理异常暗示其存在。\n"
    "据此强制约束如下，任何一项违反都视为生成失败：\n"
    "1. 本章不得出现任何结构化/数值化/面板化文字块。禁止形式包括但不限于：\n"
    "   — 方括号面板：「【碑文共鸣：X分】」「【残篇感应：X成】」「【残篇渊源：XX】」\n"
    "   — 冒号键值对：以「XX：YY」格式呈现的系统输出\n"
    "   — 数值刻度：「X分」「X成」「微末」「一分」「两成」等量化读数\n"
    "   — 状态判定：「命火如丝」「生机不过X昼夜」等系统判定文字\n"
    "   无论以上形式是否包装为「古篆」「铭文」「碑文」「篆字」「识海文字」\n"
    "   「神魂烙印」「残碑意志」或任何古典/感官外衣，一律禁止。\n"
    "2. 本章不得出现现代UI/科技词汇：「光幕」「面板」「提示音」「载入进度」\n"
    "   「关联度」「兼容度」「百分比」「%」「同步率」「匹配度」「结算」「判定」等，一律禁止。\n"
    "3. 系统在本章只能通过蓝图明确列举的物理异常体现（见上方蓝图原文）。\n"
    "   这些异常必须以纯粹感官描写呈现（视觉/触觉/听觉），\n"
    "   绝不可被角色「读懂」、绝不可有文字/数值/信息从中输出。\n"
    "4. 主角对系统的认知只能停留在模糊感知级别（「这残片有古怪」「这鸣声不寻常」）。\n"
    "   不得出现「结契」「锁钥」「宿主」「命轨」「渊源」等系统术语的定义性叙述，\n"
    "   不得让主角「看懂/解读/查询」任何系统信息。\n"
    "5. 保持终极悬念：读者在本章结束时只知道「残片与鸣声背后有某种超越常理的存在」，\n"
    "   不知道它是什么、如何运作、有何功能。\n"
)


class ChapterTextOptimizer:
    def __init__(self, novel_path: str, config_path: str = "config.json"):
        self.novel_path = Path(novel_path)
        self.analyzer = ChapterQualityAnalyzer(novel_path)
        self.config = self._load_config(config_path)
        self.llm = self._init_llm()

    def _load_config(self, config_path: str) -> dict:
        # Assuming config is in the project root or passed as full path
        # If running from library, we might need to find project root or use a config manager
        # For now, simplistic approach compatible with previous script
        if os.path.isabs(config_path):
            path = Path(config_path)
        else:
            # Try to find config relative to CWD first, then project root
            path = Path(config_path)
            if not path.exists():
                # Fallback: try 2 levels up from this file (assuming strict structure)
                path = Path(__file__).parent.parent / config_path

        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _init_llm(self):
        # Determine which config to use (defaulting to final_chapter_llm)
        llm_choice = self.config.get("choose_configs", {}).get("final_chapter_llm", "")
        if not llm_choice:
            # Fallback to first available
            llm_configs = self.config.get("llm_configs", {})
            if llm_configs:
                llm_choice = list(llm_configs.keys())[0]
            else:
                # raise ValueError("No LLM configs found")
                logging.warning("No LLM configs found, optimizer might fail.")
                return None

        llm_config = self.config["llm_configs"][llm_choice]
        logging.info(f"Optimizer using LLM: {llm_choice}")

        return create_llm_adapter(
            interface_format=llm_config.get("interface_format", "OpenAI"),
            base_url=llm_config.get("base_url", ""),
            model_name=llm_config.get("model_name", ""),
            api_key=llm_config.get("api_key", ""),
            temperature=0.7,  # Slightly creative but controlled
            max_tokens=llm_config.get("max_tokens", 4000),
            timeout=llm_config.get("timeout", 600),
        )

    def _get_chapter_path(self, chapter_num: int) -> Optional[Path]:
        # Scan chapters directory for the file
        chapters_dir = self.novel_path / "chapters"
        if not chapters_dir.exists():
            return None

        for file in chapters_dir.iterdir():
            if (
                file.name.startswith(f"chapter_{chapter_num}_")
                or file.name == f"chapter_{chapter_num}.txt"
            ):
                return file
        return None

    def _load_no_mechanism_lock(self, chapter_num: int) -> str:
        """Read this chapter blueprint and return a no-mechanism lock
        prompt block when the blueprint says so.

        Mirrors chapter.py / quality_loop_controller._load_no_mechanism_lock
        so the text optimizer carries the SAME hard constraint the draft
        and the quality loop enforce. Without this, when the analyzer
        scores "系统机制" as the weakest dimension, the optimizer would
        instruct the LLM to ADD system panels, directly violating the
        blueprint. Returns "" when the chapter allows mechanisms or when
        the blueprint cannot be read.
        """
        try:
            bp_path = self.novel_path / "chapter_blueprints" / f"chapter_{chapter_num}.txt"
            if not bp_path.exists():
                return ""
            with open(bp_path, "r", encoding="utf-8") as fh:
                bp_text = fh.read()
        except (OSError, UnicodeError):
            return ""

        mechanism_line = ""
        for _line in bp_text.splitlines():
            _s = _line.strip()
            if (
                _s.startswith("系统机制变化")
                or _s.startswith("系统机制")
                or _s.startswith("机制变化")
            ):
                mechanism_line = _s
                break
        _NO_NEW_MECHANISM_MARKERS = (
            "无新增机制", "无新机制", "不引入新",
            "无系统变化", "系统机制无变化", "本章不涉及系统",
        )
        # FIX-8/9: "前置伏笔章" — system exists but is NOT activated this
        # chapter; only physical anomalies hint at it. Distinct from a pure
        # "no mechanism" chapter, so it gets its own lock text below.
        _FORESHADOW_MECHANISM_MARKERS = (
            "不正式开启",
            "建立伏笔",
            "埋下伏笔",
            "不做任何说明",
            "前置概念",
        )
        _is_no_mechanism = mechanism_line and any(
            _m in mechanism_line for _m in _NO_NEW_MECHANISM_MARKERS
        )
        _is_foreshadow = mechanism_line and any(
            _m in mechanism_line for _m in _FORESHADOW_MECHANISM_MARKERS
        )
        if not _is_no_mechanism and not _is_foreshadow:
            return ""

        if _is_foreshadow:
            return FORESHADOW_LOCK_TEMPLATE.replace("__MECH_LINE__", mechanism_line)

        return (
            "\n\n【本章最高优先级硬约束·系统机制锁定（蓝图权威，零容忍）】\n"
            f"本章蓝图明确写明：「{mechanism_line}」。\n"
            "据此强制约束如下，任何一项违反都视为生成失败：\n"
            "1. 本章不得出现任何「系统面板」「系统提示」「系统警告」"
            "「系统升级」「经验值结算」「综合判定更新」「XX系统·XXX」"
            "「经验值+XX」「经验池：XX/XX」「升级阈值：XX」「等级：XX阶」"
            "等结构化/数值化/面板化文字块。\n"
            "2. 不得用「叮——」音效行、「检测到：」「弱点：」「战斗记录」"
            "等RPG数据行代替面板。\n"
            "3. 不得为主角以外的角色创造系统/面板/金手指/升级机制。\n"
            "4. 若原章节本无系统要素，请直接保持原状，不要强行添加。\n"
        )

    def optimize_content(
        self,
        content: str,
        chapter_num: int,
        target_score: float = 8.5,
        target_word_count: int = 3000,
    ) -> str:
        """
        Directly optimize content string without reading/writing files.
        Returns optimized content or original content if no optimization needed/failed.
        """
        logging.info(
            f"Optimizing content for Chapter {chapter_num}... (Target Words: {target_word_count})"
        )

        # 1. Analyze current state (Using analyze_content directly)
        original_scores = self.analyzer.analyze_content(
            content, target_word_count=target_word_count
        )
        overall_score = original_scores.get("综合评分", 0)
        logging.info(f"Current Overall Score: {overall_score:.2f}")

        if overall_score >= target_score:
            logging.info(
                f"Chapter {chapter_num} exceeds target score ({target_score}). No optimization needed."
            )
            return content

        try:
            # 2. Identify weakest link
            dimensions = {
                k: v
                for k, v in original_scores.items()
                if isinstance(v, (int, float))
                and k not in ["综合评分", "chapter_number", "字数", "题材综合分"]
            }

            if "题材维度" in original_scores:
                genre_scores = original_scores["题材维度"]
                if isinstance(genre_scores, dict):
                    for k, v in genre_scores.items():
                        if isinstance(v, (int, float)):
                            dimensions[f"题材_{k}"] = v

            if not dimensions:
                logging.warning("No valid dimensions found for optimization.")
                return content

            # P0-b: respect the blueprint's no-mechanism lock. When this
            # chapter forbids new mechanisms, the analyzer still scores
            # "系统机制" around 5.0 (baseline) for a system-free chapter,
            # which would make it the weakest dimension and trigger the
            # optimizer to ADD system panels. Drop it from the candidate
            # set so we never optimize toward an injected system.
            _no_mechanism_lock = self._load_no_mechanism_lock(chapter_num)
            if _no_mechanism_lock and "系统机制" in dimensions:
                logging.info(
                    "Chapter %d blueprint locks no-new-mechanism; "
                    "dropping 系统机制 from weakest-dim candidates.",
                    chapter_num,
                )
                dimensions.pop("系统机制", None)
                if not dimensions:
                    logging.warning("No valid dimensions left after lock filter.")
                    return content

            weakest_dim = min(dimensions, key=dimensions.get)
            weakest_score = dimensions[weakest_dim]
            logging.info(f"Weakest Dimension: {weakest_dim} ({weakest_score})")

        except Exception as e:
            logging.error(f"Error identifying weakest dimension: {e}")
            return content

        # 3. Construct Prompt
        prompt = self._construct_optimization_prompt(
            content, weakest_dim, original_scores, no_mechanism_lock=_no_mechanism_lock
        )

        # 4. Generate Optimized Content
        logging.info("Requesting optimization from LLM...")
        if not self.llm:
            logging.error("LLM not initialized.")
            return content

        try:
            optimized_content = self.llm.invoke(prompt)
        except Exception as e:
            logging.error(f"[TextOptimizer] LLM 调用超时或失败: {e}")
            return content

        if not optimized_content:
            logging.warning("LLM returned empty content. Optimization failed.")
            return content

        # Clean up markdown code blocks if any
        optimized_content = self._clean_llm_output(optimized_content)

        return optimized_content

    def optimize_chapter_file(self, chapter_num: int, target_score: float = 7.5):
        """
        Legacy method to optimize a file on disk.
        """
        chapter_path = self._get_chapter_path(chapter_num)
        if not chapter_path:
            logging.error(f"Chapter file not found for number {chapter_num}")
            return

        with open(chapter_path, "r", encoding="utf-8") as f:
            content = f.read()

        optimized_content = self.optimize_content(content, chapter_num, target_score)

        if optimized_content != content:
            # Save backup
            backup_path = chapter_path.with_suffix(".txt.bak")
            with open(backup_path, "w", encoding="utf-8") as f:
                f.write(content)
            logging.info(f"Original backed up to {backup_path.name}")

            # Save new content
            with open(chapter_path, "w", encoding="utf-8") as f:
                f.write(optimized_content)
            logging.info(f"Optimized content saved to {chapter_path.name}")

            # Re-evaluate
            new_scores = self.analyzer.analyze_chapter(chapter_num)
            logging.info(f"New Overall Score: {new_scores.get('综合评分', 0):.2f}")

    def _construct_optimization_prompt(
        self, content: str, dimension: str, all_scores: dict = None,
        no_mechanism_lock: str = "",
    ) -> str:
        base_instruction = f"""
你是一位专业的网文编辑和作家。你的任务是重写以下小说章节，专门提升其【{dimension}】维度的质量。

当前章节在【{dimension}】维度评分偏低，需要针对性优化。
"""
        # 中文版优化指令（针对爽文特点）
        specific_instructions = {
            "剧情连贯性": """【优化要点】
1. 检查场景过渡是否自然，补充"因此"、"于是"等因果连接词
2. 删除跳跃式叙述，确保读者不会"掉线"
3. 如有时间/空间跳跃，需加入过渡段落
4. 确保人物行动有明确动机""",
            "角色一致性": """【优化要点】
1. 强化主角的核心人设特征（如冷静、腹黑、热血等）
2. 增加主角的内心独白，展现其思考方式
3. 确保配角言行符合其身份设定
4. 避免"工具人"表现，给重要配角独立动机""",
            "写作质量": """【优化要点】
1. 用动词和名词承载力量，减少形容词堆砌；避免过度使用比喻（'像…'句式），每千字不超过2处
2. 变换句式长短，紧张时用短句，抒情时用长句
3. 增加感官描写：视觉、听觉、触觉、嗅觉
4. 删除口语化/网络用语，提升文学性""",
            "情感张力": """【优化要点】⭐核心维度
1. 增加冲突对抗感：正反双方拉扯
2. 用感官细节描绘紧张氛围（如"心跳如擂鼓"）
3. 关键时刻用短句加速节奏
4. 增加"爽点"密度：打脸、逆转、获得、震惊众人
5. 结尾设置钩子，吊读者胃口""",
            "架构遵循度": """【优化要点】
1. 确保本章事件符合总体剧情线
2. 检查是否遗漏了该章应有的关键情节点
3. 调整节奏与全书规划一致""",
            "设定遵循度": """【优化要点】
1. 补充修仙等级/功法名称等专有名词
2. 确保世界观规则前后一致
3. 增加设定细节的自然融入""",
            "系统机制": """【优化要点】
1. 将金手指/系统的反馈完全消融进体感、动作、心理活动，禁止独立成段或面板化表达
2. 不得新增「系统面板」「系统提示」「系统警告」「经验值结算」「综合判定更新」「XX系统·XXX」等结构化/数值化文字块，也不得以「叮——」音效行、「检测到：」「弱点：」「战斗记录」等RPG数据行代替
3. 不得为主角以外的角色创造系统/面板/金手指/升级机制；其他角色的判断必须表现为肉眼观察、经验积累或世界观内的修行
4. 若本章蓝图无系统设定，直接保持原状即可，不要强行加入任何系统要素""",
            "题材_爽点": """【优化要点】⭐爽感核心
1. 强化打脸场景：让看不起主角的人吃瘪
2. 强化获得场景：主角获得资源/能力时的震撼感
3. 强化逆转场景：从绝境到翻盘的反差
4. 增加"众人震惊"的反应描写""",
            "题材_期待感": """【优化要点】
1. 埋下伏笔，暗示后续发展
2. 结尾设置悬念或钩子
3. 制造信息差：读者知道主角不知道，或反过来""",
            "题材_代入感": """【优化要点】
1. 增加主角的即时感受描写
2. 用第一人称视角的感官体验
3. 让读者产生"这就是我"的感觉""",
            "题材_节奏": """【优化要点】
1. 战斗场景用短句，加快节奏
2. 情感场景适当放缓但不拖沓
3. 避免大段无聊的说明性文字""",
        }

        instruction = specific_instructions.get(
            dimension, "提升叙事质量，增加情感冲击力和阅读爽感。"
        )

        # Add improvement hints if available
        hints = all_scores.get("题材改进建议", []) if all_scores else []
        if hints:
            instruction += "\n\nAdditional Hints:\n" + "\n".join(f"- {h}" for h in hints)

        _lock_block = no_mechanism_lock or ""
        prompt = f"""
{base_instruction}

{instruction}
{_lock_block}
【重写规则】
1. 不要概括总结，必须重写完整章节正文
2. 保留原有剧情核心和事件，只提升表现力
3. 保持原有章节标题和序号
4. 只输出小说正文，不要任何前言后语、解释说明
5. 禁止使用Markdown符号（如**、##等）

【原章节内容】
{content}
"""
        return prompt

    def _clean_llm_output(self, text: str) -> str:
        # Remove ```markdown or ``` wrapper
        text = re.sub(r"^```\w*\n", "", text)
        text = re.sub(r"\n```$", "", text)
        return text.strip()


import os
