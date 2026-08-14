"""质量闭环策略配置与常量。

拆分自 `novel_generator/quality_loop_controller.py`（T3a，见
deliverables/software-company/debt-cleanup-architecture.md §1.3）。

本文件只做物理移动 — 不修改任何逻辑分支。所有原符号语义保持一致，
原 `quality_loop_controller.py` 通过 ``from .quality_loop.policy import *``
重新引入以保持对外 API 兼容。

本模块应当只依赖标准库与 ``dataclasses``；任何 LLM/项目内部依赖放到
对应的 llm_helpers/sanitizers/rewriters 子模块里。
"""

from __future__ import annotations

from dataclasses import dataclass

# ─────────────────────────────────────────────────────────────────────────────
# 基础配置常量（原文件行 280-322）
# ─────────────────────────────────────────────────────────────────────────────

# 默认质量阈值 (可配置)
DEFAULT_QUALITY_THRESHOLD = 8
MAX_ITERATIONS = 10

# Auto-compression config
MAX_WORD_COUNT_BEFORE_COMPRESS = 6000
TARGET_WORD_COUNT_AFTER_COMPRESS = 4000

# Auto-expansion config
MIN_WORD_COUNT_BEFORE_EXPAND = 3500
TARGET_WORD_COUNT_AFTER_EXPAND = 4000

LLM_LOG_PROMPT_CHAR_LIMIT = 20000
LLM_LOG_RESPONSE_CHAR_LIMIT = 5000

# Tolerance
WORD_COUNT_ADJUST_SCORE_TOLERANCE = 0.5

# Grading thresholds
SEVERE_THRESHOLD_OFFSET = 2.0

# Post-finalize tolerance
POST_FINALIZE_TOLERANCE = 0.5

# Stagnation detection（放宽限制，多尝试几次）
STAGNATION_THRESHOLD = 0.05  # 从0.1降到0.05，更敏感
STAGNATION_COUNT_LIMIT = 5  # 从3增加到5，多尝试
PARSE_FAILURE_STREAK_LIMIT = 3


# ─────────────────────────────────────────────────────────────────────────────
# Hard Gate 配置（原文件行 288-300）
# ─────────────────────────────────────────────────────────────────────────────

# 完整硬门控原因码集合（循环内检查与最终出口检查共用）
_ALL_HARD_GATE_REASONS = (
    "hard_gate_rule_conflict",
    "hard_gate_llm_consistency",
    "hard_gate_timeline_conflict",
    "hard_gate_character_resurrection",
    "hard_gate_chapter_continuity",
    "hard_gate_cultivation_jump",
    "hard_gate_word_count_severe_overrun",
    "hard_gate_word_count_severe_underrun",
    "hard_gate_romance_missing",
    "hard_gate_romance_gap",
)

# 兼容历史调用方（原文件未显式定义 ``HARD_GATE_REASON_KEYS``，但 architecture
# §1.5 的 shim 示例期望该名；用同义别名对外，避免破坏 import 兼容性。）
HARD_GATE_REASON_KEYS = _ALL_HARD_GATE_REASONS


# ─────────────────────────────────────────────────────────────────────────────
# 重写注入的提示模板（原文件行 10-32、106-112）
# ─────────────────────────────────────────────────────────────────────────────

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

# tic 禁令（精简版）：质量循环重写时注入，防重写引入句式 tic。
# ch13 实测：重写无禁令时引入 17 个『不是X是Y』。这比草稿禁令更聚焦，
# 只列重写最易复发的两类（不是X是Y 句式 + 瞳孔反应套话）。
TIC_BAN_BRIEF = (
    "【句式 tic 零容忍·重写专项】重写时极易复发两类 tic，必须主动规避：\n"
    "1. 『不是X，是Y』『不是X。是Y。』句式全章最多2次。这是 AI 生成最致命的破绽，"
    "   一旦成瘾就是复读机。改写思路：直接写肯定句（『他在算』而非『不是恐惧，是算计』），"
    "   或换用其他对照结构。\n"
    "2. 瞳孔收缩/瞳孔微缩/瞳仁反应：全章最多1次。改用其他生理反应（呼吸/心跳/后颈发紧/指尖顿住）。"
)


# ─────────────────────────────────────────────────────────────────────────────
# 质量策略 dataclass（原文件行 375-409）
# ─────────────────────────────────────────────────────────────────────────────


@dataclass
class QualityLoopPolicy:
    """质量闭环策略配置（支持由 llm_config['quality_policy'] 覆盖默认值）。"""

    default_quality_threshold: float = DEFAULT_QUALITY_THRESHOLD
    max_iterations: int = MAX_ITERATIONS
    min_word_count_before_expand: int = MIN_WORD_COUNT_BEFORE_EXPAND
    target_word_count_after_expand: int = TARGET_WORD_COUNT_AFTER_EXPAND
    min_architecture_score: float = 0.0
    min_plot_coherence_score: float = 0.0
    word_count_adjust_score_tolerance: float = WORD_COUNT_ADJUST_SCORE_TOLERANCE
    severe_threshold_offset: float = SEVERE_THRESHOLD_OFFSET
    stagnation_threshold: float = STAGNATION_THRESHOLD
    stagnation_count_limit: int = STAGNATION_COUNT_LIMIT
    enable_llm_consistency_check: bool = True
    consistency_hard_gate: bool = True
    enable_timeline_check: bool = True
    timeline_hard_gate: bool = True
    continuity_hard_gate: bool = True
    cultivation_hard_gate: bool = True
    resurrection_hard_gate: bool = True
    word_count_hard_gate: bool = True
    romance_hard_gate: bool = True
    critic_hard_gate: bool = True
    enable_compression: bool = False
    force_critic_logging_each_iteration: bool = False
    parse_failure_streak_limit: int = PARSE_FAILURE_STREAK_LIMIT
    critic_warning_floor: float = 6.0
    hard_reject_threshold: float = 5.0
    hard_reject_enabled: bool = True
    critic_floor_clamp_threshold: float = 4.0
    critic_floor_clamp_bonus: float = 0.5
    critic_all_reject_penalty: float = 2.0
    critic_stagnation_limit: int = 5


# ─────────────────────────────────────────────────────────────────────────────
# 正面质量标准（Elevation Standards）— 原文件行 766-790
# ─────────────────────────────────────────────────────────────────────────────

# 🆕 扣分规则文本（与评分器同步，让优化器知道评分器在检查什么）
# 🆕 正面质量标准（Elevation Standards - 取代扣分规则，告诉 LLM 什么是"好"）
POSITIVE_QUALITY_STANDARDS = """
【S级网文质量标准 - 请以此为目标进行升维】

1. ⚡ **极致张力 (Tension)**：
   - **两难困境**：主角必须面临"不做会死，做了会痛"的选择，拒绝轻松破局。
   - **信息差**：利用"读者知道但角色不知道"（或反之）制造期待感或焦虑感。
   - **节奏控制**：高潮段落使用短句（5-10字）加速，情感段落使用长句铺陈。

2. 🎨 **沉浸画面 (Immersion)**：
   - **通感描写**：不要只写看到的，要写听到的（耳膜震动）、闻到的（铁锈味）、触到的（静电刺痛）。
   - **动态运镜**：拒绝静态说明，使用"特写->全景->特写"的镜头切换语言。
   - **环境叙事**：环境必须映射角色的心境（如：心烦时听到的是噪音，恐惧时看到的是阴影）。

3. 🎭 **立体演绎 (Character)**：
   - **潜台词**：对话必须包含弦外之音。强者不说狠话但有压迫感，弱者不说废话但有求生欲。
   - **微表情**：在高冲突对话间隙，插入角色的无意识动作（手指痉挛、瞳孔收缩）。
   - **智商在线**：反派必须有逻辑闭环，主角必须靠洞察力而非蛮力破局。

4. 🕸️ **逻辑闭环 (Logic)**：
   - **草蛇灰线**：伏笔埋设要自然，回收要震撼。
   - **世界观咬合**：所用招式、物品必须符合该世界的底层规则（如五行、数据流）。
5. ☯️ **双轨叙事 (Dual-Track)**：
   - **严格分层**：主角内心可做理性分析，但**对外交流**及**旁白描写**必须使用本书术语（如三轨九术、天书残页、灵机/炁），禁用“系统/精神力/灵气”等通用词，严禁“出戏”。

"""


__all__ = [
    # 基础配置常量
    "DEFAULT_QUALITY_THRESHOLD",
    "MAX_ITERATIONS",
    "MAX_WORD_COUNT_BEFORE_COMPRESS",
    "TARGET_WORD_COUNT_AFTER_COMPRESS",
    "MIN_WORD_COUNT_BEFORE_EXPAND",
    "TARGET_WORD_COUNT_AFTER_EXPAND",
    "LLM_LOG_PROMPT_CHAR_LIMIT",
    "LLM_LOG_RESPONSE_CHAR_LIMIT",
    "WORD_COUNT_ADJUST_SCORE_TOLERANCE",
    "SEVERE_THRESHOLD_OFFSET",
    "POST_FINALIZE_TOLERANCE",
    "STAGNATION_THRESHOLD",
    "STAGNATION_COUNT_LIMIT",
    "PARSE_FAILURE_STREAK_LIMIT",
    # Hard Gate 配置
    "_ALL_HARD_GATE_REASONS",
    "HARD_GATE_REASON_KEYS",
    # 模板字符串
    "FORESHADOW_LOCK_TEMPLATE",
    "TIC_BAN_BRIEF",
    "POSITIVE_QUALITY_STANDARDS",
    # dataclass
    "QualityLoopPolicy",
]
