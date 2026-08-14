#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
单章闭环迭代控制器 (QualityLoopController)
实现 生成 -> 校验 -> 评分 -> 优化 的螺旋上升闭环
"""

import logging

# T3a: FORESHADOW_LOCK_TEMPLATE 已迁移到 novel_generator/quality_loop/policy.py
# 保留 re-import 以维持模块属性兼容（行内引用、test fixture 等）。
from novel_generator.quality_loop.policy import FORESHADOW_LOCK_TEMPLATE  # noqa: F401
import time
import os
import datetime
import random
import json
import re
from dataclasses import dataclass
from typing import Dict, Any, Optional, List, Set, Tuple

from chapter_quality_analyzer import (
    ChapterQualityAnalyzer,
    detect_prose_tics,
    PROSE_TIC_RULES,
    calculate_weighted_score,
    DIMENSION_WEIGHTS,
)
from llm_adapters import BaseLLMAdapter, create_llm_adapter
from utils import save_string_to_txt, resolve_architecture_file, read_file
from novel_generator.reference_pool_router import (
    parse_reference_pool,
    ReferenceHitLog,
)
from novel_generator.common import (
    clean_llm_output,
    set_llm_log_context,
    extract_revised_text_payload,
)
from novel_generator.wordcount_utils import count_chapter_words
from novel_generator.architecture_runtime_slice import (
    build_runtime_architecture_context,
    build_runtime_guardrail_brief,
    extract_volume_plot_view,
)

# 导入学习机制
try:
    from novel_generator.problem_learner import get_problem_learner

    PROBLEM_LEARNER_AVAILABLE = True
except ImportError:
    PROBLEM_LEARNER_AVAILABLE = False

# 🆕 导入毒舌读者 Agent
try:
    from novel_generator.critique_agent import PoisonousReaderAgent

    CRITIC_AGENT_AVAILABLE = True
except ImportError:
    CRITIC_AGENT_AVAILABLE = False

# 导入根目录的 Prompt 定义 (用于获取 S 级文笔范例)
import sys

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from prompt_definitions import (
        LITERARY_STYLE_GUIDE,
        SUBTEXT_GUIDE,
        TWO_TRACK_NARRATIVE_RULE,
        CULTURAL_DEPTH_GUIDE,
    )
    # Narrative purity constraint shared with the draft path so rewrites enforce
    # the same HUD/panel/tech-vocabulary bans (prevents re-introducing neologisms).
    from novel_generator.chapter import NARRATIVE_PURITY_INSTRUCTION
except ImportError:
    logging.warning("Failed to import prompt_definitions. Using default style guides.")
    NARRATIVE_PURITY_INSTRUCTION = ""
    LITERARY_STYLE_GUIDE = ""
    SUBTEXT_GUIDE = ""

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

# 导入一致性检查器
try:
    from novel_generator.consistency_checker import get_consistency_checker

    CONSISTENCY_CHECKER_AVAILABLE = True
except ImportError:
    CONSISTENCY_CHECKER_AVAILABLE = False

try:
    from novel_generator.consistency_review import (
        check_consistency as llm_check_consistency,
        has_obvious_conflict,
        extract_conflict_items,
        conflict_is_minor,
    )

    LLM_CONSISTENCY_REVIEW_AVAILABLE = True
except ImportError:
    LLM_CONSISTENCY_REVIEW_AVAILABLE = False

try:
    from novel_generator.timeline_manager import TimelineManager

    TIMELINE_MANAGER_AVAILABLE = True
except ImportError:
    TIMELINE_MANAGER_AVAILABLE = False

# 🆕 导入节奏指令验证
try:
    from novel_generator.pacing_agent import PacingAgent

    PACING_AGENT_AVAILABLE = True
except ImportError:
    PACING_AGENT_AVAILABLE = False

# 🆕 导入角色声音追踪器
try:
    from novel_generator.character_voice_tracker import CharacterVoiceTracker

    VOICE_TRACKER_AVAILABLE = True
except ImportError:
    VOICE_TRACKER_AVAILABLE = False

# 🆕 导入悬念追踪器
try:
    from novel_generator.hook_tracker import HookTracker

    HOOK_TRACKER_AVAILABLE = True
except ImportError:
    HOOK_TRACKER_AVAILABLE = False

# 🆕 导入信息密度检测器
try:
    from novel_generator.density_checker import DensityChecker

    DENSITY_CHECKER_AVAILABLE = True
except ImportError:
    DENSITY_CHECKER_AVAILABLE = False

# 🆕 导入敏感内容过滤器
try:
    from novel_generator.content_safety import ContentSafetyFilter

    SAFETY_FILTER_AVAILABLE = True
except ImportError:
    SAFETY_FILTER_AVAILABLE = False

# 🆕 导入叙事模式检测器
try:
    from novel_generator.pattern_detector import NarrativePatternDetector

    PATTERN_DETECTOR_AVAILABLE = True
except ImportError:
    PATTERN_DETECTOR_AVAILABLE = False

# 🆕 导入叙事线程追踪器
try:
    from novel_generator.narrative_threads import NarrativeThreadTracker

    THREAD_TRACKER_AVAILABLE = True
except ImportError:
    THREAD_TRACKER_AVAILABLE = False

# 🆕 导入角色生命周期验证器（亡者复活硬阻断）
try:
    from novel_generator.validators.character_lifecycle_validator import (
        CharacterLifecycleValidator,
    )

    CHARACTER_LIFECYCLE_AVAILABLE = True
except ImportError:
    CHARACTER_LIFECYCLE_AVAILABLE = False

# 🆕 导入章节连续性验证器（跨章重复硬阻断）
try:
    from novel_generator.validators.chapter_continuity_validator import (
        ChapterContinuityValidator,
    )

    CHAPTER_CONTINUITY_AVAILABLE = True
except ImportError:
    CHAPTER_CONTINUITY_AVAILABLE = False

# 🆕 导入修炼境界守卫（境界跳跃硬阻断）
try:
    from novel_generator.validators.cultivation_state_guard import (
        CultivationStateGuard,
    )

    CULTIVATION_GUARD_AVAILABLE = True
except ImportError:
    CULTIVATION_GUARD_AVAILABLE = False

# FIX-92: quotation mark normalization — shared with finalization
try:
    from novel_generator.finalization import _normalize_quotation_marks as _normalize_quotes
except ImportError:
    def _normalize_quotes(text):
        return text

# 导入叙事纯净度验证器（旁白数据流检测）
try:
    from novel_generator.validators.narrative_purity_validator import (
        validate_narrative_purity,
    )

    NARRATIVE_PURITY_AVAILABLE = True
except ImportError:
    NARRATIVE_PURITY_AVAILABLE = False

# 导入语义去重验证器（跨章节换皮重写检测）
try:
    from novel_generator.validators.semantic_dedup_validator import (
        check_semantic_duplication as check_semantic_dedup,
    )

    SEMANTIC_DEDUP_AVAILABLE = True
except ImportError:
    SEMANTIC_DEDUP_AVAILABLE = False

# 导入多角色评审 Agent
try:
    from novel_generator.multi_critic_agents import run_multi_critic_review

    MULTI_CRITIC_AVAILABLE = True
except ImportError:
    MULTI_CRITIC_AVAILABLE = False

# 🆕 导入角色唯一性验证器（重复角色警告）
try:
    from novel_generator.validators.character_uniqueness_validator import (
        CharacterUniquenessValidator,
    )

    CHARACTER_UNIQUENESS_AVAILABLE = True
except ImportError:
    CHARACTER_UNIQUENESS_AVAILABLE = False

# 🆕 导入生成统计监控器
try:
    from novel_generator.generation_stats import GenerationStatsMonitor

    STATS_MONITOR_AVAILABLE = True
except ImportError:
    STATS_MONITOR_AVAILABLE = False

# 默认质量阈值 (可配置)
DEFAULT_QUALITY_THRESHOLD = 8
MAX_ITERATIONS = 10

# Auto-compression config
MAX_WORD_COUNT_BEFORE_COMPRESS = 6000
TARGET_WORD_COUNT_AFTER_COMPRESS = 4000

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



def _find_tic_passages(content: str, max_passages: int = 8) -> list:
    """Find passages containing prose tics, return (passage, tic_name) pairs.

    Locates tics via full-text regex match (not per-sentence split), because
    many tics are CROSS-SENTENCE (e.g. "不是X。是Y。" — the author heavily uses
    the period-separated form, which sentence-splitting would break in two).
    For each match, expand to the surrounding clause bounded by paragraph
    breaks / strong punctuation so GLM sees enough context to rewrite cleanly.
    """
    import re

    # clause boundaries: paragraph breaks (double newline) or sentence enders.
    # We keep weak boundaries (。！？) so a cross-sentence tic stays in one
    # passage, but never cross a paragraph break.
    para_seps = re.split(r"(\n\s*\n)", content)

    passages = []
    seen_keys = set()
    for name, pattern, cap, _per, _max in PROSE_TIC_RULES:
        for para in para_seps:
            hits = re.findall(pattern, para)
            if not hits:
                continue
            # extract the local clause around the first hit in this paragraph:
            # from the tic anchor back to the previous sentence start.
            for m in re.finditer(pattern, para):
                anchor = m.start()
                # back up to the previous 。！？ or start of paragraph
                back = para.rfind("。", 0, anchor)
                back2 = para.rfind("！", 0, anchor)
                back3 = para.rfind("？", 0, anchor)
                start = max(back, back2, back3, 0)
                if start > 0:
                    start += 1
                # forward to next 。！？ or end
                fwd = len(para)
                for ch_end in ("。", "！", "？"):
                    p = para.find(ch_end, m.end())
                    if p != -1:
                        fwd = min(fwd, p + 1)
                clause = para[start:fwd].strip()
                if len(clause) < 4:
                    continue
                key = clause[:40]
                if key not in seen_keys and len(passages) < max_passages:
                    seen_keys.add(key)
                    passages.append((clause, name))
    return passages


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


def _safe_cast(raw: Any, caster, default):
    try:
        return caster(raw)
    except (TypeError, ValueError):
        return default


# FIX-56: common LLM crutch descriptors in Chinese web-novel prose.
# These are quantifier/simile crutches that LLMs overuse, producing
# monotonous "一道/一瞬/一丝" rhythm. Density-based detection catches them
# at realistic frequencies (6-16x per chapter) that the bigram threshold
# (which targets character-name repetition) misses.
_CRUTCH_WORDS = (
    "一道", "一瞬", "一丝", "一缕", "一抹",
    "如同", "宛如", "仿佛", "恍若", "犹如",
    "骤然", "陡然", "蓦然", "猛然",
    "嘴角", "弧度", "眸光", "眸子",
)


def detect_crutch_words(content: str) -> dict[str, int]:
    """Detect overused LLM crutch descriptors by per-1k-char density.

    Returns a dict of {word: count} for words exceeding the density floor
    (default: >=6 occurrences AND >=0.5 per 1000 CJK chars).
    """
    import re as _re

    cn_chars = len(_re.findall(r"[\u4e00-\u9fff]", content))
    if cn_chars < 500:
        return {}

    density_floor = 0.5  # per 1000 chars
    min_count = 6
    threshold = max(min_count, int(cn_chars / 1000 * density_floor))

    result: dict[str, int] = {}
    for word in _CRUTCH_WORDS:
        count = content.count(word)
        if count >= threshold:
            result[word] = count
    return result


# FIX-59: modern vocabulary that breaks immersion in classical/cultivation novels.
# The NARRATIVE_PURITY_INSTRUCTION covers programming/HUD/cyberpunk terms, but
# the critic consistently flags science/sports/tactical vocabulary across ALL
# chapters. This list is curated from actual critic feedback.
_MODERN_VOCAB_WORDS = (
    # Sports/fitness
    "核心爆发力", "核心力量", "爆发力", "肌肉记忆",
    # Science compounds (multi-word, high-signal)
    "附着机制", "排列密码", "感知精度", "灵韵总量",
    "检测精度", "感应等级",
    # FIX-85: 活跃度/置信度 moved to _MODERN_VOCAB_WARN (cultivation-ambiguous).
    # Time (modern)
    "几分钟", "数分钟",
    # Military/tactical
    "绝对背风",
    # HUD/cyberpunk system-interface vocabulary.
    # FIX-85: 共振源/应答模式/持续回响模式 moved to _MODERN_VOCAB_WARN
    # (cultivation-ambiguous: 残石脉冲·应答模式, 共振源活跃度 are legitimate).
    # FIX-94b: '目标方位'/'距您约' removed — classical-vocabulary terms used in
    # diegetic system panels (丈/息/阶 units), not game-UI vocabulary.
    # FIX-96b: genuinely modern game-UI vocabulary (consistent with the purity
    # validator _BANNED_PATTERNS). Always-flagged: no legitimate classical use.
    "进度条", "加载中", "正在加载", "数据流", "检测到", "系统启动", "百分比",
    # FIX-G: sci/tech compounds that break classical immersion. Curated
    # from real chapter content (wxhyj ch9 critic loop stuck at 4.0-5.5).
    "物理现象", "信息屏障", "逻辑链", "排列密码",
    "微观粗糙度", "化学残留", "光学特征", "骨骼密度",
    "地质勘录", "空间轴", "时间轴", "附着机制", "频率递增",
    # Round-13: medical/corporate terms flagged by DeepSeek-era critic.
    "基础代谢", "生理自检", "清零",
    "炎症",
    # Round-16: label-style psychology/medical terms.
    "肾上腺素", "多巴胺", "内啡肽", "应激反应",
    "生理反应", "恐惧过度", "条件反射",
    # Round-17: modern financial/gambling vocab leaking into classical
    # prose (evidenced in synergy ch95 draft). 136.4 category.
    "收账", "抵押品", "抵押清偿",

)

# Single-char modern terms (higher false-positive risk, use as warning only)
_MODERN_VOCAB_WARN = (
    "共振", "脉冲", "波形", "频率", "信号",
    "概率", "变量", "参数", "效率",
    "节点", "版本", "迭代", "拓扑",
    # FIX-85: moved from always-flag; cultivation-ambiguous, warn only at 3+.
    "活跃度", "置信度", "共振源", "应答模式", "持续回响模式",
)


def detect_modern_vocabulary(content: str) -> dict[str, int]:
    """Detect modern vocabulary that breaks immersion in classical novels.

    Returns a dict of {word: count} for words found in the content.
    Multi-word compounds are always flagged; single-word terms are only
    flagged if they appear 3+ times to reduce false positives.
    """
    result: dict[str, int] = {}

    # Multi-word compounds: always flag (high signal)
    for word in _MODERN_VOCAB_WORDS:
        count = content.count(word)
        if count > 0:
            result[word] = count

    # Single-word terms: flag if 3+ occurrences (reduce false positives)
    for word in _MODERN_VOCAB_WARN:
        count = content.count(word)
        if count >= 3:
            result[word] = count

    return result


# FIX-G: deterministic replacement map for context-unambiguous modern/scientific
# vocabulary. Unlike the LLM-driven rewrite, this always succeeds. Only terms
# with a single safe classical rewrite are included here; ambiguous words
# (系统/结构/底层) stay LLM-only because they can be legitimate in context.
_MODERN_VOCAB_REPLACEMENTS = {
    "物理现象": "天地异象",
    "信息屏障": "障眼法",
    "逻辑链": "因果脉络",
    "信号": "异动",
    "变量": "变数",
    "参数": "关窍",
    "概率": "机缘",
    "数据": "卷宗",
    "阈值": "临界",
    "收敛": "归于内息",
    "模型": "推演之象",
    "网络": "脉络",
    "算法": "推演之法",
    "模块": "构件",
    "维度": "层面",
    "映射": "映照",
    "向量": "气机",
    "标量": "常数",
    "耦合": "相缠",
    "解耦": "剥离",
    "冗余": "赘余",
    # FIX-G-extend: terms the critic explicitly flagged across 24 chapters.
    "地质": "地脉",
    "软组织": "筋肉",
    "骨骼密度": "筋骨强度",
    "微观粗糙度": "纹理粗细",
    "化学残留": "气息残留",
    "光学特征": "表象特征",
    "声波": "音波",
    "空间轴": "方位线",
    "时间轴": "时序线",
    "成功率": "把握",
    "频率递增": "律动渐强",
    "来源判定": "来历研判",
    "断层网络": "断裂脉络",
    # FIX-G-extend2: detection-list terms that had no replacement (left the
    # loop unable to deterministically fix what it detected).
    "核心力量": "丹田底气",
    "核心爆发力": "丹田爆发",
    "几分钟": "几息",
    "数分钟": "十几息",
    "绝对背风": "死绝下风",
    "感应等级": "感应层次",
    "感知精度": "感知敏锐",
    "灵韵总量": "灵韵厚薄",
    "附着机制": "附着之理",
    "排列密码": "排列暗纹",
    "肌肉记忆": "身体本能",
    "检测精度": "感应精微",
    "版本": "卷本",
    # Round-13: medical/corporate terms flagged by DeepSeek-era critic.
    "基础代谢": "内息底子",
    "生理自检": "内视自察",
    "清零": "化为乌有",
    # Round-14: medical terms.
    "炎症": "化脓之势",
    # Round-16: label-style psychology/medical terms.
    "肾上腺素": "浑身血气",
    "多巴胺": "快意",
    "内啡肽": "余韵",
    "应激反应": "本能应激",
    "生理反应": "身躯本能",
    "恐惧过度": "惧意弥漫",
    "条件反射": "本能",
    # Round-17: modern financial/gambling vocab -> classical rewrites.
    "收账": "索债",
    "抵押品": "抵当之物",
    "抵押清偿": "抵当偿清",

}


def clean_modern_vocabulary(content: str) -> tuple[str, dict[str, int]]:
    """Deterministically replace modern/scientific vocabulary with classical
    equivalents. Returns (cleaned_content, {word: count_replaced}).

    Only context-unambiguous terms are replaced; words like 系统/结构 that may
    be legitimate in context are left to the LLM rewrite path.
    """
    cleaned = content
    replaced: dict[str, int] = {}
    for old, new in _MODERN_VOCAB_REPLACEMENTS.items():
        cnt = cleaned.count(old)
        if cnt:
            cleaned = cleaned.replace(old, new)
            replaced[old] = cnt
    return cleaned, replaced

# FIX-H: intensifier over-repetition cap. The critic (wxhyj ch3/ch8) rejected
# chapters at 4.0 because "死死" appeared 31x and "彻底" 18x, and the rewrite
# loop RE-PRODUCED them every iteration despite the critic demanding dedup.
# Unlike _MODERN_VOCAB_REPLACEMENTS (word-choice fix), this caps *frequency*:
# keep the first N occurrences, rotate the excess through context-neutral
# synonyms so no single intensifier dominates. Curated from real critic feedback.
_INTENSIFIER_SYNONYMS: dict[str, tuple[str, ...]] = {
    "死死": ("紧紧", "牢牢", "死命", "用尽全身力气"),
    "彻底": ("尽数", "完全", "通通", "一干二净"),
    "极其": ("异常", "极为", "十分", "格外"),
    "完全": ("尽数", "统统", "已然", "全然"),
    "猛地": ("陡然", "骤然", "忽地", "霍然"),
    "忽然": ("陡然", "蓦地", "冷不丁", "倏地"),
    "死命": ("拼命", "狠命", "竭力", "倾尽全力"),
    "牢牢": ("紧紧", "死死", "稳固", "扎实"),
}


def cap_intensifier_frequency(
    content: str, max_per_3000: int = 2
) -> tuple[str, dict[str, int]]:
    """Cap the frequency of overused intensifiers by rotating excess
    occurrences through synonyms. Returns (content, {word: capped_count}).

    Threshold scales with chapter length: max_per_3000 occurrences per 3000 CJK
    chars, minimum 2 (so short chapters keep some flavor). Only the EXCESS
    occurrences beyond the cap are replaced; the first N stay untouched.
    """
    import re as _re

    cn_chars = len(_re.findall(r"[一-鿿]", content))
    if cn_chars < 500:
        return content, {}

    cap = max(max_per_3000, int(cn_chars / 3000 * max_per_3000))

    cleaned = content
    capped: dict[str, int] = {}
    for word, synonyms in _INTENSIFIER_SYNONYMS.items():
        positions = []
        start = 0
        while True:
            pos = cleaned.find(word, start)
            if pos == -1:
                break
            positions.append(pos)
            start = pos + len(word)
        if len(positions) <= cap:
            continue
        # Replace only the excess occurrences (keep the first `cap`).
        # Walk in reverse so indices stay valid.
        excess = positions[cap:]
        n_syn = len(synonyms)
        for i, pos in enumerate(reversed(excess)):
            replacement = synonyms[i % n_syn]
            cleaned = cleaned[:pos] + replacement + cleaned[pos + len(word):]
        capped[word] = len(excess)

    return cleaned, capped



def _safe_bool(raw: Any, default: bool = False) -> bool:
    if isinstance(raw, bool):
        return raw
    if isinstance(raw, (int, float)):
        return raw != 0
    if isinstance(raw, str):
        normalized = raw.strip().lower()
        if normalized in {"1", "true", "yes", "y", "on", "enabled", "t"}:
            return True
        if normalized in {"0", "false", "no", "n", "off", "disabled", "f", ""}:
            return False
    return default


def _normalize_score_floor(raw: Any, default: float = 0.0) -> float:
    score = _safe_cast(raw, float, default)
    return max(0.0, min(10.0, score))


def _normalize_quality_loop_inputs(
    threshold: Any,
    min_word_count: Any,
    target_word_count: Any,
    policy: QualityLoopPolicy,
) -> tuple[float, int, int]:
    normalized_threshold = _safe_cast(threshold, float, policy.default_quality_threshold)
    if normalized_threshold <= 0:
        normalized_threshold = policy.default_quality_threshold
    if normalized_threshold > 10.0:
        normalized_threshold = 10.0

    normalized_min = _safe_cast(min_word_count, int, policy.min_word_count_before_expand)
    if normalized_min <= 0:
        normalized_min = policy.min_word_count_before_expand

    normalized_target = _safe_cast(target_word_count, int, policy.target_word_count_after_expand)
    if normalized_target <= 0:
        normalized_target = policy.target_word_count_after_expand
    if normalized_target < normalized_min:
        normalized_target = normalized_min

    return normalized_threshold, normalized_min, normalized_target


def _normalize_initial_content(initial_content: Any) -> str:
    return str(initial_content or "").strip()


_PRIMARY_SCORE_DIMENSIONS = (
    "剧情连贯性",
    "角色一致性",
    "写作质量",
    "架构遵循度",
    "设定遵循度",
    "情感张力",
    "系统机制",
)


def _resolve_overall_score(scores: Dict[str, Any]) -> float:
    """从评分维度计算综合分，与 best-of-N 选用同一套加权口径。

    早期实现优先读取 LLM 返回的"综合评分"（整体印象），但该字段与同一次
    调用里 LLM 自己给各维度的分数内部不一致（实证 ch13/ch20：各维度 8+
    但综合评分 6.0），导致质量环把天花板级草稿误标为 6.0、触发无谓的整
    章重写、并在 final-floor 校验处被阻断。改为以加权维度分为主（稳定、
    与 best-of-N 口径一致、反映真实的逐维度判断），仅在维度缺失时回退
    到整体印象。calculate_weighted_score 的灾难熔断（关键维度 < 4.5 钉
    到 5.0）对质量环的放行判定是恰当的：关键一致性维度崩坏本就不该放行。
    """
    # 主：加权维度分（与 best-of-N 同口径，含灾难熔断）
    if any(dim in scores for dim in DIMENSION_WEIGHTS):
        return calculate_weighted_score(scores)
    # 回退：整体印象（维度全缺失时，例如启发式回退评分）
    score = _safe_cast(scores.get("综合评分"), float, float("nan"))
    if isinstance(score, float) and score == score:
        return max(0.0, min(10.0, score))
    return 0.0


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


class QualityLoopController:
    # Optional dedicated adapter for full-chapter prose rewrites
    # (DeepSeek). When None, _invoke_with_boost falls back to the main
    # llm_adapter. Class-level default so controllers built without
    # __init__ (e.g. unit-test helpers) still expose the attribute.
    rewrite_adapter = None
    def __init__(
        self,
        novel_path: str,
        llm_config: Dict[str, Any],
        critic_llm_config: Optional[Dict[str, Any]] = None,
        polish_llm_config: Optional[Dict[str, Any]] = None,
        rewrite_llm_config: Optional[Dict[str, Any]] = None,
    ):
        self.novel_path = novel_path
        # 传入LLM配置以启用语义评分
        self.analyzer = ChapterQualityAnalyzer(novel_path, llm_config=llm_config)
        self.llm_config = llm_config
        self.llm_adapter = self._create_llm_adapter(llm_config)
        self.policy = self._load_policy(llm_config)
        self.architecture_context_max_chars = min(
            120000,
            max(
                4000,
                _safe_cast(llm_config.get("architecture_context_max_chars"), int, 16000),
            ),
        )
        self.architecture_context_ignore_budget = _safe_bool(
            llm_config.get("architecture_context_ignore_budget"),
            default=True,
        )

        # 初始化学习机制
        self.problem_learner = None
        if PROBLEM_LEARNER_AVAILABLE:
            try:
                self.problem_learner = get_problem_learner(novel_path)
            except (RuntimeError, ValueError, TypeError, OSError) as e:
                logging.warning(f"学习机制初始化失败: {e}")

        # 初始化一致性检查器
        self.consistency_checker = None
        if CONSISTENCY_CHECKER_AVAILABLE:
            try:
                self.consistency_checker = get_consistency_checker(novel_path)
            except (RuntimeError, ValueError, TypeError, OSError) as e:
                logging.warning(f"一致性检查器初始化失败: {e}")

        self.enable_llm_consistency_check = bool(self.policy.enable_llm_consistency_check)
        self.consistency_hard_gate = bool(self.policy.consistency_hard_gate)
        self.enable_timeline_check = bool(self.policy.enable_timeline_check)
        self.timeline_hard_gate = bool(self.policy.timeline_hard_gate)
        self.continuity_hard_gate = bool(self.policy.continuity_hard_gate)
        self.cultivation_hard_gate = bool(self.policy.cultivation_hard_gate)
        self.word_count_hard_gate = bool(self.policy.word_count_hard_gate)
        self.romance_hard_gate = bool(self.policy.romance_hard_gate)
        self.critic_hard_gate = bool(getattr(self.policy, "critic_hard_gate", True))
        raw_review_config = llm_config.get("consistency_review_config", {})
        if not isinstance(raw_review_config, dict):
            raw_review_config = {}
        self.consistency_review_config = {
            "api_key": raw_review_config.get("api_key", llm_config.get("api_key", "")),
            "base_url": raw_review_config.get("base_url", llm_config.get("base_url", "")),
            "model_name": raw_review_config.get("model_name", llm_config.get("model_name", "")),
            "interface_format": raw_review_config.get(
                "interface_format", llm_config.get("interface_format", "openai")
            ),
            "temperature": raw_review_config.get("temperature", 0.2),
            "max_tokens": raw_review_config.get("max_tokens", llm_config.get("max_tokens", 4096)),
            "timeout": raw_review_config.get("timeout", llm_config.get("timeout", 600)),
        }

        self.timeline_manager = None
        if TIMELINE_MANAGER_AVAILABLE:
            try:
                self.timeline_manager = TimelineManager(novel_path)
            except (RuntimeError, ValueError, TypeError, OSError) as e:
                logging.warning(f"时间线管理器初始化失败: {e}")

        # 记录迭代日志
        self.iteration_logs = []
        self._current_chapter = 0
        self._current_iteration = 0
        self._current_attempt_label = "main_loop"

        # 🆕 LLM对话记录文件夹
        self.llm_log_dir = os.path.join(novel_path, "llm_logs")
        os.makedirs(self.llm_log_dir, exist_ok=True)
        self._canonical_system_term = self._load_canonical_system_term()

        # 🆕 初始化毒舌读者 Agent
        self.critic_agent = None
        if CRITIC_AGENT_AVAILABLE:
            try:
                # 优先使用独立的毒舌LLM配置，如果没有则使用主配置
                agent_config = critic_llm_config if critic_llm_config else llm_config
                self.critic_agent = PoisonousReaderAgent(agent_config)
                logging.info(
                    f"Critic Agent initialized with config: {agent_config.get('model_name', 'Unknown')}"
                )
            except (RuntimeError, ValueError, TypeError, OSError) as e:
                logging.warning(f"毒舌读者初始化失败: {e}")

        # 🆕 Fix 1.4: 已尝试优化的维度列表（回退后差异化策略）
        self._tried_dimensions: List[str] = []
        self._retry_temperature_boost = 0.0
        # FIX-SURG: surgical-rewrite convergence state.
        # _preserved_strengths tracks dims already >= 7.5 so the next
        # rewrite does not regress them; _persistent_fixes tracks dims
        # still < 7.5 so the rewrite keeps targeting them. Both reset
        # per chapter in execute_quality_loop.
        self._preserved_strengths: List[str] = []
        self._persistent_fixes: List[str] = []
        # FIX-95: trigger_reasons of the iteration that produced the
        # current best_content. The post-loop gate must use THESE,
        # not the last (possibly regressed/discarded) iteration's.
        self._best_trigger_reasons: Optional[List[str]] = None
        # FIX-NOM: per-chapter no-mechanism lock text. Empty string
        # means the chapter allows mechanisms. Populated in
        # execute_quality_loop by reading the chapter blueprint.
        self._current_no_mechanism_lock: str = ""

        self.polish_adapter = None
        if polish_llm_config:
            try:
                self.polish_adapter = self._create_llm_adapter(polish_llm_config)
                logging.info(
                    f"Polish adapter initialized: {polish_llm_config.get('model_name', 'Unknown')}"
                )
            except Exception as e:
                logging.warning(f"润色模型初始化失败，降级使用主adapter: {e}")

        # 🆕 初始化角色声音追踪器
        # Dedicated long-prose rewrite adapter. GLM's coding endpoint
        # truncates full-chapter rewrites, silently breaking the quality
        # loop. Route all full-chapter prose regeneration (rewrite /
        # prose_rewrite / targeted_optimize / polish / expand) to a model
        # that reliably returns long output (DeepSeek). Scoring, diagnosis
        # and compression stay on the main adapter (cross-model review,
        # short output where GLM is reliable).
        self.rewrite_adapter = None
        if rewrite_llm_config:
            try:
                self.rewrite_adapter = self._create_llm_adapter(rewrite_llm_config)
                logging.info(
                    "Rewrite adapter initialized: %s",
                    rewrite_llm_config.get("model_name", "Unknown"),
                )
            except Exception as e:
                logging.warning("重写模型初始化失败，降级使用主adapter: %s", e)

        self.voice_tracker = None
        if VOICE_TRACKER_AVAILABLE:
            try:
                self.voice_tracker = CharacterVoiceTracker(novel_path)
                logging.info("🎙️ 角色声音追踪器已就位")
            except Exception as e:
                logging.warning(f"角色声音追踪器初始化失败: {e}")

        # 🆕 初始化悬念追踪器
        self.hook_tracker = None
        if HOOK_TRACKER_AVAILABLE:
            try:
                self.hook_tracker = HookTracker(novel_path)
                logging.info("🎣 悬念追踪器已就位")
            except Exception as e:
                logging.warning(f"悬念追踪器初始化失败: {e}")

        # 🆕 初始化角色生命周期验证器
        self.character_lifecycle_validator = None
        if CHARACTER_LIFECYCLE_AVAILABLE:
            try:
                self.character_lifecycle_validator = CharacterLifecycleValidator(novel_path)
                logging.info("💀 角色生命周期验证器已就位")
            except Exception as e:
                logging.warning(f"角色生命周期验证器初始化失败: {e}")

        # 🆕 初始化章节连续性验证器
        self.chapter_continuity_validator = None
        if CHAPTER_CONTINUITY_AVAILABLE:
            try:
                self.chapter_continuity_validator = ChapterContinuityValidator(novel_path)
                logging.info("🔗 章节连续性验证器已就位")
            except Exception as e:
                logging.warning(f"章节连续性验证器初始化失败: {e}")

        # 🆕 初始化修炼境界守卫
        self.cultivation_state_guard = None
        if CULTIVATION_GUARD_AVAILABLE:
            try:
                self.cultivation_state_guard = CultivationStateGuard(novel_path)
                logging.info("⚔️ 修炼境界守卫已就位")
            except Exception as e:
                logging.warning(f"修炼境界守卫初始化失败: {e}")

        # 🆕 初始化角色唯一性验证器
        self.character_uniqueness_validator = None
        if CHARACTER_UNIQUENESS_AVAILABLE:
            try:
                self.character_uniqueness_validator = CharacterUniquenessValidator(novel_path)
                logging.info("👤 角色唯一性验证器已就位")
            except Exception as e:
                logging.warning(f"角色唯一性验证器初始化失败: {e}")

        # 🆕 初始化信息密度检测器
        self.density_checker = None
        if DENSITY_CHECKER_AVAILABLE:
            try:
                self.density_checker = DensityChecker()
                logging.info("📊 信息密度检测器已就位")
            except Exception as e:
                logging.warning(f"信息密度检测器初始化失败: {e}")

        # 🆕 初始化敏感内容过滤器
        self.safety_filter = None
        if SAFETY_FILTER_AVAILABLE:
            try:
                self.safety_filter = ContentSafetyFilter()
                logging.info("🛡️ 敏感内容过滤器已就位")
            except Exception as e:
                logging.warning(f"敏感内容过滤器初始化失败: {e}")

        # 🆕 初始化叙事模式检测器
        self.pattern_detector = None
        if PATTERN_DETECTOR_AVAILABLE:
            try:
                self.pattern_detector = NarrativePatternDetector(novel_path)
                logging.info("🔄 叙事模式检测器已就位")
            except Exception as e:
                logging.warning(f"叙事模式检测器初始化失败: {e}")

        # 🆕 初始化叙事线程追踪器
        self.thread_tracker = None
        if THREAD_TRACKER_AVAILABLE:
            try:
                self.thread_tracker = NarrativeThreadTracker(novel_path)
                logging.info("🧵 叙事线程追踪器已就位")
            except Exception as e:
                logging.warning(f"叙事线程追踪器初始化失败: {e}")

        # 🆕 初始化生成统计监控器
        self.stats_monitor = None
        if STATS_MONITOR_AVAILABLE:
            try:
                self.stats_monitor = GenerationStatsMonitor(novel_path)
                logging.info("📈 生成统计监控器已就位")
            except Exception as e:
                logging.warning(f"生成统计监控器初始化失败: {e}")

    def _log_llm_conversation(
        self,
        chapter_num: int,
        iteration: int,
        stage: str,
        prompt: str,
        response: str,
        attempt_label: Optional[str] = None,
    ):
        """记录LLM对话到文件"""
        try:
            chapter_log_dir = os.path.join(self.llm_log_dir, f"chapter_{chapter_num}")
            os.makedirs(chapter_log_dir, exist_ok=True)

            timestamp = datetime.datetime.now().strftime("%H%M%S")
            display_attempt = (
                str(
                    attempt_label
                    or getattr(self, "_current_attempt_label", "main_loop")
                    or "main_loop"
                ).strip()
                or "main_loop"
            )
            filename_attempt = (
                re.sub(r"[^\w\u4e00-\u9fff-]+", "-", display_attempt).strip("-") or "main_loop"
            )
            log_file = os.path.join(
                chapter_log_dir,
                f"iter{iteration}_{stage}_attempt_{filename_attempt}_{timestamp}.md",
            )

            with open(log_file, "w", encoding="utf-8") as f:
                f.write(
                    f"# Chapter {chapter_num} - Attempt {display_attempt} - Iteration {iteration} - {stage}\n\n"
                )
                f.write(f"**Time**: {datetime.datetime.now().isoformat()}\n\n")
                f.write(f"**Attempt**: {display_attempt}\n\n")
                f.write("## Prompt\n\n```\n")
                f.write(
                    prompt[:LLM_LOG_PROMPT_CHAR_LIMIT]
                    + ("..." if len(prompt) > LLM_LOG_PROMPT_CHAR_LIMIT else "")
                )
                f.write("\n```\n\n")
                f.write("## Response\n\n```\n")
                f.write(
                    response[:LLM_LOG_RESPONSE_CHAR_LIMIT]
                    + ("..." if len(response) > LLM_LOG_RESPONSE_CHAR_LIMIT else "")
                )
                f.write("\n```\n")
        except Exception as e:
            logging.warning(f"记录LLM对话失败: {e}")

    def _create_llm_adapter(self, config: Dict) -> BaseLLMAdapter:
        """创建LLM适配器"""
        # R37: 质量环内所有调用（润色/改写输出正文）都关 thinking，
        # 让推理模型不烧 token 预算、显著提速（见 R36 实证）。
        return create_llm_adapter(
            interface_format=config.get("interface_format", "openai"),
            api_key=config.get("api_key", ""),
            base_url=config.get("base_url", ""),
            model_name=config.get("model_name", ""),
            temperature=config.get("temperature", 0.7),
            max_tokens=config.get("max_tokens", 4000),
            timeout=config.get("timeout", 60),
            disable_thinking=True,
        )

    def _emit_progress(
        self,
        progress_callback,
        step_name: str,
        progress: float,
        payload: Optional[Dict[str, Any]] = None,
    ):
        """兼容旧回调签名 callback(step, progress) 与新签名 callback(step, progress, payload)。"""
        if not progress_callback:
            return
        try:
            progress_callback(step_name, progress, payload)
        except TypeError:
            progress_callback(step_name, progress)

    def _read_project_text(self, file_name: str) -> str:
        if file_name == "Novel_architecture.txt":
            file_path = resolve_architecture_file(self.novel_path)
        else:
            file_path = os.path.join(self.novel_path, file_name)
        if not os.path.exists(file_path):
            return ""
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                text = f.read()
            if file_name == "Novel_architecture.txt":
                sliced = build_runtime_architecture_context(
                    text,
                    max_chars=self.architecture_context_max_chars,
                    required_sections=(0, 4, 133, 139, 141),
                    section_numbers_hint=(0, 4, 133, 139, 141, 88, 104, 119),
                    ignore_budget=self.architecture_context_ignore_budget,
                )
                return sliced or text
            return text
        except (OSError, UnicodeError):
            return ""

    def _load_previous_chapter_texts(self, chapter_num: int, max_n: int = 5) -> list:
        """Load up to max_n previous finalized chapter texts for cross-chapter checks."""
        texts: list = []
        chapters_dir = os.path.join(self.novel_path, "chapters")
        for n in range(max(1, chapter_num - max_n), chapter_num):
            fp = os.path.join(chapters_dir, f"chapter_{n}.txt")
            if os.path.exists(fp):
                try:
                    with open(fp, "r", encoding="utf-8") as fh:
                        texts.append(fh.read())
                except (OSError, UnicodeError):
                    pass
        return texts

    def _invoke_with_boost(self, prompt: str) -> str:
        """Invoke the LLM with the current stagnation temperature boost applied,
        then restore the adapter's original temperature in a finally block.

        The boost (self._retry_temperature_boost) is raised while the quality
        loop is stuck so rewrites explore a wider sample. The user's adapters
        (ZhipuAIAdapter and the OpenAI-SDK family) re-read .temperature on every
        invoke, so mutating it here genuinely changes the sampling temperature.
        """
        boost = getattr(self, "_retry_temperature_boost", 0.0)
        _orig_temp = getattr(self.llm_adapter, "temperature", None)
        try:
            if boost > 0 and _orig_temp is not None:
                self.llm_adapter.temperature = min(1.5, _orig_temp + boost)
            return self.llm_adapter.invoke(prompt)
        finally:
            if _orig_temp is not None:
                self.llm_adapter.temperature = _orig_temp

    def _invoke_rewrite(self, prompt: str) -> str:
        """Invoke the dedicated long-prose rewrite adapter with the stagnation
        boost applied, then restore its temperature.

        GLM coding endpoint truncates full-chapter rewrites (~5k chars),
        silently breaking the quality loop. This routes every full-chapter
        prose regeneration (rewrite / prose_rewrite / targeted_optimize /
        polish / expand) to a model that reliably returns long output
        (DeepSeek), while scoring, diagnosis and compression stay on the
        main adapter (cross-model review, short output where GLM is reliable).
        Falls back to the main adapter when no rewrite adapter is configured.
        """
        _adapter = getattr(self, "rewrite_adapter", None) or self.llm_adapter
        boost = getattr(self, "_retry_temperature_boost", 0.0)
        _orig_temp = getattr(_adapter, "temperature", None)
        try:
            if boost > 0 and _orig_temp is not None:
                _adapter.temperature = min(1.5, _orig_temp + boost)
            return _adapter.invoke(prompt)
        finally:
            if _orig_temp is not None:
                _adapter.temperature = _orig_temp

    def _build_guardrail_block(self) -> str:
        """Return the architecture guardrail brief as a prompt block.

        The draft path prepends build_runtime_guardrail_brief(...) to its
        architecture context. Rewrites must carry the same hard-constraint
        summary (cost-first, no-free-respec, etc.) so they do not violate
        core mechanics and re-trigger the rule_conflict hard gate the loop
        is trying to escape.
        """
        try:
            arch_path = os.path.join(self.novel_path, "Novel_architecture.txt")
            if not os.path.exists(arch_path):
                return ""
            with open(arch_path, "r", encoding="utf-8") as _f:
                _brief = build_runtime_guardrail_brief(_f.read())
            return f"{_brief}\n\n" if _brief else ""
        except (OSError, UnicodeError):
            return ""

    def _build_continuity_context(self) -> str:
        """Return a continuity context block from character_state and
        global_summary.

        Rewrites and targeted optimizations must verify their output against
        ground-truth character/world state. Without this, the LLM can
        introduce NEW inconsistencies while fixing the ones the improvement
        plan flagged, causing scores to go DOWN after rewrites.

        FIX-93: The old 4000-char truncation only covered ~12% of
        character_state for multi-chapter novels, hiding the protagonist's
        abilities, relationships, items, and ALL secondary characters from
        the LLM during rewrites. Now extracts the protagonist's full block
        plus any character blocks mentioned in the current chapter content.
        """
        try:
            char_state = self._read_project_text("character_state.txt").strip()
            global_sum = self._read_project_text("global_summary.txt").strip()
        except (OSError, UnicodeError):
            return ""
        if not char_state and not global_sum:
            return ""
        parts = []
        if global_sum:
            parts.append("### 最新全局摘要（重写时必须与此一致）\n" + global_sum[:6000])
        if char_state:
            extracted = self._extract_relevant_char_state(char_state)
            parts.append("### 最新角色状态（重写时必须与此一致，禁止改变角色现有能力/伤势/位置）\n" + extracted)
        return "### 连续性上下文（修复矛盾时以此为准）\n" + "\n\n".join(parts) + "\n\n"

    def _extract_relevant_char_state(self, full_state: str, max_chars: int = 10000) -> str:
        """Extract the protagonist block plus character blocks mentioned in
        the current chapter content.

        The character_state.txt has a hierarchical structure: each character
        starts with their name on a separate line, followed by indented
        details. We split on these top-level name lines and include:
        1. The first block (protagonist) — always included in full.
        2. Any other character block whose name appears in the current
           chapter content.
        3. If budget remains, include remaining blocks in order.
        """
        lines = full_state.split("\n")
        blocks = []
        current_block = []
        current_name = ""
        for ln in lines:
            stripped = ln.strip()
            # Top-level character name: non-empty, short, no prefix markers
            is_name = (
                stripped
                and len(stripped) <= 12
                and not stripped.startswith(("-", "：", "#", "第", "└", "*", "•"))
                and not stripped[0].isdigit()
                and not any(stripped.startswith(p) for p in ("基础信息", "能力", "战斗", "物品", "当前", "关键", "关系", "角色", "未解决", "已解决", "随身", "已处置", "当前伪装", "身体状态", "残石"))
            )
            if is_name and current_block:
                blocks.append((current_name, "\n".join(current_block)))
                current_name = stripped
                current_block = [ln]
            elif is_name and not current_block:
                current_name = stripped
                current_block = [ln]
            else:
                current_block.append(ln)
        if current_block:
            blocks.append((current_name, "\n".join(current_block)))

        if not blocks:
            return full_state[:max_chars]

        # Get the content being rewritten for relevance matching
        chapter_content = getattr(self, "_current_rewrite_content", "") or ""
        result_parts = []
        total = 0

        # Always include the first block (protagonist)
        name, block = blocks[0]
        result_parts.append(block)
        total += len(block)

        # Include blocks whose name appears in the current chapter
        for name, block in blocks[1:]:
            if total >= max_chars:
                break
            if name and name in chapter_content:
                if total + len(block) <= max_chars:
                    result_parts.append(block)
                    total += len(block)
                else:
                    # Include as much as fits
                    remaining = max_chars - total
                    if remaining > 200:
                        result_parts.append(block[:remaining])
                        total = max_chars
                    break

        # If budget remains, fill with remaining blocks in order
        if total < max_chars:
            for name, block in blocks[1:]:
                if total >= max_chars:
                    break
                if block not in result_parts:
                    remaining = max_chars - total
                    if remaining > 200:
                        result_parts.append(block[:remaining])
                        total += len(result_parts[-1])

        return "\n\n".join(result_parts)[:max_chars]

    def _run_llm_consistency_review(self, content: str) -> str:
        if not self.enable_llm_consistency_check or not LLM_CONSISTENCY_REVIEW_AVAILABLE:
            return ""
        try:
            # Read full architecture text and inject current volume's plot
            # points so the consistency reviewer can verify chapter events
            # against the architecture's planned story beats.
            _arch_sliced = self._read_project_text("Novel_architecture.txt")
            _ch = self._current_chapter
            if _ch and _ch > 0:
                try:
                    _arch_path = resolve_architecture_file(self.novel_path)
                    with open(_arch_path, encoding="utf-8") as _af:
                        _arch_full = _af.read()
                    _vol_plot = extract_volume_plot_view(_arch_full, _ch, max_chars=3000)
                    if _vol_plot:
                        _arch_sliced = _arch_sliced + "\n\n" + _vol_plot
                except (OSError, UnicodeError):
                    pass
            review = llm_check_consistency(
                novel_setting=_arch_sliced,
                character_state=self._read_project_text("character_state.txt"),
                global_summary=self._read_project_text("global_summary.txt"),
                chapter_text=content,
                api_key=self.consistency_review_config.get("api_key", ""),
                base_url=self.consistency_review_config.get("base_url", ""),
                model_name=self.consistency_review_config.get("model_name", ""),
                temperature=float(self.consistency_review_config.get("temperature", 0.2)),
                interface_format=self.consistency_review_config.get("interface_format", "openai"),
                max_tokens=int(self.consistency_review_config.get("max_tokens", 4096)),
                timeout=int(self.consistency_review_config.get("timeout", 600)),
            )
            return (review or "").strip()
        except (RuntimeError, ValueError, TypeError, OSError) as e:
            logging.warning(f"LLM一致性检查异常: {e}")
            return ""

    def _detect_external_track_tech_terms(self, content: str) -> List[str]:
        """
        检测外轨中高风险科技词。为避免误杀，尽量排除常见“系统面板”行。
        返回命中的违规词列表（去重）。
        """
        # FIX-83: Removed cultivation-ambiguous terms that caused false
        # positives in 10/14 chapters (频率/共振/脉冲/反馈/阈值/载体/置信度/
        # 活跃度/核心驱动/时间轴/空间轴/应答模式/信号源). These are standard
        # xianxia cultivation vocabulary (灵力频率/经脉共振/真气脉冲/气息反馈)
        # and co-occur naturally, tripping the >=3 hard-cap on legitimate prose.
        # Keep only unambiguous modern-tech / RPG-UI terms.
        banned_terms = [
            "CPU", "GPU", "Bug", "DEBUG", "SQL", "API", "SDK",
            "服务器", "客户端", "下载", "上传", "数据包", "脚本", "编译",
            "加载中", "进度%",
            "检测到", "正在扫描", "初始化模块",
            "变量", "模块", "编码", "样本量", "百分比",
            "生命值", "协议层", "算法", "缓存", "指令集",
            "逻辑门", "体表投影", "腰椎", "物理现象",
            "交叉验证", "外化实验", "杀伤力评级", "情报层级",
            "断层网络", "数据流", "微观粗糙度",
            "匹配成功率", "行为模式分析",
        ]
        violations: List[str] = []
        lines = (content or "").splitlines()
        # FIX-83: broaden panel-prefix skip to this novel's actual UI formats
        # (天书残石·, 感应等级：, 警告：, etc.) so panel vocab does not bleed into
        # the external-track scan as false violations.
        panel_prefixes = (
            "【系统", "[系统", "系统提示", "叮", "提示：",
            "天书残石", "感应等级", "警告：", "警告:", "当前状态",
            "原模式", "新模式", "变更原因", "增量来源", "评估：",
            "共振源", "能量特征", "弱点：", "注：",
        )

        for line in lines:
            stripped = line.strip()
            if not stripped:
                continue
            # 系统面板行放宽；其余视作外轨文本严格检测。
            if stripped.startswith(panel_prefixes):
                continue
            for term in banned_terms:
                if term in stripped and term not in violations:
                    violations.append(term)

        return violations

    def _load_policy(self, llm_config: Dict[str, Any]) -> QualityLoopPolicy:
        """从 llm_config 中加载质量策略配置。"""
        raw = llm_config.get("quality_policy", {}) if isinstance(llm_config, dict) else {}
        if not isinstance(raw, dict):
            raw = {}

        policy = QualityLoopPolicy(
            default_quality_threshold=_safe_cast(
                raw.get(
                    "default_quality_threshold",
                    llm_config.get("quality_threshold", DEFAULT_QUALITY_THRESHOLD),
                ),
                float,
                DEFAULT_QUALITY_THRESHOLD,
            ),
            max_iterations=max(
                1,
                min(50, _safe_cast(raw.get("max_iterations", MAX_ITERATIONS), int, MAX_ITERATIONS)),
            ),
            min_word_count_before_expand=max(
                100,
                _safe_cast(
                    raw.get("min_word_count_before_expand", MIN_WORD_COUNT_BEFORE_EXPAND),
                    int,
                    MIN_WORD_COUNT_BEFORE_EXPAND,
                ),
            ),
            target_word_count_after_expand=max(
                100,
                _safe_cast(
                    raw.get("target_word_count_after_expand", TARGET_WORD_COUNT_AFTER_EXPAND),
                    int,
                    TARGET_WORD_COUNT_AFTER_EXPAND,
                ),
            ),
            min_architecture_score=_normalize_score_floor(
                raw.get("min_architecture_score", 0.0), 0.0
            ),
            min_plot_coherence_score=_normalize_score_floor(
                raw.get("min_plot_coherence_score", 0.0), 0.0
            ),
            word_count_adjust_score_tolerance=max(
                0.0,
                _safe_cast(
                    raw.get("word_count_adjust_score_tolerance", WORD_COUNT_ADJUST_SCORE_TOLERANCE),
                    float,
                    WORD_COUNT_ADJUST_SCORE_TOLERANCE,
                ),
            ),
            severe_threshold_offset=max(
                0.0,
                _safe_cast(
                    raw.get("severe_threshold_offset", SEVERE_THRESHOLD_OFFSET),
                    float,
                    SEVERE_THRESHOLD_OFFSET,
                ),
            ),
            stagnation_threshold=max(
                0.0,
                _safe_cast(
                    raw.get("stagnation_threshold", STAGNATION_THRESHOLD),
                    float,
                    STAGNATION_THRESHOLD,
                ),
            ),
            stagnation_count_limit=max(
                1,
                _safe_cast(
                    raw.get("stagnation_count_limit", STAGNATION_COUNT_LIMIT),
                    int,
                    STAGNATION_COUNT_LIMIT,
                ),
            ),
            enable_llm_consistency_check=_safe_bool(
                raw.get("enable_llm_consistency_check"),
                default=_safe_bool(llm_config.get("enable_llm_consistency_check"), default=True),
            ),
            consistency_hard_gate=_safe_bool(
                raw.get("consistency_hard_gate"),
                default=_safe_bool(llm_config.get("consistency_hard_gate"), default=True),
            ),
            enable_timeline_check=_safe_bool(
                raw.get("enable_timeline_check"),
                default=_safe_bool(llm_config.get("enable_timeline_check"), default=True),
            ),
            timeline_hard_gate=_safe_bool(
                raw.get("timeline_hard_gate"),
                default=_safe_bool(llm_config.get("timeline_hard_gate"), default=True),
            ),
            continuity_hard_gate=_safe_bool(
                raw.get("continuity_hard_gate"),
                default=_safe_bool(llm_config.get("continuity_hard_gate"), default=True),
            ),
            cultivation_hard_gate=_safe_bool(
                raw.get("cultivation_hard_gate"),
                default=_safe_bool(llm_config.get("cultivation_hard_gate"), default=True),
            ),
            enable_compression=_safe_bool(
                raw.get("enable_compression"),
                default=_safe_bool(llm_config.get("enable_compression"), default=False),
            ),
            force_critic_logging_each_iteration=_safe_bool(
                raw.get("force_critic_logging_each_iteration"),
                default=_safe_bool(
                    llm_config.get("force_critic_logging_each_iteration"), default=False
                ),
            ),
            parse_failure_streak_limit=max(
                1,
                _safe_cast(
                    raw.get("parse_failure_streak_limit", PARSE_FAILURE_STREAK_LIMIT),
                    int,
                    PARSE_FAILURE_STREAK_LIMIT,
                ),
            ),
        )
        if policy.target_word_count_after_expand < policy.min_word_count_before_expand:
            policy.target_word_count_after_expand = policy.min_word_count_before_expand
        return policy

    def _evaluate_final_score_floors(
        self, score_details: Dict[str, Any]
    ) -> Tuple[List[str], Dict[str, float]]:
        if not isinstance(score_details, dict):
            return [], {}

        reasons: List[str] = []
        final_dimension_scores: Dict[str, float] = {}

        architecture_score = _safe_cast(score_details.get("架构遵循度"), float, float("nan"))
        if isinstance(architecture_score, float) and architecture_score == architecture_score:
            architecture_score = max(0.0, min(10.0, architecture_score))
            final_dimension_scores["架构遵循度"] = architecture_score
            if (
                self.policy.min_architecture_score > 0
                and architecture_score < self.policy.min_architecture_score
            ):
                reasons.append(
                    f"hard_gate_architecture_floor:{architecture_score:.2f}<{self.policy.min_architecture_score:.2f}"
                )

        plot_coherence_score = _safe_cast(score_details.get("剧情连贯性"), float, float("nan"))
        if isinstance(plot_coherence_score, float) and plot_coherence_score == plot_coherence_score:
            plot_coherence_score = max(0.0, min(10.0, plot_coherence_score))
            final_dimension_scores["剧情连贯性"] = plot_coherence_score
            if (
                self.policy.min_plot_coherence_score > 0
                and plot_coherence_score < self.policy.min_plot_coherence_score
            ):
                reasons.append(
                    f"hard_gate_plot_coherence_floor:{plot_coherence_score:.2f}<{self.policy.min_plot_coherence_score:.2f}"
                )

        return reasons, final_dimension_scores

    def _should_invoke_critic(self, overall_score: float, threshold: float) -> bool:
        """是否调用毒舌评审（支持阈值外的强制日志模式）。"""
        if not self.critic_agent:
            return False
        if overall_score >= threshold:
            return True
        return bool(self.policy.force_critic_logging_each_iteration)

    def execute_quality_loop(
        self,
        initial_content: str,
        chapter_num: int,
        threshold: float = DEFAULT_QUALITY_THRESHOLD,
        progress_callback=None,
        skip_expand: bool = False,
        min_word_count: int = MIN_WORD_COUNT_BEFORE_EXPAND,
        target_word_count: int = TARGET_WORD_COUNT_AFTER_EXPAND,
        max_iterations_override: Optional[int] = None,
        attempt_label: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        :param progress_callback: 进度回调函数 callback(step_name, progress_0_to_1)
        :param skip_expand: 跳过扩写（用于重新闭环时防止内容膨胀）
        :param min_word_count: 最低字数要求 (低于此值触发扩写)
        :param target_word_count: 目标字数要求 (扩写/压缩的目标值)
        :return: 最终内容及元数据
        """
        raw_threshold = threshold
        raw_min_word_count = min_word_count
        raw_target_word_count = target_word_count
        threshold, min_word_count, target_word_count = _normalize_quality_loop_inputs(
            threshold=threshold,
            min_word_count=min_word_count,
            target_word_count=target_word_count,
            policy=self.policy,
        )

        if threshold != raw_threshold:
            logging.info(
                "QualityLoop 输入阈值已归一化: %s -> %.2f",
                raw_threshold,
                threshold,
            )
        if min_word_count != raw_min_word_count or target_word_count != raw_target_word_count:
            logging.info(
                "QualityLoop 字数约束已归一化: min=%s->%s, target=%s->%s",
                raw_min_word_count,
                min_word_count,
                raw_target_word_count,
                target_word_count,
            )

        override_iterations = _safe_cast(max_iterations_override, int, 0)
        if override_iterations > 0:
            max_iterations = min(50, override_iterations)
        else:
            max_iterations = self.policy.max_iterations
        set_llm_log_context(project_path=self.novel_path, chapter_num=chapter_num)

        normalized_initial_content = _normalize_initial_content(initial_content)
        if not normalized_initial_content:
            logging.warning(
                "QualityLoop 输入为空，跳过闭环（chapter=%s）",
                chapter_num,
            )
            return {
                "content": "",
                "final_score": 0.0,
                "iterations": 0,
                "status": "invalid_input",
                "hard_gate_blocked": False,
                "hard_gate_reasons": [],
                "final_dimension_scores": {},
                "parse_failure_guard_engaged": False,
                "logs": [],
            }

        # Calculate thresholds based on dynamic parameters
        # Scale the expand threshold with the target word count so chapters
        # targeting 6000 chars don't slip through at the old 3500 floor.
        expand_threshold = max(min_word_count, int(target_word_count * 0.8))
        compress_threshold = int(target_word_count * 2.0)  # 字数从宽：2.0x目标才视为超长

        logging.info(
            f"📏 Chapter {chapter_num} Constraints: Min {expand_threshold}, Target {target_word_count}, Compress Limit {compress_threshold}"
        )
        current_content = normalized_initial_content
        best_content = normalized_initial_content
        best_score = 0.0
        best_scores = {}  # Track details of the best version
        critic_consecutive_rejects = 0  # Track critic rejections across iterations
        final_content = normalized_initial_content  # 🆕 初始化，防止 UnboundLocalError
        final_score = 0.0  # 🆕 初始化

        iteration = 0
        self.iteration_logs = []

        # 🆕 用于子方法记录日志
        self._current_chapter = chapter_num
        # FIX-NOM: load the no-mechanism lock for THIS chapter from
        # its blueprint. chapter.py injects this at draft time but
        # the lock is diluted in the 65KB prompt; the quality loop
        # must carry it forward on every rewrite so the LLM does not
        # re-hallucinate a system the blueprint forbids.
        self._current_no_mechanism_lock = self._load_no_mechanism_lock(chapter_num)
        # FIX-CONFLICT-FEED-THROUGH: carry consistency conflicts into
        # the truncation-continuation call so recovered text satisfies
        # the hard gate that caused the rewrite.
        self._current_llm_conflict_items = []
        self._current_unresolved_conflicts = []
        self._current_attempt_label = (attempt_label or "main_loop").strip() or "main_loop"
        self._current_iteration = 0

        # 🆕 Fix 1.4: 重置差异化策略状态
        self._tried_dimensions = []
        self._retry_temperature_boost = 0.0

        # 🆕 存储当前章节的节奏指令（Fix 2.2: 情感曲线执行验证）
        # FIX-SURG: reset per-chapter convergence state.
        self._preserved_strengths = []
        self._persistent_fixes = []
        # FIX-95: reset best-version trigger_reasons tracking.
        self._best_trigger_reasons = None

        self._current_pacing_directive = None
        self._last_round_score_info = {}

        # Stagnation variables
        previous_score = 0.0
        stagnation_count = 0
        regression_count = 0  # Count consecutive regressions from the same peak
        low_score_rewrite_count = 0  #
        structural_conflict_rewrite_count = 0  # 连续低分全量重写计数，避免陷入重写震荡
        parse_failure_streak = 0
        parse_failure_guard_engaged = False
        weakest_dim_last = None
        weakest_dim_streak = 0
        force_targeted_recovery = False
        _force_targeted_next_iter = False  # FIX-I: one-shot flag
        no_change_streak = 0
        _plateau_count = 0  # FIX-PLATEAU: iters since last new best_score peak

        logging.info(
            f"🔄 Starting Chapter {chapter_num} Quality Loop (Target: {threshold}, Max Iter: {max_iterations})"
        )
        self._emit_progress(
            progress_callback, f"Chapter {chapter_num}: Starting Quality Loop (T={threshold})", 0.1
        )

        persistent_feedback = {}

        # 叙事节点预修复：评分循环前先补回草稿遗漏的高潮/伏笔节点。
        # 常规重写被要求'保留剧情'无法修正高潮漂移；这里显式允许调整
        # 高潮解决方式让蓝图节点落地，再进入评分打磨循环。
        current_content = self._fix_missing_beats(current_content, chapter_num)

        while iteration <= max_iterations:
            normalized_content, canonical_term, replaced_count = self._normalize_system_terms(
                current_content
            )
            if replaced_count > 0:
                current_content = normalized_content
                logging.info(
                    f"  [Iter {iteration}] 🔧 系统术语统一完成: 统一为'{canonical_term}', 替换{replaced_count}处。"
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: 术语统一->{canonical_term}",
                    0.18 + (iteration * 0.05),
                )
            cleaned_content, tech_replace_count = self._sanitize_external_track_terms(
                current_content
            )
            if tech_replace_count > 0:
                current_content = cleaned_content
                logging.info(
                    f"  [Iter {iteration}] 🔧 外轨术语清洗完成: 替换{tech_replace_count}处科技词。"
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: 外轨术语清洗({tech_replace_count})",
                    0.19 + (iteration * 0.05),
                )
            # FIX-92: normalize ASCII double quotes to Chinese curly quotes
            # every iteration so ALL chapters get consistent formatting
            # regardless of whether they pass finalization.
            _quote_normalized = _normalize_quotes(current_content)
            if _quote_normalized != current_content:
                current_content = _quote_normalized

            # 1. Quality Scoring
            self._emit_progress(
                progress_callback,
                f"Chapter {chapter_num}: Assessing Quality (Iter {iteration + 1})",
                0.2 + (iteration * 0.05),
            )

            if iteration > 0 and current_content == best_content and best_scores:
                scores = best_scores.copy()
            else:
                scores = self.analyzer.analyze_content(current_content, chapter_num=chapter_num)

            # FIX-I: Per-iteration reset of force_targeted_recovery, then apply
            # the one-shot regression flag. The body-level triggers (parse-
            # failure, weakest-dim-stagnation, no-change) re-set it to True
            # during the iteration if their condition is still active, so
            # resetting here is safe and prevents the flag from going sticky.
            force_targeted_recovery = False
            if _force_targeted_next_iter:
                force_targeted_recovery = True
                _force_targeted_next_iter = False

            if persistent_feedback:
                scores.update(persistent_feedback)

            overall_score = _resolve_overall_score(scores)
            llm_parse_failed = bool(scores.get("_llm_parse_failed", False))
            if llm_parse_failed:
                parse_failure_streak += 1
            else:
                parse_failure_streak = 0

            if parse_failure_streak >= self.policy.parse_failure_streak_limit:
                force_targeted_recovery = True
                if not parse_failure_guard_engaged:
                    parse_failure_guard_engaged = True
                    logging.warning(
                        "⚠️ Chapter %s 评分器解析连续失败(%s轮)，启用定向修复保护模式。",
                        chapter_num,
                        parse_failure_streak,
                    )

            # 前置规则：外轨科技词违规直接降分并强制进入整改
            dual_track_violations = self._detect_external_track_tech_terms(current_content)
            if dual_track_violations:
                scores["_dual_track_violations"] = dual_track_violations
                persistent_feedback["_dual_track_violations"] = dual_track_violations
                # 仅在明显出戏（>=3个违规词）时触发硬降分，减少误杀
                if len(dual_track_violations) >= 3:
                    overall_score = min(overall_score, 6.0)
            else:
                scores.pop("_dual_track_violations", None)
                persistent_feedback.pop("_dual_track_violations", None)

            logic_guard_issues = self._check_logic_guard_issues(current_content)
            if logic_guard_issues:
                scores["_logic_guard_issues"] = logic_guard_issues
                persistent_feedback["_logic_guard_issues"] = logic_guard_issues
                # 逻辑硬伤存在时，先压制得分进入修复回合
                overall_score = min(overall_score, 6.0)
            else:
                scores.pop("_logic_guard_issues", None)
                persistent_feedback.pop("_logic_guard_issues", None)
            # 参考池技法验收（架构1.5反伪命中）
            ref_issues, _ref_books = self._check_reference_acceptance(
                current_content, chapter_num
            )
            if ref_issues:
                scores["_reference_acceptance"] = ref_issues
                persistent_feedback["_reference_acceptance"] = "；".join(ref_issues)
                overall_score = min(overall_score, 8.0)
            else:
                scores.pop("_reference_acceptance", None)
                persistent_feedback.pop("_reference_acceptance", None)

            if NARRATIVE_PURITY_AVAILABLE:
                purity_result = validate_narrative_purity(current_content)
                if not purity_result.get("passed", True):
                    purity_violations = purity_result.get("violations", [])[:5]
                    scores["_narrative_purity"] = purity_violations
                    persistent_feedback["_narrative_purity"] = (
                        f"旁白数据流违规({purity_result.get('total', 0)}处)："
                        + "；".join(purity_violations)
                        + "。请将科技/数据词汇替换为仙侠术语。"
                    )
                    overall_score = min(overall_score, 5.5)
                    logging.warning(
                        "  [Iter] narrative_purity: %d violations detected",
                        purity_result.get("total", 0),
                    )
                else:
                    scores.pop("_narrative_purity", None)
                    persistent_feedback.pop("_narrative_purity", None)

            # Round-20d: length-overshoot penalty. Chapters ballooning to
            # 2-4x target is a top-tier quality killer (web novels are
            # TIGHT). Cap score so bloated versions can't win best_content.
            _len_wc = count_chapter_words(current_content)["chinese_chars"]
            if _len_wc > compress_threshold:
                _len_over_ratio = _len_wc / compress_threshold
                scores["_length_overshoot"] = (
                    f"超长{_len_wc}字（上限{compress_threshold}，目标{target_word_count}）"
                )
                persistent_feedback["_length_overshoot"] = (
                    f"本章{ _len_wc}字超过上限{compress_threshold}字。"
                    "下一轮必须删减至目标字数左右：删除重复描写、合并冗余段落、"
                    "砍掉原地打转的场景。顶级网文靠密度推进，不靠字数堆砌。"
                )
                if _len_over_ratio >= 2.5:
                    overall_score = min(overall_score, 6.0)
                elif _len_over_ratio >= 1.5:
                    overall_score = min(overall_score, 7.5)
                # else: 2.0x-3.0x目标——字数从宽，仅记录反馈不降分
            else:
                scores.pop("_length_overshoot", None)
                persistent_feedback.pop("_length_overshoot", None)

            # Critic gate is applied before best-version update to avoid keeping rejected versions.
            critic_pass = True
            critic_feedback = ""
            critic_score = None
            raw_score = overall_score
            critic_gate_reason = ""
            critic_should_invoke = self._should_invoke_critic(overall_score, threshold)
            critic_should_gate = overall_score >= threshold
            if critic_should_invoke:
                if critic_should_gate:
                    logging.info(
                        f"  [Iter {iteration}] 🗳️ Technical Pass ({overall_score}). Consulting Critic Agent..."
                    )
                    self._emit_progress(
                        progress_callback, f"Chapter {chapter_num}: 毒舌鉴赏中...", 0.85
                    )
                else:
                    logging.info(
                        f"  [Iter {iteration}] 🧪 Critic logging forced below threshold "
                        f"({overall_score:.2f}<{threshold:.2f})."
                    )
                critic_result = self.critic_agent.critique_chapter(
                    current_content,
                    chapter_num=chapter_num,
                    project_path=self.novel_path,
                    stage=f"critic_agent_iter_{iteration + 1}",
                    iteration=iteration + 1,
                )
                critic_rating = critic_result.get("rating", "Pass")
                parse_failed = bool(critic_result.get("parse_failed", False))
                try:
                    critic_score = float(critic_result.get("score", 7.5))
                except (TypeError, ValueError):
                    critic_score = 7.5

                if critic_should_gate:
                    if parse_failed:
                        logging.warning("⚠️ Critic 输出解析失败，本轮视为未通过毒舌门控。")
                        critic_pass = False
                        critic_feedback = "毒舌评审输出解析失败，无法确认质量，触发修复。"
                        critic_gate_reason = "critic_parse_failed"
                    elif critic_rating == "Reject" or critic_score < threshold:
                        critic_pass = False
                        critic_feedback = (
                            f"【毒舌读者拒收】评分{critic_score}(<阈值{threshold})。毒评：{critic_result.get('toxic_comment')}。"
                            f"整改要求：{critic_result.get('improvement_demand')}"
                        )
                        logging.warning(
                            f"⛔ Critic Rejected! Score: {critic_score}. Reason: {critic_feedback}"
                        )
                        scores["毒舌反馈"] = critic_feedback
                        persistent_feedback["毒舌反馈"] = critic_feedback
                        critic_gate_reason = (
                            f"critic_warn_below_floor({critic_score:.2f}<{self.policy.critic_warning_floor:.2f})"
                            if critic_score < self.policy.critic_warning_floor
                            else f"critic_warn_reject({critic_score:.2f})"
                        )
                    else:
                        logging.info(
                            f"✨ Critic Approved! Score: {critic_score}. Comment: {critic_result.get('toxic_comment')}"
                        )
                        persistent_feedback.pop("毒舌反馈", None)
                        self._emit_progress(
                            progress_callback, f"✨ 毒舌认可: {critic_score}分", 0.9
                        )
                else:
                    if parse_failed:
                        logging.warning("⚠️ Critic 输出解析失败（强制日志模式）。")
                    else:
                        logging.info(
                            f"📝 Critic 已记录（强制日志模式），评分={critic_score}，判定={critic_rating}。"
                        )
                    # Fix: Even in forced logging mode, respect critic rejection
                    if not parse_failed and (critic_rating == "Reject" or critic_score < 3.0):
                        critic_pass = False
                        critic_feedback = (
                            f"【毒舌读者拒收·强制日志】评分{critic_score}。"
                            f"毒评：{critic_result.get('toxic_comment')}。"
                            f"整改要求：{critic_result.get('improvement_demand')}"
                        )
                        scores["毒舌反馈"] = critic_feedback
                        persistent_feedback["毒舌反馈"] = critic_feedback
                        if not critic_gate_reason:
                            critic_gate_reason = f"critic_reject_forced({critic_score:.2f})"
                        logging.warning(f"⛔ Critic Rejected (forced)! Score: {critic_score}.")

                    # Round-21: surface critic improvement_demand in forced-logging mode.
                    # When overall_score < threshold the chapter will be rewritten anyway.
                    # If the critic approved it but still listed actionable fixes, deliver
                    # those fixes to the rewriter instead of discarding them. (Root cause of
                    # ch25 non-convergence: 9 iterations stuck at 6.72 because the rewriter
                    # only got generic dimension instructions, not the critic's specific fixes.)
                    if (
                        not critic_feedback
                        and not parse_failed
                        and critic_result.get("improvement_demand")
                    ):
                        critic_feedback = (
                            f"【毒舌读者建议·强制日志模式】评分{critic_score}。"
                            f"毒评：{critic_result.get('toxic_comment')}。"
                            f"整改要求：{critic_result.get('improvement_demand')}"
                        )
                        scores["毒舌反馈"] = critic_feedback
                        persistent_feedback["毒舌反馈"] = critic_feedback
                        logging.info(
                            "📋 Critic passed with actionable feedback (forced-logging): "
                            "wiring improvement_demand into rewrite."
                        )

                    if not critic_gate_reason:
                        critic_gate_reason = (
                            f"critic_forced_logging_only({overall_score:.2f}<{threshold:.2f})"
                        )
            else:
                if not self.critic_agent:
                    critic_gate_reason = "critic_agent_unavailable"
                elif overall_score < threshold:
                    critic_gate_reason = (
                        f"critic_skipped_below_threshold({overall_score:.2f}<{threshold:.2f})"
                    )

            if MULTI_CRITIC_AVAILABLE and critic_pass and critic_should_gate:
                try:
                    multi_results = run_multi_critic_review(
                        chapter_text=current_content,
                        chapter_num=chapter_num,
                        llm_adapter=self.llm_adapter,
                    )
                    agg = multi_results.get("_aggregated", {})
                    if not agg.get("overall_pass", True):
                        critic_pass = False
                        critic_feedback = "；".join(agg.get("all_issues", [])[:5])
                        critic_gate_reason = f"multi_critic_reject(min={agg.get('min_score', 0):.1f})"
                        scores["多角色评审"] = critic_feedback
                        persistent_feedback["多角色评审"] = critic_feedback
                        logging.warning(
                            "  [Iter %s] multi_critic REJECT: min_score=%.1f, issues=%d",
                            iteration, agg.get("min_score", 0), len(agg.get("all_issues", [])),
                        )
                except Exception as e:
                    logging.warning("多角色评审异常: %s", e)

            if (
                not critic_pass
                and isinstance(critic_score, (int, float))
                and critic_score <= self.policy.critic_floor_clamp_threshold
            ):
                clamped = min(overall_score, critic_score + self.policy.critic_floor_clamp_bonus)
                logging.warning(
                    "  [Iter %s] critic_floor_clamp: overall %.2f → %.2f (critic=%.1f)",
                    iteration, overall_score, clamped, critic_score,
                )
                overall_score = clamped

            # FIX-63: Persist the critic rejection clamp across iterations.
            # Without this, the LLM scorer re-inflates to 9.0+ every iteration
            # (it evaluates prose quality, not story structure), causing the
            # loop to oscillate: scorer 9.3 → clamp 4.5 → rewrite → scorer 9.3
            # again. By remembering the lowest critic score seen and applying
            # it every iteration, the loop converges faster and stops wasting
            # iterations fighting scorer inflation.
            _persisted_critic_floor = persistent_feedback.get("_critic_persistent_floor")
            if (
                not critic_pass
                and isinstance(critic_score, (int, float))
                and critic_score < threshold
            ):
                if (
                    _persisted_critic_floor is None
                    or critic_score < _persisted_critic_floor
                ):
                    persistent_feedback["_critic_persistent_floor"] = critic_score
                    _persisted_critic_floor = critic_score
            elif critic_pass and isinstance(critic_score, (int, float)):
                # Critic accepted: clear the persistent floor so a good version
                # is not penalized by an earlier bad iteration's critic score.
                persistent_feedback.pop("_critic_persistent_floor", None)
                _persisted_critic_floor = None

            if _persisted_critic_floor is not None and overall_score > _persisted_critic_floor + 1.5:
                clamped = _persisted_critic_floor + 1.0
                if clamped < overall_score:
                    logging.warning(
                        "  [Iter %s] critic_persistent_floor: overall %.2f → %.2f "
                        "(persistent_critic=%.1f)",
                        iteration, overall_score, clamped, _persisted_critic_floor,
                    )
                    overall_score = clamped

            # FIX: Critic-approval override.
            # The harsh critic (reader avatar) is the authority on real reader
            # perception. When it passes with a strong score but the LLM
            # analyzer's dimension scoring is stuck far below (gap >= 3.0),
            # the analyzer has a false negative (e.g. architecture_adherence
            # = 2.0 on a chapter that actually follows the architecture).
            # Without this override, good chapters are trapped in endless
            # rewrite cycles that never converge because the rewrite cannot
            # fix a scoring false-negative.
            if (
                critic_pass
                and isinstance(critic_score, (int, float))
                and critic_score >= 7.0
                and overall_score < critic_score - 3.0
            ):
                logging.info(
                    "  [Iter %s] critic_approval_boost: overall %.2f -> %.2f "
                    "(critic Pass/%.1f, gap=%.1f, analyzer false-negative override)",
                    iteration, overall_score, critic_score, critic_score,
                    critic_score - overall_score,
                )
                overall_score = critic_score

            logging.info(
                f"  [Iter {iteration}] Score: {overall_score} (raw={raw_score}, Length={scores.get('字数', 0)})"
            )

            trigger_reasons = []
            # FIX-124-BYPASS: the inflation guard recalibrates a draft whose
            # dimensions ALL sit in [8.5, 9.8] down to [6.0, 8.0]. Such a
            # draft has cleared the raw quality bar by definition (every
            # dim >= 8.5), so the recalibrated composite (< threshold) must
            # not register as a "below threshold" trigger. Only real
            # soft/hard issues (dialogue, repetition, hard gates, ...)
            # should keep the loop iterating on a guard-fired draft.
            if overall_score < threshold and not scores.get("_inflation_guard_applied"):
                trigger_reasons.append("score_below_threshold")
            if llm_parse_failed:
                trigger_reasons.append("llm_score_parse_failed")
            if parse_failure_streak >= self.policy.parse_failure_streak_limit:
                trigger_reasons.append(f"llm_parse_failure_streak:{parse_failure_streak}")
            if dual_track_violations:
                trigger_reasons.append(f"dual_track_tech_terms:{len(dual_track_violations)}")
            if not critic_pass:
                trigger_reasons.append("critic_reject")
            if logic_guard_issues:
                trigger_reasons.append(f"logic_guard_issues:{len(logic_guard_issues)}")
            if critic_gate_reason:
                trigger_reasons.append(critic_gate_reason)

            unresolved_conflicts = []
            if self.consistency_checker:
                unresolved_conflicts = self.consistency_checker.check_consistency(
                    current_content, chapter_num
                )
                if unresolved_conflicts:
                    scores["_unresolved_conflicts"] = unresolved_conflicts
                    persistent_feedback["_unresolved_conflicts"] = unresolved_conflicts
                    self._current_unresolved_conflicts = list(unresolved_conflicts)
                    trigger_reasons.append(f"unresolved_conflicts:{len(unresolved_conflicts)}")
                    if self.consistency_hard_gate and any(
                        c.get("severity") == "high" for c in unresolved_conflicts
                    ):
                        trigger_reasons.append("hard_gate_rule_conflict")
                else:
                    scores.pop("_unresolved_conflicts", None)
                    persistent_feedback.pop("_unresolved_conflicts", None)
                    self._current_unresolved_conflicts = []

            llm_consistency_review = ""
            if self.enable_llm_consistency_check:
                llm_consistency_review = self._run_llm_consistency_review(current_content)
                if llm_consistency_review and has_obvious_conflict(llm_consistency_review):
                    conflict_items = extract_conflict_items(llm_consistency_review, limit=3)
                    if conflict_items:
                        scores["_llm_conflict_items"] = conflict_items
                        persistent_feedback["_llm_conflict_items"] = conflict_items
                        self._current_llm_conflict_items = list(conflict_items)
                        scores["_llm_consistency_review"] = llm_consistency_review
                        persistent_feedback["_llm_consistency_review"] = llm_consistency_review
                        trigger_reasons.append("llm_consistency_conflict")
                        if self.consistency_hard_gate:
                            # FIX-MINOR-CONFLICT: when the reviewer self-declares
                            # ALL conflicts as minor (轻微/较轻/轻度...), downgrade
                            # to soft feedback. The items still reach the rewrite
                            # prompt (via _llm_conflict_items) so the LLM tries to
                            # fix them, but a minor transitional gap must not block
                            # an otherwise high-scoring chapter from finalizing.
                            _all_minor = all(
                                conflict_is_minor(str(item)) for item in conflict_items
                            )
                            if not _all_minor:
                                trigger_reasons.append("hard_gate_llm_consistency")
                            else:
                                logging.info(
                                    "quality_loop[Ch%s] LLM consistency conflicts "
                                    "all self-declared minor — soft feedback, no hard gate",
                                    getattr(self, "_current_chapter", "?"),
                                )
                    else:
                        # 仅有抽象/建议性风险时，不触发硬阻断，避免误杀。
                        scores.pop("_llm_conflict_items", None)
                        persistent_feedback.pop("_llm_conflict_items", None)
                        scores.pop("_llm_consistency_review", None)
                        persistent_feedback.pop("_llm_consistency_review", None)
                        logging.info("LLM一致性审校未给出可验证冲突条目，降级为提示")
                        self._current_llm_conflict_items = []
                else:
                    scores.pop("_llm_conflict_items", None)
                    persistent_feedback.pop("_llm_conflict_items", None)
                    scores.pop("_llm_consistency_review", None)
                    persistent_feedback.pop("_llm_consistency_review", None)
                    self._current_llm_conflict_items = []

            timeline_conflicts = []
            if self.enable_timeline_check and self.timeline_manager:
                timeline_conflicts = self.timeline_manager.check_timeline_consistency(
                    current_content, chapter_num
                )
                if timeline_conflicts:
                    scores["_timeline_conflicts"] = timeline_conflicts
                    persistent_feedback["_timeline_conflicts"] = timeline_conflicts
                    trigger_reasons.append(f"timeline_conflicts:{len(timeline_conflicts)}")
                    if self.timeline_hard_gate and any(
                        c.get("severity") == "high" for c in timeline_conflicts
                    ):
                        trigger_reasons.append("hard_gate_timeline_conflict")
                else:
                    scores.pop("_timeline_conflicts", None)
                    persistent_feedback.pop("_timeline_conflicts", None)

            _char_lifecycle = getattr(self, "character_lifecycle_validator", None)
            if _char_lifecycle:
                resurrection_errors = _char_lifecycle.validate(
                    current_content, chapter_num
                )
                if resurrection_errors:
                    scores["_character_resurrection"] = resurrection_errors
                    persistent_feedback["_character_resurrection"] = resurrection_errors
                    trigger_reasons.append(f"character_resurrection:{len(resurrection_errors)}")
                    trigger_reasons.append("hard_gate_character_resurrection")
                else:
                    scores.pop("_character_resurrection", None)
                    persistent_feedback.pop("_character_resurrection", None)

            _chap_cont = getattr(self, "chapter_continuity_validator", None)
            if _chap_cont:
                continuity_errors = _chap_cont.validate(
                    current_content, chapter_num
                )
                if continuity_errors:
                    scores["_chapter_continuity"] = continuity_errors
                    persistent_feedback["_chapter_continuity"] = continuity_errors
                    trigger_reasons.append(f"chapter_continuity:{len(continuity_errors)}")
                    trigger_reasons.append("hard_gate_chapter_continuity")
                else:
                    scores.pop("_chapter_continuity", None)
                    persistent_feedback.pop("_chapter_continuity", None)

            _cult_guard = getattr(self, "cultivation_state_guard", None)
            if _cult_guard:
                cultivation_errors = _cult_guard.validate(
                    current_content, chapter_num
                )
                if cultivation_errors:
                    scores["_cultivation_jump"] = cultivation_errors
                    persistent_feedback["_cultivation_jump"] = cultivation_errors
                    trigger_reasons.append(f"cultivation_jump:{len(cultivation_errors)}")
                    trigger_reasons.append("hard_gate_cultivation_jump")
                else:
                    scores.pop("_cultivation_jump", None)
                    persistent_feedback.pop("_cultivation_jump", None)

            _char_uniq = getattr(self, "character_uniqueness_validator", None)
            if _char_uniq:
                uniqueness_warnings = _char_uniq.validate(
                    current_content, chapter_num
                )
                if uniqueness_warnings:
                    scores["_character_uniqueness"] = uniqueness_warnings
                    persistent_feedback["_character_uniqueness"] = uniqueness_warnings
                    trigger_reasons.append(f"character_uniqueness:{len(uniqueness_warnings)}")
                else:
                    scores.pop("_character_uniqueness", None)
                    persistent_feedback.pop("_character_uniqueness", None)

            # 语义去重(跨章节换皮重写检测，WARNING 级：提示重写，不硬阻断)
            if SEMANTIC_DEDUP_AVAILABLE:
                _prev_chs = self._load_previous_chapter_texts(chapter_num, max_n=5)
                if _prev_chs:
                    _sem_dedup = check_semantic_dedup(
                        current_chapter=current_content,
                        previous_chapters=_prev_chs,
                    )
                    _sem_violations = _sem_dedup.get("violations", []) if isinstance(_sem_dedup, dict) else []
                    if _sem_violations:
                        scores["_semantic_duplication"] = _sem_violations
                        persistent_feedback["_semantic_duplication"] = _sem_violations
                        trigger_reasons.append(f"semantic_duplication:{len(_sem_violations)}")
                    else:
                        scores.pop("_semantic_duplication", None)
                        persistent_feedback.pop("_semantic_duplication", None)

            # Word count hard gate: block severely under/over-length chapters
            if self.word_count_hard_gate and target_word_count > 0:
                _wc_info = count_chapter_words(current_content)
                _wc_chars = _wc_info.get("chinese_chars", 0) if isinstance(_wc_info, dict) else 0
                _wc_overrun = target_word_count * 3.0
                _wc_underrun = target_word_count * 0.4
                if _wc_chars > _wc_overrun:
                    scores["_word_count_overrun"] = {"chars": _wc_chars, "limit": int(_wc_overrun)}
                    persistent_feedback["_word_count_overrun"] = f"字数严重超标: {_wc_chars} > {int(_wc_overrun)} (3.0x目标)"
                    trigger_reasons.append("hard_gate_word_count_severe_overrun")
                elif _wc_chars < _wc_underrun:
                    scores["_word_count_underrun"] = {"chars": _wc_chars, "limit": int(_wc_underrun)}
                    persistent_feedback["_word_count_underrun"] = f"字数严重不足: {_wc_chars} < {int(_wc_underrun)} (0.4x目标)"
                    trigger_reasons.append("hard_gate_word_count_severe_underrun")

            # Romance hard gate: enforce romance-genre promise (female lead presence + progression)
            if self.romance_hard_gate:
                try:
                    from novel_generator.architecture_parser import load_architecture
                    from novel_generator.chapter_directory_parser import load_chapter_info
                    _arch_path = os.path.join(self.novel_path, "Novel_architecture.txt")
                    _arch = load_architecture(_arch_path) if os.path.exists(_arch_path) else None
                    _female_leads = _arch.female_leads if _arch and hasattr(_arch, "female_leads") else []
                    _genre = str(getattr(_arch, "genre", "")) if _arch else ""
                    _is_romance = bool(_female_leads) or "言情" in _genre
                    _romance_keywords = ("暧昧", "表白", "心动", "依偎")
                    if _is_romance and _female_leads:
                        _bp = load_chapter_info(self.novel_path, chapter_num) if self.novel_path else None
                        _fl_present = any(
                            fl in current_content for fl in _female_leads if isinstance(fl, str) and len(fl) >= 2
                        )
                        _bp_summary = ""
                        if isinstance(_bp, dict):
                            _bp_summary = str(_bp.get("chapter_summary", ""))
                        _romance_intent = any(kw in _bp_summary for kw in _romance_keywords)
                        if not _fl_present:
                            scores["_romance_missing"] = {"female_leads": _female_leads}
                            persistent_feedback["_romance_missing"] = f"言情章节未出现任何女主互动: {_female_leads[:3]}"
                            trigger_reasons.append("hard_gate_romance_missing")
                            if _romance_intent:
                                trigger_reasons.append("hard_gate_romance_gap")
                except Exception as _rom_e:
                    logging.debug(f"romance hard gate check skipped: {_rom_e}")

            import re as _re
            # Clear stale soft-feedback signals before re-evaluation (append-only otherwise persists after fix)
            for _soft_key in ("_low_dialogue", "_word_repetition", "_crutch_words", "_modern_vocab", "_simile_overload", "_romance_missing"):
                persistent_feedback.pop(_soft_key, None)
                scores.pop(_soft_key, None)
            cn_chars = len(_re.findall(r'[\u4e00-\u9fff]', current_content))
            if cn_chars > 500:
                simile_count = len(_re.findall(r'像[^\n。！？]{4,25}', current_content))
                simile_per_1k = simile_count / (cn_chars / 1000)
                if simile_per_1k > 3:
                    scores["_simile_overload"] = {"count": simile_count, "per_1k": round(simile_per_1k, 1)}
                    persistent_feedback["_simile_overload"] = f"明喻密度{simile_per_1k:.1f}/千字（目标≤2），共{simile_count}处。请削减明喻，优先用动词和感官细节替代'像…'句式。"
                    trigger_reasons.append(f"simile_overload:{simile_per_1k:.1f}")

                # 对话占比：分母用中文字符数 cn_chars（避免标点/换行低估）；仅统计含>=4个汉字的引语段，
                # 排除 "暂存"/"面部"/"叮" 等强调词、单字拆解（"汶""水""丘"）、系统标签等非对话误报。
                _dlg_spans = _re.findall(r'"[^"]*"|"[^"]*"', current_content)
                dlg_chars = sum(len(_re.findall(r"[\u4e00-\u9fff]", d)) for d in _dlg_spans if len(_re.findall(r"[\u4e00-\u9fff]", d)) >= 4)
                dlg_ratio = dlg_chars / cn_chars * 100 if cn_chars else 0
                if dlg_ratio < 10:
                    scores["_low_dialogue"] = {"ratio": round(dlg_ratio, 1)}
                    persistent_feedback["_low_dialogue"] = f"对话占比仅{dlg_ratio:.1f}%（建议≥12%）。请增加角色间的直接对话，用对话推进情节、揭示性格，避免全篇旁白与心理独白。"
                    trigger_reasons.append(f"low_dialogue:{dlg_ratio:.1f}%")

                # Word repetition detection: flag overused 2-char words (e.g. "死死")
                _word_re = _re.compile(r"[\u4e00-\u9fff]{2}")
                _word_counts: Dict[str, int] = {}
                for wm in _word_re.finditer(current_content):
                    w = wm.group()
                    if len(w) == 2 and not _re.search(r"的了着是在有", w):
                        _word_counts[w] = _word_counts.get(w, 0) + 1
                # Only flag words appearing 5+ times (normalized per 3000 chars)
                _norm_threshold = max(5, int(cn_chars / 3000 * 5))
                _overused = {w: c for w, c in _word_counts.items() if c >= _norm_threshold}
                if _overused:
                    _top_words = sorted(_overused.items(), key=lambda x: -x[1])[:5]
                    _rep_str = ", ".join(f"'{w}'x{c}" for w, c in _top_words)
                    scores["_word_repetition"] = {"overused": _top_words}
                    persistent_feedback["_word_repetition"] = (
                        f"高频词重复：{_rep_str}。"
                        f"请用不同的动作、感官或心理描写替代重复用词，避免机械感。"
                    )
                    trigger_reasons.append(f"word_repetition:{len(_overused)}")

                # FIX-56: targeted crutch-word density check
                _crutch = detect_crutch_words(current_content)
                if _crutch:
                    scores["_crutch_words"] = _crutch
                    _crutch_str = ", ".join(f"'{w}'x{c}" for w, c in sorted(
                        _crutch.items(), key=lambda x: -x[1])[:5])
                    persistent_feedback["_crutch_words"] = (
                        f"AI腔填充词高频：{_crutch_str}。"
                        f"请大幅削减这些量词/比喻套路，用具体的动作、感官或心理细节替代。"
                    )
                    trigger_reasons.append(f"crutch_words:{len(_crutch)}")

                # FIX-59: modern vocabulary purity check
                _modern = detect_modern_vocabulary(current_content)
                if _modern:
                    scores["_modern_vocab"] = _modern
                    _modern_str = ", ".join(f"'{w}'x{c}" for w, c in sorted(
                        _modern.items(), key=lambda x: -x[1])[:5])
                    persistent_feedback["_modern_vocab"] = (
                        f"现代词汇入侵：{_modern_str}。"
                        f"这些词在古典/仙侠语境中极度出戏，必须替换为题材化表达。"
                    )
                    trigger_reasons.append(f"modern_vocab:{len(_modern)}")
                    # FIX-G: deterministic cleanup so the loop does not waste
                    # iterations asking the LLM to fix words a lookup can fix.
                    # Verified on ch9: LLM failed to remove these across 5
                    # iterations, leaving them in the final text.
                    _cleaned_text, _replaced = clean_modern_vocabulary(current_content)
                    if _replaced:
                        current_content = _cleaned_text
                        logging.info(
                            "quality_loop[Ch%s|Iter%s] modern_vocab_cleaned: %s",
                            chapter_num, iteration,
                            {w: c for w, c in sorted(_replaced.items(), key=lambda x: -x[1])[:6]},
                        )

            # FIX-H: deterministic intensifier-frequency cap. The rewrite
            # loop re-produces "死死"/"彻底" every iteration despite the critic
            # demanding dedup (ch3: 死死x31 -> Reject 4.0 after 8 iterations).
            # Cap here so the loop starts each iteration from de-cluttered text.
            _cap_text, _capped = cap_intensifier_frequency(current_content)
            if _capped:
                current_content = _cap_text
                logging.info(
                    "quality_loop[Ch%s|Iter%s] intensifier_capped: %s",
                    chapter_num, iteration,
                    {w: c for w, c in sorted(_capped.items(), key=lambda x: -x[1])[:6]},
                )

            safety_issues = persistent_feedback.get("_safety_issues") or []
            if safety_issues:
                trigger_reasons.append(f"safety_issues:{len(safety_issues)}")
            pattern_issues = persistent_feedback.get("_pattern_issues") or []
            if pattern_issues:
                trigger_reasons.append(f"pattern_issues:{len(pattern_issues)}")
            if not trigger_reasons:
                trigger_reasons.append("pass")
            logging.info(
                "quality_loop[Ch%s|Iter%s] retry_decision: trigger_reasons_evaluated | %s",
                chapter_num,
                iteration,
                {
                    "overall_score": overall_score,
                    "raw_score": raw_score,
                    "trigger_reasons": trigger_reasons,
                    "parse_failure_streak": parse_failure_streak,
                    "force_targeted_recovery": force_targeted_recovery,
                },
            )

            guard_feedback_parts: List[str] = []
            if dual_track_violations:
                guard_feedback_parts.append(
                    f"外轨术语: 命中{len(dual_track_violations)}处({', '.join(dual_track_violations[:3])})"
                )
            if logic_guard_issues:
                guard_feedback_parts.append(f"逻辑硬规则: {'；'.join(logic_guard_issues[:2])}")
            llm_conflict_items = scores.get("_llm_conflict_items", []) or []
            if llm_conflict_items:
                guard_feedback_parts.append(
                    f"LLM冲突: {'；'.join([str(x) for x in llm_conflict_items[:2]])}"
                )
            guard_feedback = " | ".join(guard_feedback_parts)
            pass_reasons: List[str] = []
            if overall_score >= threshold:
                pass_reasons.append(f"分数达标({overall_score:.2f}>={threshold:.2f})")
                if not dual_track_violations:
                    pass_reasons.append("外轨术语检查通过")
                if not logic_guard_issues:
                    pass_reasons.append("逻辑硬规则检查通过")
                if not unresolved_conflicts:
                    pass_reasons.append("规则一致性检查通过")
                if not llm_conflict_items:
                    pass_reasons.append("LLM一致性检查通过")
                if not timeline_conflicts:
                    pass_reasons.append("时间线检查通过")
                if self.critic_agent:
                    if critic_pass and isinstance(critic_score, (int, float)):
                        pass_reasons.append(f"毒舌认可({float(critic_score):.2f})")
                else:
                    pass_reasons.append("毒舌门控未启用")

                logging.info(
                    "quality_loop[Ch%s|Iter%s] retry_decision: pass_reasons_evaluated | %s",
                    chapter_num,
                    iteration,
                    {
                        "overall_score": overall_score,
                        "threshold": threshold,
                        "pass_reasons": pass_reasons,
                        "critic_pass": critic_pass,
                    },
                )

            score_event = {
                "event_type": "score_round",
                "chapter": chapter_num,
                "iteration": iteration,
                "raw_score": raw_score,
                "critic_score": critic_score,
                "final_score": overall_score,
                "threshold": threshold,
                "trigger_reasons": trigger_reasons,
                "critic_feedback": critic_feedback if critic_feedback else "",
                "guard_feedback": guard_feedback,
                "pass_reasons": pass_reasons,
                "llm_parse_failed": llm_parse_failed,
                "parse_failure_streak": parse_failure_streak,
            }
            self._last_round_score_info = {
                "chapter_num": chapter_num,
                "iteration": iteration,
                "raw_score": raw_score,
                "final_score": overall_score,
                "threshold": threshold,
                "trigger_reasons": trigger_reasons,
                "critic_feedback": critic_feedback if critic_feedback else "",
                "guard_feedback": guard_feedback,
                "pass_reasons": pass_reasons,
                "llm_parse_failed": llm_parse_failed,
                "parse_failure_streak": parse_failure_streak,
            }
            self._emit_progress(
                progress_callback,
                f"Chapter {chapter_num}: 评分轮次 {iteration + 1}",
                0.22 + (iteration * 0.05),
                score_event,
            )

            self.iteration_logs.append(
                {
                    "iteration": iteration,
                    "score": overall_score,
                    "details": scores,
                    "raw_score": raw_score,
                    "critic_score": critic_score,
                    "final_score": overall_score,
                    "trigger_reasons": trigger_reasons,
                    "critic_feedback": critic_feedback if critic_feedback else "",
                    "guard_feedback": guard_feedback,
                    "llm_parse_failed": llm_parse_failed,
                    "parse_failure_streak": parse_failure_streak,
                }
            )

            # Record low scores for learning
            if self.problem_learner and overall_score < threshold:
                self.problem_learner.record_low_score(chapter_num, scores, threshold=threshold - 1)

            # Update Best Version
            if not critic_pass:
                critic_consecutive_rejects += 1
            else:
                critic_consecutive_rejects = 0

            # Smooth critic pass: require 2 consecutive rejects before overriding a
            # previously-passed best version, to dampen score oscillation.
            critic_smoothed_pass = critic_pass
            if (
                not critic_pass
                and best_score >= threshold
                and critic_consecutive_rejects < 2
                and isinstance(critic_score, (int, float))
                and critic_score >= self.policy.critic_warning_floor
            ):
                critic_smoothed_pass = True
                logging.info(
                    "  [Iter %s] critic smoothed: single reject (%.1f) after pass, "
                    "treating as soft-pass to avoid oscillation",
                    iteration, critic_score,
                )

            # FIX-60: critic stagnation early-stop. If the critic has rejected
            # N consecutive iterations without improvement, stop the loop to
            # avoid wasting tokens on a chapter the LLM cannot fix via rewrite.
            # The best-effort content is returned with a clear status.
            _critic_stag_limit = getattr(self.policy, "critic_stagnation_limit", 5)
            if (
                critic_consecutive_rejects >= _critic_stag_limit
                and iteration > 0
            ):
                logging.warning(
                    f"\U0001f6ab Critic stagnation: {critic_consecutive_rejects} consecutive "
                    f"rejects (limit={_critic_stag_limit}). Stopping early to save tokens."
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: Critic Stagnation ({critic_consecutive_rejects} rejects)",
                    0.9,
                )
                break

            # FIX-SURG: accumulate convergence state from this iteration's
            # scores so the next rewrite's prompt carries forward what to
            # keep (strengths) and what to keep fixing (persistent fixes).
            # This breaks the fix-one-break-another oscillation where each
            # rewrite is blind to what the previous iteration already
            # achieved and regresses previously-fixed dimensions.
            _SURG_STRENGTH_THRESHOLD = 7.5
            _surg_exclude = {
                "字数", "综合评分", "评分模式",
                "题材维度", "题材综合分", "检测题材",
                "题材改进建议", "毒舌反馈",
            }
            for _surg_dim, _surg_val in scores.items():
                if _surg_dim in _surg_exclude or _surg_dim.startswith("_"):
                    continue
                if not isinstance(_surg_val, (int, float)):
                    continue
                if _surg_val >= _SURG_STRENGTH_THRESHOLD:
                    if _surg_dim not in self._preserved_strengths:
                        self._preserved_strengths.append(_surg_dim)
                    # A dim that reached strength is no longer a persistent fix
                    if _surg_dim in self._persistent_fixes:
                        self._persistent_fixes.remove(_surg_dim)
                else:
                    if _surg_dim not in self._persistent_fixes:
                        self._persistent_fixes.append(_surg_dim)

            # FIX-54: only promote to best_content when the critic accepts
            # (or the single-reject smoothing tolerates it). A version the
            # critic firmly rejects must not overwrite an accepted version;
            # when nothing has been accepted yet, keep the initial draft.
            _promote = critic_smoothed_pass
            if overall_score > best_score and _promote:
                best_score = overall_score
                best_content = current_content
                best_scores = scores
                regression_count = 0  # Reset regression count on new peak
                _plateau_count = 0  # FIX-PLATEAU: new peak resets plateau
                # FIX-95: record the trigger_reasons of the iteration
                # that PRODUCED this best_content so the post-loop gate
                # evaluates the finalized version, not a later discarded
                # (regressed) iteration.
                self._best_trigger_reasons = list(trigger_reasons)
            elif iteration > 0 and overall_score >= best_score - 0.3 and _promote:
                # Score is flat (within regression tolerance): prefer the latest
                # rewritten content because it accumulates consistency fixes
                # (term sanitization, conflict corrections) that the scalar score
                # may not capture. Only revert on genuine regression.
                best_content = current_content
                best_scores = scores
                # FIX-95 / FIX-FLAT-GATE: flat promotion updates
                # best_content, but we must NOT blindly clobber the
                # best version's gate trigger record. A flat-scored
                # iteration (within 0.3 of best) can introduce NEW
                # hard-gate conflicts that the scalar score does not
                # reflect — adopting them would make the post-loop gate
                # block a clean finalized version (ch3 regression:
                # clean 8.12 peak discarded because a flat-scored later
                # iteration with conflicts overwrote its triggers).
                # Keep the cleanest peak's triggers: only adopt the new
                # version's trigger_reasons when it has <= hard-gate
                # reasons than the current best.
                _cur_gate = [
                    r for r in (self._best_trigger_reasons or [])
                    if r in _ALL_HARD_GATE_REASONS
                ]
                _new_gate = [
                    r for r in trigger_reasons if r in _ALL_HARD_GATE_REASONS
                ]
                if len(_new_gate) <= len(_cur_gate):
                    self._best_trigger_reasons = list(trigger_reasons)
                if overall_score > best_score:
                    best_score = overall_score
            # FIX-91: When the critic rejects every iteration, _promote is
            # always False, so best_score never leaves its 0.0 initial value.
            # final_score then ends up 0.0 -> hard_rejected, discarding
            # chapters that actually scored 9.0+ as if they were garbage.
            # This negates FIX-89/90 entirely. Track the highest-scoring
            # version's SCORE separately so final_score reflects real quality,
            # while still keeping best_content as the initial draft (FIX-54's
            # intent: never finalize a critic-rejected version as "accepted").
            elif not _promote and overall_score > best_score:
                best_score = overall_score
                best_scores = scores
                # best_content intentionally NOT overwritten — the initial
                # draft is safer than a rejected rewrite.
            elif iteration > 0 and overall_score < best_score - 0.3:
                # Regression Detected
                regression_count += 1
                logging.warning(
                    f"  [Iter {iteration}] Regression detected ({overall_score} < {best_score}). Reverting to best version."
                )

                # Rollback to best
                current_content = best_content

                # FIX-I: Force targeted recovery on the NEXT iteration only, so the
                # loop does not destroy best_content with another full rewrite.
                # Root cause of 4.0->5.5->4.0 oscillation: the loop reverted to
                # a good version but then full-rewrote it again, re-introducing
                # the same problems. One-shot: structural-conflict full rewrites
                # are still allowed on subsequent iterations if needed.
                _force_targeted_next_iter = True
                logging.info(
                    f"  [Iter {iteration}] FIX-I: regression rollback -> forcing targeted recovery next iteration."
                )

                # 🆕 Fix 1.4: 差异化重试策略
                # 提升temperature增加探索空间
                self._retry_temperature_boost = min(0.3, self._retry_temperature_boost + 0.1)
                logging.info(
                    f"  [Iter {iteration}] 🎲 差异化策略: temperature_boost={self._retry_temperature_boost:.1f}, tried_dims={self._tried_dimensions}"
                )

                if regression_count >= 3:
                    logging.warning(
                        f"🛑 Stuck at local maximum ({best_score}) for 3 tries. Stopping early."
                    )
                    logging.info(
                        "quality_loop[Ch%s|Iter%s] retry_decision: regression_stuck_stop | %s",
                        chapter_num,
                        iteration,
                        {
                            "best_score": best_score,
                            "current_score": overall_score,
                            "regression_count": regression_count,
                        },
                    )
                    break

                # Skip the rest of this loop to "restart" from best state (effectively next iter)
                # But we need to increment iteration to avoid infinite loop
                iteration += 1
                continue

            # Stagnation Check (Small changes)
            # FIX-89: abs(score_delta) treats slow positive progress (+0.03/iter)
            # the same as zero progress. With aggressive stagnation settings
            # (threshold=0.08, count_limit=2), this causes the loop to stop
            # after just 2 iterations of slow improvement, capping chapters at
            # ~7.6 instead of allowing them to reach the 8.5 threshold.
            # Fix: only count stagnation when the score does NOT improve.
            if iteration > 0:
                score_delta = overall_score - previous_score
                is_improving = score_delta > 0
                is_flat = abs(score_delta) < self.policy.stagnation_threshold
                if is_flat and not is_improving:
                    stagnation_count += 1
                    logging.info(
                        f"  [Iter {iteration}] Stagnation (Delta: {score_delta:.2f}, Count: {stagnation_count})"
                    )
                    if stagnation_count >= self.policy.stagnation_count_limit:
                        logging.info(
                            f"Stagnation limit reached. Stopping. (Current: {overall_score})"
                        )
                        logging.info(
                            "quality_loop[Ch%s|Iter%s] retry_decision: stagnation_limit_stop | %s",
                            chapter_num,
                            iteration,
                            {
                                "overall_score": overall_score,
                                "stagnation_count": stagnation_count,
                                "score_delta": score_delta,
                            },
                        )
                        break
                else:
                    stagnation_count = 0
                    self._retry_temperature_boost = 0.0

            previous_score = overall_score

            # 2. Check Success
            # FIX-124-BYPASS: a draft that tripped the inflation guard had
            # every dimension >= 8.5 on the raw scale, i.e. it already met
            # the quality threshold before recalibration compressed the
            # composite to <= 8.0. Let it finalize when no real hard gate
            # blocks it; the independent critic gate stays as the safety
            # net. Without this, ceiling-level drafts (ch13 raw 8.28, DS
            # cross-score 8.0+) were mislabeled ~6.0 and burned max_iters.
            _guard_passed = bool(scores.get("_inflation_guard_applied"))
            if overall_score >= threshold or _guard_passed:
                hard_gate_blocked = self.consistency_hard_gate and (
                    "hard_gate_rule_conflict" in trigger_reasons
                    or "hard_gate_llm_consistency" in trigger_reasons
                )
                hard_gate_blocked = hard_gate_blocked or (
                    self.timeline_hard_gate and "hard_gate_timeline_conflict" in trigger_reasons
                )
                hard_gate_blocked = hard_gate_blocked or (
                    self.continuity_hard_gate and "hard_gate_chapter_continuity" in trigger_reasons
                )
                hard_gate_blocked = hard_gate_blocked or (
                    self.cultivation_hard_gate and "hard_gate_cultivation_jump" in trigger_reasons
                )
                hard_gate_blocked = hard_gate_blocked or (
                    getattr(self.policy, "resurrection_hard_gate", True)
                    and "hard_gate_character_resurrection" in trigger_reasons
                )
                hard_gate_blocked = hard_gate_blocked or (
                    self.word_count_hard_gate
                    and ("hard_gate_word_count_severe_overrun" in trigger_reasons
                        or "hard_gate_word_count_severe_underrun" in trigger_reasons)
                )
                hard_gate_blocked = hard_gate_blocked or (
                    self.romance_hard_gate
                    and ("hard_gate_romance_missing" in trigger_reasons
                        or "hard_gate_romance_gap" in trigger_reasons)
                )
                # FIX-55: critic rejection must block finalize-on-pass.
                # Without this, a chapter scoring >= threshold but firmly
                # rejected by the critic (critic_smoothed_pass=False) would
                # be finalized as "success" with potentially stale content.
                hard_gate_blocked = hard_gate_blocked or (
                    self.critic_hard_gate and not critic_smoothed_pass
                )
                if hard_gate_blocked:
                    logging.warning(
                        f"⛔ Chapter {chapter_num} 分数达标但触发一致性硬阻断，继续优化。"
                    )
                    logging.info(
                        "quality_loop[Ch%s|Iter%s] retry_decision: hard_gate_blocked | %s",
                        chapter_num,
                        iteration,
                        {
                            "overall_score": overall_score,
                            "threshold": threshold,
                            "trigger_reasons": trigger_reasons,
                        },
                    )
                else:
                    if critic_smoothed_pass:
                        logging.info(
                           f"✅ Chapter {chapter_num} reached quality standard ({overall_score} >= {threshold})"
                        )
                        self._emit_progress(
                            progress_callback,
                            f"Chapter {chapter_num}: Quality Met ({overall_score})",
                            0.9,
                        )

                        final_content = current_content
                    final_score = overall_score
                    final_score_details = dict(scores) if isinstance(scores, dict) else {}
                    # Use Chinese char count for logic
                    content_len = count_chapter_words(current_content)["chinese_chars"]

                    # Check Length - Compression（默认关闭，避免压缩引起评分下滑）
                    if self.policy.enable_compression and content_len > compress_threshold:
                        self._emit_progress(
                            progress_callback,
                            f"📦 Compressing: {content_len}->{target_word_count}...",
                            0.95,
                        )
                        logging.info(
                            f"📦 Chapter {chapter_num} too long ({content_len} > {compress_threshold}), compressing to ~{target_word_count}..."
                        )
                        compressed = self._compress_content(
                            current_content, chapter_num, target_word_count, progress_callback
                        )
                        compressed_len = (
                            count_chapter_words(compressed)["chinese_chars"] if compressed else 0
                        )

                        if compressed and compressed_len < content_len:
                            compressed_scores = self.analyzer.analyze_content(
                                compressed, chapter_num=chapter_num
                            )
                            compressed_score = _resolve_overall_score(compressed_scores)
                            if (
                                compressed_score
                                >= overall_score
                                - self.policy.word_count_adjust_score_tolerance
                                - 0.5
                            ):  # 扩宽容忍度 (+0.5)
                                final_content = compressed
                                final_score = compressed_score
                                final_score_details = (
                                    dict(compressed_scores)
                                    if isinstance(compressed_scores, dict)
                                    else {}
                                )
                                logging.info(
                                    f"✅ Compression success: {content_len} -> {compressed_len} (Score: {overall_score} -> {compressed_score})"
                                )
                                self._emit_progress(
                                    progress_callback,
                                    f"✅ Compressed: {content_len}->{compressed_len} (Sc:{overall_score}->{compressed_score})",
                                    0.98,
                                )

                                # 🆕 P2 修复：压缩后字数仍低于下限，触发再扩写
                                if compressed_len < expand_threshold and not skip_expand:
                                    logging.warning(
                                        f"⚠️ Compressed content ({compressed_len}) still below min ({expand_threshold}). Re-expanding..."
                                    )
                                    self._emit_progress(
                                        progress_callback,
                                        f"📝 Re-Expanding: {compressed_len}->{target_word_count}...",
                                        0.96,
                                    )
                                    re_expanded = self._expand_content(
                                        final_content,
                                        chapter_num,
                                        target_word_count,
                                        progress_callback,
                                    )
                                    re_expanded_len = (
                                        count_chapter_words(re_expanded)["chinese_chars"]
                                        if re_expanded
                                        else 0
                                    )
                                    if re_expanded and re_expanded_len >= expand_threshold:
                                        re_expanded_scores = self.analyzer.analyze_content(
                                            re_expanded, chapter_num=chapter_num
                                        )
                                        re_expanded_score = _resolve_overall_score(
                                            re_expanded_scores
                                        )
                                        if (
                                            re_expanded_score
                                            >= final_score
                                            - self.policy.word_count_adjust_score_tolerance
                                        ):
                                            final_content = re_expanded
                                            final_score = re_expanded_score
                                            final_score_details = (
                                                dict(re_expanded_scores)
                                                if isinstance(re_expanded_scores, dict)
                                                else {}
                                            )
                                            logging.info(
                                                f"✅ Re-Expansion success: {compressed_len} -> {re_expanded_len}"
                                            )
                                            self._emit_progress(
                                                progress_callback,
                                                f"✅ Re-Expanded: {compressed_len}->{re_expanded_len}",
                                                0.99,
                                            )
                            else:
                                logging.warning(
                                    f"⚠️ Compression degraded score too much, keeping original."
                                )
                                self._emit_progress(
                                    progress_callback,
                                    f"⚠️ Comp Rejected: Score dropped {overall_score}->{compressed_score}",
                                    0.98,
                                )
                        else:
                            logging.warning(f"⚠️ Compression failed, keeping original.")

                    # Check Length - Expansion（重新闘环时跳过，防止内容膨胀）
                    elif content_len < expand_threshold and not skip_expand:
                        self._emit_progress(
                            progress_callback,
                            f"📝 Expanding: {content_len}->{target_word_count}...",
                            0.95,
                        )
                        logging.info(
                            f"📝 Chapter {chapter_num} too short ({content_len} < {expand_threshold}), expanding to ~{target_word_count}..."
                        )
                        expanded = self._expand_content(
                            current_content, chapter_num, target_word_count, progress_callback
                        )
                        expanded_len = (
                            count_chapter_words(expanded)["chinese_chars"] if expanded else 0
                        )

                        if expanded and expanded_len > content_len:
                            expanded_scores = self.analyzer.analyze_content(
                                expanded, chapter_num=chapter_num
                            )
                            expanded_score = _resolve_overall_score(expanded_scores)
                            if (
                                expanded_score
                                >= overall_score - self.policy.word_count_adjust_score_tolerance
                            ):
                                final_content = expanded
                                final_score = expanded_score
                                final_score_details = (
                                    dict(expanded_scores)
                                    if isinstance(expanded_scores, dict)
                                    else {}
                                )
                                logging.info(
                                    f"✅ Expansion success: {content_len} -> {expanded_len} (Score: {overall_score} -> {expanded_score})"
                                )
                                self._emit_progress(
                                    progress_callback,
                                    f"✅ Expanded: {content_len}->{expanded_len} (Sc:{overall_score}->{expanded_score})",
                                    0.98,
                                )
                            else:
                                logging.warning(
                                    f"⚠️ Expansion degraded score too much, keeping original."
                                )
                                self._emit_progress(
                                    progress_callback,
                                    f"⚠️ Exp Rejected: Score dropped {overall_score}->{expanded_score}",
                                    0.98,
                                )
                        else:
                            logging.warning(f"⚠️ Expansion failed, keeping original.")

                    final_floor_reasons, final_dimension_scores = self._evaluate_final_score_floors(
                        final_score_details
                    )
                    self._post_loop_updates(
                        final_content, chapter_num, final_score, final_score_details, iteration
                    )
                    if final_floor_reasons:
                        logging.warning(
                            "⛔ Chapter %s reached threshold but failed final score floors: %s",
                            chapter_num,
                            ", ".join(final_floor_reasons),
                        )
                        return {
                            "content": final_content,
                            "final_score": final_score,
                            "iterations": iteration,
                            "status": "hard_gate_blocked",
                            "hard_gate_blocked": True,
                            "hard_gate_reasons": final_floor_reasons,
                            "final_dimension_scores": final_dimension_scores,
                            "parse_failure_guard_engaged": bool(parse_failure_guard_engaged),
                            "logs": self.iteration_logs,
                        }
                    return {
                        "content": final_content,
                        "final_score": final_score,
                        "iterations": iteration,
                        "status": "success",
                        "hard_gate_blocked": False,
                        "hard_gate_reasons": [],
                        "final_dimension_scores": final_dimension_scores,
                        "parse_failure_guard_engaged": bool(parse_failure_guard_engaged),
                        "logs": self.iteration_logs,
                    }

            # FIX-PLATEAU: catch score plateau that regression_count (>0.3 drop),
            # no_change_streak (identical content) and stagnation (flat current)
            # all miss: oscillation inside the 0.3 band, e.g. 8.28->8.03->8.28.
            # When best_score hits no new peak for 3 consecutive iterations the
            # LLM has reached its ceiling for this chapter. Accept best and stop;
            # this never accepts a worse version than the current best.
            _plateau_count += 1
            if _plateau_count >= 4 and best_score > 0:
                logging.info(
                    f"\U0001f6a9 Chapter {chapter_num} score plateau: best {best_score} "
                    f"unchanged for {_plateau_count} iters. Accepting best version."
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: 已达能力上限，采纳最优版本 ({best_score})",
                    0.62,
                )
                break

            if iteration >= max_iterations:
                logging.warning(
                    f"⚠️ Chapter {chapter_num} reached max iterations ({max_iterations}). Returning best version ({best_score})."
                )
                break

            # 3. Generate Improvement Plan
            improvement_plan = self._generate_improvement_plan(scores, current_content, chapter_num)

            # 🆕 显示最弱维度（帮助诊断优化焦点）
            # 使用与 DIMENSION_WEIGHTS 对齐的实际维度名，非废弃的旧评分维度名
            from chapter_quality_analyzer import DIMENSION_WEIGHTS as _SCORING_DIMS

            dims_to_check = [d for d, w in _SCORING_DIMS.items() if w > 0]
            weak_dims = {
                d: scores.get(d, 10)
                for d in dims_to_check
                if isinstance(scores.get(d), (int, float)) and scores.get(d, 10) < 8.0
            }
            weakest = None
            if weak_dims and progress_callback:
                weakest = min(weak_dims, key=weak_dims.get)
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: 弱项={weakest}({weak_dims[weakest]:.1f})",
                    0.28 + (iteration * 0.05),
                )

            # 停滞熔断：同一最弱维度连续3轮不变时，禁止继续全量重写，改为定向修复
            if weakest is not None:
                if weakest == weakest_dim_last:
                    weakest_dim_streak += 1
                else:
                    weakest_dim_last = weakest
                    weakest_dim_streak = 1
                if weakest_dim_streak >= 3:
                    force_targeted_recovery = True
                    logging.info(
                        f"  [Iter {iteration}] 🛑 弱项停滞熔断触发: '{weakest}' 连续{weakest_dim_streak}轮，切换到定向修复模式。"
                    )
                    logging.info(
                        "quality_loop[Ch%s|Iter%s] retry_decision: weakest_dim_stagnation_fuse | %s",
                        chapter_num,
                        iteration,
                        {
                            "weakest_dim": weakest,
                            "streak": weakest_dim_streak,
                            "weak_dims": {k: round(v, 2) for k, v in weak_dims.items()}
                            if weak_dims
                            else {},
                        },
                    )
                    self._emit_progress(
                        progress_callback,
                        f"Chapter {chapter_num}: 停滞熔断(弱项={weakest})",
                        0.29 + (iteration * 0.05),
                    )

            # 4. Graded Optimization Strategy
            severe_threshold = threshold - self.policy.severe_threshold_offset

            if overall_score < severe_threshold:
                low_score_rewrite_count += 1
            else:
                low_score_rewrite_count = 0

            # Structural conflicts (dead char resurrection, timeline paradox, etc.)
            # require Full Rewrite, not targeted edits.
            has_structural_conflict = any(
                r in trigger_reasons
                for r in (
                    "hard_gate_rule_conflict",
                    "hard_gate_llm_consistency",
                    "hard_gate_timeline_conflict",
                    "hard_gate_chapter_continuity",
                    "hard_gate_cultivation_jump",
                    "hard_gate_character_resurrection",
                "hard_gate_word_count_severe_overrun",
                "hard_gate_word_count_severe_underrun",
                "hard_gate_romance_missing",
                "hard_gate_romance_gap",
                )
            )
            _allow_full_rewrite = (
                overall_score < severe_threshold and low_score_rewrite_count <= 2
            ) or (
                has_structural_conflict and structural_conflict_rewrite_count < 3
            )
            # FIX: _pre_prose_rewrite must be defined on EVERY path through
            # the rewrite/optimize branch. The Full-Rewrite path (below) did
            # not set it, so the post-rewrite content-changed check raised
            # UnboundLocalError whenever a full rewrite did not shrink below
            # 70% (the common case) -- crashing Stage 2. Capture pre-rewrite
            # content here; the targeted path re-captures it after style
            # polish at its own assignment site.
            _pre_prose_rewrite = current_content
            if (
                _allow_full_rewrite
                and not llm_parse_failed
                and not force_targeted_recovery
            ):
                if has_structural_conflict:
                    structural_conflict_rewrite_count += 1
                # Severe Issue or Structural Conflict -> Full Rewrite（仅前两次，后续改定向修复避免震荡）
                logging.info(
                    f"  [Iter {iteration}] Score Low ({overall_score}<{severe_threshold}), executing **Full Rewrite**..."
                )
                logging.info(
                    "quality_loop[Ch%s|Iter%s] retry_decision: full_rewrite_path | %s",
                    chapter_num,
                    iteration,
                    {
                        "overall_score": overall_score,
                        "severe_threshold": severe_threshold,
                        "low_score_rewrite_count": low_score_rewrite_count,
                    },
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: Low Score ({overall_score}), Rewriting...",
                    0.3 + (iteration * 0.05),
                )
                new_content = self._rewrite_chapter(
                    current_content,
                    improvement_plan,
                    min_word_count,
                    target_word_count,
                    compress_threshold,
                    critic_directive=critic_feedback if critic_feedback else "",
                )
            else:
                # Moderate Issue -> Targeted Optimization + Polishing
                if overall_score < severe_threshold and llm_parse_failed:
                    logging.warning(
                        f"  [Iter {iteration}] LLM评分解析失败回退，避免误杀：跳过 Full Rewrite，改为 Targeted Recovery。"
                    )
                    logging.info(
                        "quality_loop[Ch%s|Iter%s] retry_decision: llm_parse_failed_fallback | %s",
                        chapter_num,
                        iteration,
                        {
                            "overall_score": overall_score,
                            "severe_threshold": severe_threshold,
                            "llm_parse_failed": True,
                        },
                    )
                    self._emit_progress(
                        progress_callback,
                        f"Chapter {chapter_num}: 评分回退，改定向修复...",
                        0.3 + (iteration * 0.05),
                    )
                elif overall_score < severe_threshold:
                    logging.info(
                        f"  [Iter {iteration}] Low-score stagnation detected (count={low_score_rewrite_count}), "
                        f"switching to **Targeted Recovery**."
                    )
                    logging.info(
                        "quality_loop[Ch%s|Iter%s] retry_decision: low_score_stagnation | %s",
                        chapter_num,
                        iteration,
                        {
                            "overall_score": overall_score,
                            "severe_threshold": severe_threshold,
                            "low_score_rewrite_count": low_score_rewrite_count,
                            "force_targeted_recovery": force_targeted_recovery,
                        },
                    )
                    self._emit_progress(
                        progress_callback,
                        f"Chapter {chapter_num}: Low Score Stagnating, Targeted Recovery...",
                        0.3 + (iteration * 0.05),
                    )
                logging.info(
                    f"  [Iter {iteration}] Score Okay ({overall_score}>={severe_threshold}), executing **Targeted Optimization**..."
                )
                self._emit_progress(
                    progress_callback,
                    f"Chapter {chapter_num}: Optimizing ({overall_score})...",
                    0.3 + (iteration * 0.05),
                )

                weak_dimensions = []
                for dim in [
                    "剧情连贯性",
                    "角色一致性",
                    "写作质量",
                    "情感张力",
                    "系统机制",
                    "架构遵循度",
                    "设定遵循度",
                ]:
                    dim_value = scores.get(dim)
                    if dim_value is not None and isinstance(dim_value, (int, float)):
                        if float(dim_value) < 7.5:
                            weak_dimensions.append(dim)

                genre_hints = scores.get("题材改进建议", [])
                if isinstance(genre_hints, list):
                    for hint in genre_hints:
                        if isinstance(hint, str) and "【" in hint and "】" in hint:
                            try:
                                dim_name = hint.split("【")[1].split("】")[0]
                                weak_dimensions.append(dim_name)
                            except (IndexError, ValueError):
                                pass

                if "写作质量" in weak_dimensions:
                    _polish_adapter = self.polish_adapter or self.llm_adapter
                    try:
                        from novel_generator.style_polisher import polish_chapter_style
                        from prompts.style_exemplars import STYLE_EXEMPLARS as _STYLE_EXEMPLARS

                        _guardrail_for_polish = self._build_guardrail_block()
                        _purity_for_polish = NARRATIVE_PURITY_INSTRUCTION
                        _polished = polish_chapter_style(
                            current_content, _polish_adapter,
                            guardrail_brief=_guardrail_for_polish,
                            narrative_purity_instruction=_purity_for_polish,
                            quality_target=_STYLE_EXEMPLARS,
                        )
                        if _polished and len(_polished) >= len(current_content) * 0.7:
                            logging.info(
                                "  [Iter %s] style_polisher: %d→%d chars",
                                iteration, len(current_content), len(_polished),
                            )
                            current_content = _polished
                    except Exception as _e:
                        logging.warning("文笔润色跳过: %s", _e)

                # R22: passage-level prose-tic rewrite BEFORE the
                # whole-chapter optimize. GLM truncates whole-chapter
                # outputs at ~5000 chars, so _targeted_optimize silently
                # fails on long chapters. This surgically rewrites only
                # tic-laden sentences (short, within GLM budget).
                _pre_prose_rewrite = current_content
                current_content = self._targeted_prose_rewrite(current_content)
                optimized_content = self._targeted_optimize(
                    current_content, improvement_plan, weak_dimensions,
                    critic_directive=critic_feedback if critic_feedback else "",
                )

                logging.info(f"  [Iter {iteration}] Polishing content...")
                new_content = self._polish_content(optimized_content)

            # Sanity Check
            if len(new_content) < len(current_content) * 0.7:
                logging.warning(
                    f"  [Iter {iteration}] Content length dropped suspicious amount, discarding change."
                )
                logging.info(
                    "quality_loop[Ch%s|Iter%s] retry_decision: content_shrink_discarded | %s",
                    chapter_num,
                    iteration,
                    {
                        "new_len": len(new_content),
                        "old_len": len(current_content),
                        "ratio": round(len(new_content) / max(len(current_content), 1), 3),
                    },
                )
                # We revert to current_content (which is best_content if we just rolled back, or prev content)
                # Effectively we waste an iteration but save quality.
                # FIX 38: count toward no_change_streak so the no-change-break
                # (no_change_streak >= 3) terminates the loop after 3 wasted
                # iterations, instead of burning 5 via stagnation_count.
                no_change_streak += 1
                # FIX 38: escalate to targeted recovery on the next pass so
                # we do not ask the same LLM for another full rewrite (which
                # would likely shrink again). Targeted optimize preserves length.
                force_targeted_recovery = True
                if no_change_streak >= 3:
                    logging.warning(
                        f"\u8fde\u7eed{no_change_streak}\u6b21\u91cd\u5199\u5185\u5bb9\u8fc7\u77ed\u88ab\u4e22\u5f03\uff0cLLM\u53ef\u80fd\u65e0\u6cd5\u4fdd\u6301\u957f\u5ea6\uff0c\u63d0\u524d\u9000\u51fa\u3002"
                    )
                    break
            else:
                # 🆕 内容变化检测（同时输出到控制台和UI）
                content_changed = new_content != _pre_prose_rewrite
                if not content_changed:
                    logging.warning(f"  [Iter {iteration}] ⚠️ 优化后内容无变化！")
                    no_change_streak += 1
                    if no_change_streak >= 4:
                        logging.warning(f"连续{no_change_streak}次优化无变化，LLM可能卡死，提前退出。")
                        break
                    self._emit_progress(
                        progress_callback,
                        f"Chapter {chapter_num}: ⚠️ 内容无变化",
                        0.35 + (iteration * 0.05),
                    )
                else:
                    no_change_streak = 0
                    # 计算变化率
                    change_ratio = 1 - (
                        sum(1 for a, b in zip(new_content[:1000], current_content[:1000]) if a == b)
                        / min(len(new_content[:1000]), len(current_content[:1000]), 1000)
                    )
                    logging.info(f"  [Iter {iteration}] 内容变化率: {change_ratio:.1%}")
                    self._emit_progress(
                        progress_callback,
                        f"Chapter {chapter_num}: 变化率 {change_ratio:.0%}",
                        0.35 + (iteration * 0.05),
                    )
                current_content = new_content

                # Round-20c: growth ceiling. Iterative expansion can
                # accumulate into 2-4x target chapters. Flag + penalize
                # so bloated versions don't win on score alone.
                _new_wc = count_chapter_words(new_content)["chinese_chars"]
                if _new_wc > compress_threshold:
                    logging.warning(
                        f"  [Iter {iteration}] ⚠️ 内容超长 {_new_wc}>{compress_threshold}"
                        f"（上限{compress_threshold}，目标{target_word_count}），"
                        "本轮纳入降权考量，避免膨胀版本胜出。"
                    )
                    # Inject a length-penalty signal so the best-version
                    # selection treats overshoot as a negative.
                    scores["_length_overshoot"] = (
                        f"超长{_new_wc}字（上限{compress_threshold}）"
                    )
                    persistent_feedback["_length_overshoot"] = scores["_length_overshoot"]
                    trigger_reasons.append("length_overshoot")

            # 🆕 Fix 1.1: 一致性修复效果二次验证
            if self.consistency_checker:
                remaining_conflicts = self.consistency_checker.check_consistency(
                    current_content, chapter_num
                )
                if remaining_conflicts:
                    conflict_msgs = [c["message"] for c in remaining_conflicts[:3]]
                    logging.warning(
                        f"  [Iter {iteration}] ⚠️ 优化后仍存在 {len(remaining_conflicts)} 个一致性问题: {conflict_msgs}"
                    )
                    # 将未解决的矛盾注入到 scores 中，确保下一轮优化重点关注
                    scores["_unresolved_conflicts"] = remaining_conflicts
                    persistent_feedback["_unresolved_conflicts"] = remaining_conflicts
                    self._current_unresolved_conflicts = list(remaining_conflicts)
                else:
                    scores.pop("_unresolved_conflicts", None)
                    persistent_feedback.pop("_unresolved_conflicts", None)
                    self._current_unresolved_conflicts = []
                    logging.info(f"  [Iter {iteration}] ✅ 一致性问题已全部修正")

            # 🆕 敏感内容过滤检查
            if self.safety_filter:
                safety_result = self.safety_filter.check_content(current_content)
                if safety_result.get("risk_level", "safe") == "high":
                    logging.warning(
                        f"  [Iter {iteration}] 🛡️ 检测到高风险内容: {safety_result.get('issues', [])[:3]}"
                    )
                    scores["_safety_issues"] = safety_result.get("issues", [])
                    persistent_feedback["_safety_issues"] = safety_result.get("issues", [])
                else:
                    persistent_feedback.pop("_safety_issues", None)

            # 🆕 叙事模式重复检测（每轮检查，但仅记录警告，不阻塞）
            if self.pattern_detector and iteration == 0:  # 仅首次迭代检查，避免重复告警
                try:
                    pattern_issues = self.pattern_detector.check_pattern_repetition(
                        current_content, chapter_num
                    )
                    if pattern_issues:
                        scores["_pattern_issues"] = pattern_issues
                        persistent_feedback["_pattern_issues"] = pattern_issues
                        for pi in pattern_issues[:2]:
                            logging.warning(f"  [Iter {iteration}] 🔄 叙事模式告警: {pi}")
                    else:
                        persistent_feedback.pop("_pattern_issues", None)
                except (RuntimeError, ValueError, TypeError) as e:
                    logging.debug(f"叙事模式检测异常: {e}")

            iteration += 1
            self._current_iteration = iteration  # 🆕 更新迭代跟踪

        # Return Best Content
        final_content = best_content
        final_score = best_score
        final_score_details = dict(best_scores) if isinstance(best_scores, dict) else {}
        # FIX-100: Ensure final_content always uses Chinese curly quotes.
        # best_content may be the initial draft (set before per-iteration
        # quote normalization at line ~1347), or a rewrite that introduced
        # fresh ASCII quotes. Normalize once more here so all output chapters
        # are consistent regardless of the loop path.
        final_content = _normalize_quotes(final_content)
        content_len = count_chapter_words(final_content)["chinese_chars"]

        # Final Compression Check on Best Content（默认关闭）
        if self.policy.enable_compression and content_len > compress_threshold:
            self._emit_progress(
                progress_callback, f"📦 Final Compress: {content_len}->{target_word_count}", 1.0
            )
            logging.info(
                f"📦 Final check: Chapter {chapter_num} too long ({content_len}), compressing..."
            )
            compressed = self._compress_content(
                best_content, chapter_num, target_word_count, progress_callback
            )
            compressed_len = count_chapter_words(compressed)["chinese_chars"] if compressed else 0

            if compressed and compressed_len < content_len:
                compressed_scores = self.analyzer.analyze_content(
                    compressed, chapter_num=chapter_num
                )
                compressed_score = _resolve_overall_score(compressed_scores)
                if compressed_score >= best_score - self.policy.word_count_adjust_score_tolerance:
                    final_content = compressed
                    final_score = compressed_score
                    final_score_details = (
                        dict(compressed_scores) if isinstance(compressed_scores, dict) else {}
                    )
                    logging.info(f"✅ Final compression success: {content_len} -> {compressed_len}")
                    self._emit_progress(
                        progress_callback,
                        f"✅ Compressed: {content_len}->{compressed_len} (Sc:{best_score}->{compressed_score})",
                        1.0,
                    )
                else:
                    logging.warning(
                        f"⚠️ Final compression degraded score too much, keeping original best."
                    )
                    self._emit_progress(
                        progress_callback,
                        f"⚠️ Comp Rejected: Score dropped {best_score}->{compressed_score}",
                        1.0,
                    )
            else:
                logging.warning(f"⚠️ Final compression failed, keeping original best.")
        # Final Expansion Check on Best Content（重新闘环时跳过，防止内容膨胀）
        elif content_len < expand_threshold and not skip_expand:
            self._emit_progress(
                progress_callback, f"📝 Final Expand: {content_len}->{target_word_count}", 1.0
            )
            logging.info(
                f"📝 Final check: Chapter {chapter_num} too short ({content_len}), expanding..."
            )
            expanded = self._expand_content(
                best_content, chapter_num, target_word_count, progress_callback
            )
            expanded_len = count_chapter_words(expanded)["chinese_chars"] if expanded else 0

            if expanded and expanded_len > content_len:
                expanded_scores = self.analyzer.analyze_content(expanded, chapter_num=chapter_num)
                expanded_score = _resolve_overall_score(expanded_scores)

                if expanded_score >= best_score - self.policy.word_count_adjust_score_tolerance:
                    final_content = expanded
                    final_score = expanded_score
                    final_score_details = (
                        dict(expanded_scores) if isinstance(expanded_scores, dict) else {}
                    )
                    logging.info(f"✅ Final expansion success: {content_len} -> {expanded_len}")
                    self._emit_progress(
                        progress_callback,
                        f"✅ Expanded: {content_len}->{expanded_len} (Sc:{best_score}->{expanded_score})",
                        1.0,
                    )
                else:
                    logging.warning(
                        f"⚠️ 扩写后评分下降过多({best_score} -> {expanded_score})，保留原版"
                    )
                    self._emit_progress(
                        progress_callback,
                        f"⚠️ Exp Rejected: Score dropped {best_score}->{expanded_score}",
                        1.0,
                    )
            else:
                logging.warning(f"⚠️ 扩写失败或无效，保留原版")
        elif content_len < expand_threshold and skip_expand:
            logging.info(f"⏭️ Final check: 跳过扩写（skip_expand=True）")

        # FIX-98: Apply purity check to the final content. The expand/compress
        # paths re-score via analyze_content() which bypasses the purity clamp
        # (line ~1417). Without this, a chapter with 19 percentage violations
        # can record final_score=9.0+ and be finalized as high-quality.
        if NARRATIVE_PURITY_AVAILABLE:
            _final_purity = validate_narrative_purity(final_content)
            if not _final_purity.get("passed", True):
                _pct_count = _final_purity.get("total", 0)
                logging.warning(
                    "Chapter %s final content has %d purity violations — "
                    "clamping final_score from %.2f to 5.5",
                    chapter_num, _pct_count, final_score,
                )
                final_score = min(final_score, 5.5)
                if "final_purity_violations" not in final_score_details:
                    final_score_details = (
                        dict(final_score_details) if isinstance(final_score_details, dict) else {}
                    )
                    final_score_details["_final_purity_violations"] = (
                        _final_purity.get("violations", [])[:5]
                    )

        # FIX-126: Final vocabulary sanitizer pass. Runs on final_content
        # after compress/expand but before the score-floor eval, so the
        # score reflects cleaned content. Without this, a chapter whose
        # last compress/expand step injects tech vocabulary ships dirty.
        try:
            _final_sanitized, _final_tech_count = self._sanitize_external_track_terms(
                final_content
            )
            if _final_tech_count > 0:
                logging.info(
                    "quality_loop FIX-126 final sanitizer: %d tech terms cleaned",
                    _final_tech_count,
                )
            final_content = _final_sanitized
        except Exception as _sanit_err:
            logging.debug("FIX-126 final sanitizer skipped: %s", _sanit_err)

        final_floor_reasons, final_dimension_scores = self._evaluate_final_score_floors(
            final_score_details
        )
        # 🆕 闭环结束后：更新所有追踪器 & 记录统计
        self._post_loop_updates(
            final_content, chapter_num, final_score, final_score_details, iteration
        )
        last_reasons = []
        if self.iteration_logs:
            last_reasons = self.iteration_logs[-1].get("trigger_reasons", []) or []
        # FIX-95: final_content == best_content (set at line ~2941), so
        # the gate must evaluate the trigger_reasons of the iteration
        # that PRODUCED best_content. When _best_trigger_reasons is None
        # (no promotion happened — all iterations were critic-rejected or
        # regressed — best_content is the initial draft), fall back to
        # last_reasons so behavior is unchanged for that edge case.
        gate_reasons = (
            self._best_trigger_reasons
            if self._best_trigger_reasons is not None
            else last_reasons
        )
        hard_gate_reasons = [
            reason for reason in gate_reasons if reason in _ALL_HARD_GATE_REASONS
        ]
        for reason in final_floor_reasons:
            if reason not in hard_gate_reasons:
                hard_gate_reasons.append(reason)
        hard_gate_blocked = any(
            r in _ALL_HARD_GATE_REASONS for r in gate_reasons
        ) or bool(final_floor_reasons)
        # FIX-95: flat-promotion guard. When best_content was promoted
        # from a clean iteration but a later, discarded iteration logged
        # a hard-gate conflict, the chapter must NOT be blocked on the
        # discarded iteration's conflict — the finalized content is the
        # clean best version. Log the divergence for auditability.
        if (
            self._best_trigger_reasons is not None
            and not any(r in _ALL_HARD_GATE_REASONS for r in self._best_trigger_reasons)
            and any(r in _ALL_HARD_GATE_REASONS for r in last_reasons)
        ):
            logging.info(
                "quality_loop[Ch%s] FIX-95: best version clean, last iter had "
                "hard-gate conflict (%s) — gating on best version",
                chapter_num,
                [r for r in last_reasons if r in _ALL_HARD_GATE_REASONS],
            )
        # FIX-90: Do NOT block high-scoring chapters from finalization.
        # The old code blindly blocked any chapter whose LAST iteration
        # triggered a hard gate, even when the final score was 9.0+.
        # This caused ALL chapters to be marked "hard_gate_blocked" and
        # the P1-D defense in generation_handlers.py skipped finalization,
        # leaving chapters as unpolished drafts. The correct behavior:
        # if the final score exceeds the quality threshold, the chapter
        # IS good enough to finalize — the hard gate triggers were issues
        # the quality loop was actively trying to fix, not blockers.
        if hard_gate_blocked and final_score >= self.policy.default_quality_threshold:
            logging.info(
                "Chapter %s scored %.2f >= threshold %.2f despite hard gate triggers "
                "(%s) — allowing finalization",
                chapter_num,
                final_score,
                self.policy.default_quality_threshold,
                hard_gate_reasons,
            )
            hard_gate_blocked = False
            hard_gate_reasons = []
        final_status = "hard_gate_blocked" if hard_gate_blocked else "max_iterations_reached"

        # Penalize final_score when critic consistently rejected across all iterations
        if critic_consecutive_rejects >= 3 and final_score > self.policy.hard_reject_threshold:
            # FIX-65: Do NOT clamp the penalty to keep final_score above
            # hard_reject_threshold. The old clamp kept the score exactly at
            # 5.0 (the threshold), so the hard_rejected check below never
            # triggered, and the chapter was finalized as "max_iterations_
            # reached" despite the critic rejecting every single iteration.
            penalty = self.policy.critic_all_reject_penalty
            final_score -= penalty
            logging.error(
                f"⛔ Critic rejected {critic_consecutive_rejects} consecutive iterations. "
                f"Penalizing final_score by {penalty:.1f} -> {final_score:.2f}"
            )
            # When the critic rejected every iteration, the content has
            # structural problems the scalar scorer cannot detect. Block
            # finalization by forcing hard_gate_blocked so the P1-D defense
            # in generation_handlers.py skips the finalize step.
            if not hard_gate_blocked:
                hard_gate_blocked = True
                if "critic_all_iterations_rejected" not in hard_gate_reasons:
                    hard_gate_reasons.append("critic_all_iterations_rejected")
                final_status = "hard_gate_blocked"

        if (
            getattr(self.policy, "hard_reject_enabled", True)
            and final_score < getattr(self.policy, "hard_reject_threshold", 5.0)
        ):
            # 关键：分数低于硬拒绝阈值时必须标记为 hard_rejected，
            # 无论是否同时触发硬门控。否则批处理流程会把评分低于阈值的章节
            # 当作"通过"直接定稿，违背"迭代到达标为止"的质量目标。
            logging.error(
                f"Chapter final_score {final_score} < hard_reject_threshold "
                f"{getattr(self.policy, 'hard_reject_threshold', 5.0)} "
                f"(hard_gate_blocked={hard_gate_blocked}) — marking as hard_rejected"
            )
            final_status = "hard_rejected"

        # Round-13: final deterministic cleanup AFTER all LLM steps.
        # The polish step can re-introduce modern vocab that scoring
        # cleaned earlier. Run the lookups one last time on final_content.
        try:
            _fv, _fr = clean_modern_vocabulary(final_content)
            if _fr:
                final_content = _fv
                logging.info("quality_loop final modern_vocab_clean: %s", _fr)
            _fv2, _fr2 = cap_intensifier_frequency(final_content)
            if _fr2:
                final_content = _fv2
        except Exception as _cleanup_err:
            logging.debug("final modern-vocab cleanup skipped: %s", _cleanup_err)

        # 确定性 tic 修复：合并连续短句独立段（零 token 成本，防节奏 tic 堆叠）
        try:
            from novel_generator.tic_fixer import apply_deterministic_tic_fix
            final_content = apply_deterministic_tic_fix(final_content)
        except Exception as _tic_err:
            logging.debug("tic_fix skipped: %s", _tic_err)

        # FIX: beat-regression guard. The quality loop's Full Rewrite
        # re-paraphrases the whole chapter without the scene-split beat
        # discipline, so it can DROP the climax/foreshadow beats that
        # best-of-N (scene-split + BeatGuard) fought to land (evidence:
        # ch14 Full Rewrite lost 放射状物证 + 独裁执笔者台词). If final
        # drops more beats than the best-of-N initial draft, keep the
        # initial to preserve narrative integrity. Deterministic, no LLM.
        try:
            from novel_generator.blueprint_beat_guard import (
                extract_narrative_beats as _guard_beats,
                detect_missing_beats as _guard_missing,
            )
            _guard_bp_path = os.path.join(
                self.novel_path, "chapter_blueprints", f"chapter_{chapter_num}.txt"
            )
            if os.path.exists(_guard_bp_path) and final_content != normalized_initial_content:
                with open(_guard_bp_path, encoding="utf-8", errors="replace") as _gfh:
                    _guard_bp = _gfh.read()
                _guard_b = _guard_beats(_guard_bp)
                if _guard_b:
                    _init_missing = set(id(b) for b in _guard_missing(normalized_initial_content, _guard_b))
                    _fin_missing = set(id(b) for b in _guard_missing(final_content, _guard_b))
                    _regressed = _fin_missing - _init_missing
                    if _regressed and len(_fin_missing) > len(_init_missing):
                        logging.warning(
                            "quality_loop[Ch%s] beat_regression_guard: final "
                            "dropped %d beats the best-of-N draft had landed "
                            "(net missing %d>%d); keeping best-of-N initial "
                            "draft to preserve climax/foreshadow integrity",
                            chapter_num, len(_regressed),
                            len(_fin_missing), len(_init_missing),
                        )
                        final_content = normalized_initial_content
        except Exception as _beat_guard_err:
            logging.debug("beat-regression guard skipped: %s", _beat_guard_err)

        return {
            "content": final_content,
            "final_score": final_score,
            "iterations": iteration,
            "status": final_status,
            "hard_gate_blocked": hard_gate_blocked,
            "hard_gate_reasons": hard_gate_reasons,
            "final_dimension_scores": final_dimension_scores,
            "parse_failure_guard_engaged": bool(parse_failure_guard_engaged),
            "logs": self.iteration_logs,
        }

    def _load_no_mechanism_lock(self, chapter_num: int) -> str:
        """Read this chapter blueprint and return a no-mechanism
        lock prompt block when the blueprint says so.

        Mirrors chapter.py's _no_mechanism_lock so the quality loop
        carries the SAME hard constraint into every rewrite. Without
        this, _rewrite_chapter / _targeted_optimize lose the
        constraint and the LLM re-hallucinates a forbidden system.
        Returns '' when the chapter allows mechanisms.
        """
        try:
            bp_path = os.path.join(
                self.novel_path, "chapter_blueprints", f"chapter_{chapter_num}.txt"
            )
            if not os.path.exists(bp_path):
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
            logging.info(
                "quality_loop[Ch%s] 蓝图指定「前置伏笔章」，"
                "已加载前置伏笔锁定约束（禁止伪装系统面板/现代UI词）",
                chapter_num,
            )
            return FORESHADOW_LOCK_TEMPLATE.replace("__MECH_LINE__", mechanism_line)

        canonical = self._canonical_system_term or "天书系统"
        lock = (
            "【本章最高优先级硬约束·系统机制锁定（蓝图权威，零容忍）】\n"
            f"本章蓝图明确写明：「{mechanism_line}」。\n"
            "据此强制约束如下，任何一项轓反都视为生成失败：\n"
            "1. 本章不得出现任何「系统面板」「系统提示」「系统警告」"
            "「系统升级」「经验值结算」「综合判定更新」「XX系统·XXX」"
            "「经验值+XX」「经验池：XX/XX」「升级阈值：XX」「等级：XX阶」"
            "等结构化/数值化/面板化文字块，无论其以独立段落、项目符号、"
            "方括号标签还是行内嵌入形式出现。\n"
            "   上述禁令同样适用于任何变体名称——"
            "不得用「鉴史系统」「残石禁统」「XX禁统」「识源」「XX模组」"
            "等换名手法绕过面板禁令。\n"
            "   同样禁止将系统面板改写为散文隐喻来绕过——"
            "如「脑颅深处铜钟无声震颤」「系统便已嵌在她的认知里」"
            "「淡金色篆体悬在认知的边界上」等以感官描写包装的系统机制呈现。\n"
            "2. 本章不得为主角以外的任何角色（女主、配角、反派、NPC）"
            "创造、暗示或赋予任何「系统/面板/金手指/升级/经验值/等级/技能树」类机制。"
            "其他角色的所有判断、洞察、鉴定、考据、推理能力必须严格表现为："
            "肉眼观察、纸墨触感、经验积累、专业训练、工具辅助或世界观内的修行。\n"
            f"3. 本章主角的金手指（{canonical}）可以正常使用，"
            "但其反馈也必须完全消融进体感、动作或心理活动，"
            "不得独立成段、不得使用数值面板化表达。"
        )
        logging.info(
            "quality_loop[Ch%s] 蓝图指定「无新增机制」，"
            "已加载系统机制锁定约束（将注入重写与优化计划）",
            chapter_num,
        )
        return lock

    def _load_canonical_system_term(self) -> Optional[str]:
        """从架构文件抽取首选系统术语，用于闭环内一致性强制对齐。"""
        arch_text = self._read_project_text("Novel_architecture.txt")
        if not arch_text:
            return None

        terms = re.findall(
            r"(?<![A-Za-z0-9\u4e00-\u9fa5])([A-Za-z0-9\u4e00-\u9fa5·\-]{2,10}系统)(?![A-Za-z0-9\u4e00-\u9fa5])",
            arch_text,
        )
        ordered = []
        for t in terms:
            if t not in ordered and self._is_valid_system_term(t):
                ordered.append(t)
        if not ordered:
            return None
        for t in ordered:
            if t != "系统":
                return t
        return ordered[0]

    def _normalize_system_terms(self, content: str) -> Tuple[str, Optional[str], int]:
        """统一同章多系统命名，避免“金手指/系统命名不一致”硬闸。"""
        if not content:
            return content, None, 0
        terms = re.findall(
            r"(?<![A-Za-z0-9\u4e00-\u9fa5])([A-Za-z0-9\u4e00-\u9fa5·\-]{2,10}系统)(?![A-Za-z0-9\u4e00-\u9fa5])",
            content,
        )
        ordered = []
        for t in terms:
            if t not in ordered and self._is_valid_system_term(t):
                ordered.append(t)
        if len(ordered) <= 1:
            return content, ordered[0] if ordered else None, 0

        canonical = self._canonical_system_term
        if not canonical or canonical not in ordered:
            non_generic = [t for t in ordered if t != "系统"]
            canonical = non_generic[0] if non_generic else ordered[0]

        replaced = 0
        fixed = content
        for term in ordered:
            if term == canonical:
                continue
            cnt = len(re.findall(re.escape(term), fixed))
            if cnt > 0:
                fixed = re.sub(re.escape(term), canonical, fixed)
                replaced += cnt
        return fixed, canonical, replaced

    @staticmethod
    def _is_valid_system_term(term: str) -> bool:
        """过滤误提取的长短语，保留真正的“术语级系统名”"""
        if not term or "系统" not in term:
            return False
        t = term.strip()
        if len(t) < 2 or len(t) > 10:
            return False
        invalid_parts = (
            "直接",
            "构建",
            "循环",
            "经脉",
            "灵气",
            "一个",
            "在",
            "点击",
            "小型",
            "大型",
        )
        if any(p in t for p in invalid_parts):
            return False
        return True


    @staticmethod
    def _num_to_chinese_classical(n: float) -> str:
        """Convert 0-100 to classical fraction expression. FIX-97."""
        if n == 0:
            return "无"
        if n < 10:
            return "不足一成"
        if n >= 100:
            return "十成"
        n_int = round(n)
        cheng = n_int // 10
        remainder = n_int % 10
        chn = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五",
               6: "六", 7: "七", 8: "八", 9: "九"}
        if remainder == 0:
            return f"{chn.get(cheng, str(cheng))}成"
        return f"{chn.get(cheng, str(cheng))}成{chn.get(remainder, str(remainder))}"

    @staticmethod
    def _sanitize_external_track_terms(content: str) -> Tuple[str, int]:
        """清洗明显出戏的科技词，统一替换为仙侠语境术语。

        FIX-84: Removed cultivation-ambiguous replacements (脉冲/共振/频率/
        反馈/阈值/载体/置信度/活跃度/核心驱动/时间轴/维度/信号) that silently
        rewrote this novel's canonical cultivation vocabulary during the
        quality loop. Kept only unambiguous modern-tech/RPG-UI terms, in
        sync with the FIX-83 detection list.
        """
        if not content:
            return content, 0
        replacements = [
            (r"检测", "感应"),
            (r"校正", "梳理"),
            (r"程序", "法门"),
            (r"功德点", "功德"),
            (r"面板", "识海示现"),
            (r"下载", "承接"),
            (r"\bBug\b|\bbug\b", "隐患"),
            (r"CPU", "灵台"),
            (r"服务器", "阵枢"),
            (r"变量", "变数"),
            (r"模块", "窍穴"),
            (r"编码", "烙印"),
            (r"样本", "印证"),
            (r"百分比", "几分"),
            (r"生命值", "生机"),
            (r"算法", "推演之理"),
           (r"缓存", "蕴养"),
           (r"指令集", "符文序列"),
           (r"体表投影", "命门穴位"),
           (r"腰椎", "命门"),
           (r"物理现象", "天地异象"),
           (r"交叉验证", "反复推演"),
           (r"外化实验", "外放尝试"),
           (r"杀伤力评级", "凶险程度"),
           (r"情报层级", "情报等级"),
           (r"断层网络", "气脉断痕"),
           (r"数据流", "灵韵流转"),
           (r"微观粗糙度", "细微颗粒"),
           (r"粗糙度", "颗粒感"),
           (r"版本一致", "吻合无差"),
           (r"原始档", "母本原卷"),
           (r"匹配成功率", "契合之数"),
           (r"行为模式分析", "举止推断"),
           (r"物理撕裂", "蛮力撕扯"),
           (r"物理撕裂", "蛮力撕扯"),
           (r"切面", "断面"),
           (r"负荷数据", "负荷之数"),
           (r"都是数据", "皆是印证"),
           (r"系统替", "识源替"),
           (r"系统已经", "识源已经"),
           (r"系统标注", "识源标注"),
           # FIX-97b: game-UI system notice phrases the validator bans.
           (r"系统提示", "残石示现"),
           (r"系统震荡", "残石震荡"),
           (r"系统警告", "残石警示"),
           (r"系统备注", "残石注解"),
           (r"系统评级", "残石品鉴"),
            # FIX-10: modern UI vocabulary that leaked into ch1-style
            # foreshadow chapters disguised as classical prose.
            (r"光幕", "光影"),
            (r"提示音", "鸣响"),
            # FIX-131/FIX-HUD: HUD label vocabulary banned by
            # narrative_purity_validator. Replace with literary
            # equivalents so the prose reads as cultivation text.
            (r"宿主状态", "身躯之况"),
            (r"感知半径", "感知所及"),
            (r"灵韵负荷", "灵韵之重"),
            (r"危险评估", "凶险判断"),
            (r"任务追踪", "事绪跟进"),
        ]
        fixed = content
        total = 0
        for pat, rep in replacements:
            fixed, cnt = re.subn(pat, rep, fixed)
            total += cnt

        # FIX-RPG-PANEL-3: Block-based removal of ch28-style panel systems
        # (残石禁统 module headers + 叮—— sound effects + dozens of
        # "{label}：{value}" data rows + 符契术 spell-cast bars).
        # The line-prefix sweep below catches ch25-style standalone panel
        # lines, but ch28's panel grammar embeds data rows INSIDE panel
        # blocks. Enumerating every label is fragile; instead detect
        # panel BLOCKS structurally (sound / system-module header) and
        # remove all data rows within them until prose resumes.
        # Verified: ch28 final (70 validator violations -> 0, 129 panel
        # lines removed) and ch1-27 (zero false-positive removals).
        fixed, block_count = QualityLoopController._strip_rpg_panel_blocks(fixed)
        total += block_count

        # FIX-RPG-PANEL: Deterministic RPG system-panel block removal.
        # Root cause: GLM-5.2 hallucinates LitRPG-style "system panels" for
        # non-protagonist characters (e.g. "鉴史系统·主动触发" for 顾砚秋 in
        # ch25). Prose-level bans in the draft prompt are ignored by the LLM.
        # The quality loop wastes 9+ iterations trying to "古典化" panels that
        # must be structurally removed, not rewritten. Strip entire standalone
        # panel lines deterministically so the scorer sees clean narrative.
        _panel_line_prefixes = [
            r"经验值\s*[+\-=：:]\s*\d+",
            r"经验池\s*[：:]\s*\d+\s*/\s*\d+",
            r"经验池\s*(?:重置|结算|清零|更新)",
            r"升级进度\s*[：:]\s*\d+",
            r"基础经验值",
            r"精度加成经验值",
            r"连击加成经验值",
            r"校勘者经验池\b",
            r"鉴史系统[·•・—–-]",
            r"鉴史系统升级",
            r"系统升级中",
            r"系统升级完成",
            r"当前等级[：:]",
            r"目标等级[：:]",
            r"判定升级[：:]",
            r"距下一次系统升级",
            r"系统等级经验值",
            r"文本鉴定精度经验值",
            r"\d+\.?\d*\s*/\s*\d+\.?\d*\s*(?:经验值|经验)",
            # FIX-131/FIX-HUD: standalone HUD panel label lines.
            r"宿主状态\s*[：:]",
            r"感知半径\s*[：:]",
            r"灵韵负荷\s*[：:]",
            r"危险评估\s*[：:]",
            r"任务追踪(?:更新)?\s*[：:]?",
            r"协查资格\s*[：:]",
            r"残石灵波频率\s*[：:]",
            r"当前任务追踪\s*[：:]",
            r"线索(?:更新)?\s*[：:]",
        ]
        lines = fixed.split("\n")
        kept = []
        panel_count = 0
        for line in lines:
            stripped = line.strip()
            if not stripped:
                kept.append(line)
                continue
            is_panel = False
            for prefix in _panel_line_prefixes:
                if re.match(prefix, stripped):
                    is_panel = True
                    panel_count += 1
                    break
            if not is_panel:
                kept.append(line)
        if panel_count > 0:
            fixed = "\n".join(kept)
            # Collapse runs of 3+ blank lines (from removed panel blocks)
            fixed = re.sub(r"\n{3,}", "\n\n", fixed)
            total += panel_count

        # FIX-97: Deterministic percentage -> classical fraction conversion.
        # The LLM keeps emitting numeric percentages (57%, 75%) in system
        # panels despite explicit instructions to use classical expressions.
        # Rewrites cannot fix this reliably; convert deterministically instead.
        fixed, pct_count = re.subn(
            r"(\d+\.?\d*)\s*%",
            lambda m: QualityLoopController._num_to_chinese_classical(float(m.group(1))),
            fixed,
        )
        total += pct_count
        return fixed, total

    @staticmethod
    def _strip_rpg_panel_blocks(content: str) -> Tuple[str, int]:
        """Structurally remove ch28-style RPG system-panel blocks.

        Complements the line-prefix sweep in _sanitize_external_track_terms.
        That sweep catches ch25-style standalone panel lines (经验值+30,
        鉴史系统·X) but cannot enumerate every label inside ch28's panel
        grammar: the LLM hallucinated a full 残石禁统 system with ~50
        distinct module/data labels (溯源模组自动激活, 检测到宿主记忆断损,
        断损等级：不可逆, 匹配度：97.3%, 躯壳耐久度：↓19%, 符契术·补阙定墨印
        (第一道), 食文山魈·塌缩完成, ...). On ch28's final content the
        line-prefix sweep left 51/70 validator violations intact.

        Approach: detect a panel BLOCK by its unambiguous structural
        opener (叮—— sound, {name}禁统·X / {name}系统·X module header,
        符契术·X spell-cast bar, 精血催动中 status, 食文山魈·X species
        status), then drop every subsequent line until prose resumes
        (blank line, dialogue quote, pronoun, character name, narration
        opener, or a long line containing 。). PANEL_START patterns are
        unambiguous game-UI markers with no legitimate classical usage,
        so false-positive block entry is near-zero. PROSE_START is kept
        generous to minimize over-removal inside blocks.

        Verification: ch28 final (70 validator violations -> 0),
        ch1-27 (zero chars removed).
        """
        if not content:
            return content, 0
        panel_start = re.compile(
            r'^(?:'
            r'叮[—–-]+'
            r'|[\u4e00-\u9fff]{1,6}禁统[·•・—–-]'
            r'|[\u4e00-\u9fff]{1,6}系统[·••・—–-][\u4e00-\u9fff]{1,8}(?:自动)?(?:激活|触发|启动|判定)'
            r'|残石禁统'
            r'|符契术[·••・—–-]'
            r'|(?:本命)?精血催动中'
            r'|食文山魈[·••・—–-]'
            r')'
        )
        prose_start = re.compile(
            r'^(?:'
            r'[\u201c\u201d"\'"]'
            r'|他|她|它|我|你|您|这|那'
            r'|秦昭野|顾砚秋'
            r'|刻文|识海|残石[表内]面'
            r'|此时|此刻|忽然|突然|蓦地|蓦然|陡然|顿时|须臾|半晌|少顷|俄顷|俄而|瞬间|霎时|片刻|随即|紧接'
            r')'
        )
        kept: List[str] = []
        in_panel = False
        removed = 0
        for line in content.split('\n'):
            stripped = line.strip()
            if panel_start.match(stripped):
                in_panel = True
                removed += 1
                continue
            if in_panel:
                if not stripped:
                    in_panel = False
                    kept.append(line)
                    continue
                if prose_start.match(stripped):
                    in_panel = False
                    kept.append(line)
                    continue
                if len(stripped) > 60 and '。' in stripped:
                    in_panel = False
                    kept.append(line)
                    continue
                removed += 1
            else:
                kept.append(line)
        if removed == 0:
            return content, 0
        fixed = '\n'.join(kept)
        fixed = re.sub(r'\n{3,}', '\n\n', fixed)
        return fixed, removed

    @staticmethod
    def _check_logic_guard_issues(content: str) -> List[str]:
        """硬规则：重伤逻辑/反派行为可信度，未满足则强制进入修复。"""
        if not content:
            return []

        issues: List[str] = []
        # 1) 重伤逻辑：若出现严重伤势设定，必须体现痛感或行动受限
        # FIX-86: broadened marker lists (narrow lists caused false positives on
        # chapters that depicted injury with different vocabulary: 废了/麻木/无力),
        # and changed OR->AND so the guard fires only when NEITHER pain NOR
        # limited-action is depicted at all (truly missing), not when one
        # category happens to use unlisted vocabulary.
        severe_injury_markers = ("经脉寸断", "丹田破碎", "重伤", "半死", "废了修为")
        injury_context = any(m in content for m in severe_injury_markers)
        if injury_context:
            pain_markers = (
                "剧痛", "刺痛", "咳血", "冷汗", "痛得", "痉挛",
                # FIX-86: broadened pain vocabulary
                "钝痛", "隐痛", "抽痛", "撕裂", "灼痛", "疼",
                "痛楚", "苦痛", "抽搐", "颤抖", "颤", "虚汗",
                "汗", "扭曲", "苍白", "发白",
            )
            limited_action_markers = (
                "踉跄", "站不稳", "扶墙", "跪地", "几乎站立不住", "气息紊乱",
                # FIX-86: broadened limited-action vocabulary (multi-char only;
                # single chars like 碎/断/残 excluded — they appear inside the
                # severe-injury terms themselves and would self-satisfy).
                "废了", "麻木", "无力", "失灵", "动弹不得", "寸步难行",
                "抬不起", "提不起", "挪动", "爬行", "瘫倒", "瘸了",
            )
            if not any(m in content for m in pain_markers) and not any(
                m in content for m in limited_action_markers
            ):
                issues.append("重伤表现不足：缺少痛感/行动受限描写，伤势可信度不足")

        # 2) 反派行为：若反派已出场并冲突成立，至少要有实际动作/施压行为
        # 简化判定：出现“嘲讽+冲突”时，必须出现动作动词之一
        taunt_markers = ("废物", "找死", "认罪", "跪下", "嘲讽")
        conflict_hint = any(m in content for m in taunt_markers)
        action_markers = ("出手", "掐", "踢", "挥", "斩", "抓", "叫人", "传讯", "按住", "封锁")
        if conflict_hint and not any(m in content for m in action_markers):
            issues.append("反派行为过弱：仅嘴炮缺少实际动作，冲突压迫感不足")

        return issues

    def _check_reference_acceptance(
        self, content: str, chapter_num: int
    ) -> tuple[list[str], list[str]]:
        """参考池技法验收（架构1.5）：本章是否兑现了注入的参考技法。

        返回 (issues, applied_books)。issues 非空则触发修复回合。
        架构1.5反伪命中：凡引用参考池条目的章节，正文必须出现「代价」
        或「后果」之一，否则判为伪命中。
        """
        if not content or not getattr(self, "novel_path", ""):
            return [], []
        try:
            hit_log = ReferenceHitLog(self.novel_path)
            chapter_records = [
                r for r in hit_log.records if r.get("chapter") == chapter_num
            ]
            if not chapter_records:
                return [], []
            applied_books = [r["book"] for r in chapter_records]
            cost_markers = ("代价", "后果", "失去", "牺牲", "折损", "耗尽")
            has_cost = any(m in content for m in cost_markers)
            issues: list[str] = []
            if not has_cost:
                tag_list = "、".join(sorted({r.get("method_tag", "") for r in chapter_records}))
                issues.append(
                    "参考池技法验收未通过（架构1.5反伪命中）：本章注入了"
                    + "、".join(applied_books) + "（手法：" + tag_list + "），"
                    "但正文未兑现任何「代价/后果/失去」。技法不能只挂名不落地，"
                    "请补一个让读者感到分量感的代价或不可逆后果。"
                )
            return issues, applied_books
        except Exception:
            return [], []

    def _post_loop_updates(
        self,
        final_content: str,
        chapter_num: int,
        final_score: float,
        best_scores: Dict,
        iterations: int,
    ):
        """闭环结束后更新所有追踪器并记录统计"""

        # 0. 更新规则事实库（供跨章一致性检查使用）
        if self.consistency_checker:
            try:
                self.consistency_checker.update_facts(final_content, chapter_num)
            except (OSError, json.JSONDecodeError, RuntimeError, ValueError, TypeError) as e:
                logging.debug(f"一致性事实库更新异常: {e}")

        if self.timeline_manager:
            try:
                self.timeline_manager.update_timeline(final_content, chapter_num)
            except (OSError, json.JSONDecodeError, RuntimeError, ValueError, TypeError) as e:
                logging.debug(f"时间线账本更新异常: {e}")

        # 1. 记录生成统计 + 异常检测
        if self.stats_monitor:
            try:
                self.stats_monitor.record_chapter_stats(
                    chapter_num,
                    best_scores,
                    iterations,
                    "success"
                    if final_score >= self.policy.default_quality_threshold
                    else "best_effort",
                )
                anomalies = self.stats_monitor.detect_anomalies(chapter_num)
                for warning in anomalies:
                    logging.warning(f"📈 {warning}")
            except (OSError, json.JSONDecodeError, RuntimeError, ValueError, TypeError) as e:
                logging.debug(f"生成统计记录异常: {e}")

        # 2. 注册悬念 + 检测回收
        if self.hook_tracker:
            try:
                self.hook_tracker.register_hooks(final_content, chapter_num)
                resolved = self.hook_tracker.check_resolutions(final_content, chapter_num)
                stats = self.hook_tracker.get_stats()
                logging.info(
                    f"🎣 悬念状态: 开放{stats.get('open', 0)}, "
                    f"本章回收{resolved}, 回收率{stats.get('resolution_rate', 0):.0%}"
                )
            except (OSError, json.JSONDecodeError, RuntimeError, ValueError, TypeError) as e:
                logging.debug(f"悬念追踪更新异常: {e}")

        # 3. 更新叙事线程
        if self.thread_tracker:
            try:
                self.thread_tracker.update_threads(final_content, chapter_num)
                dormant = self.thread_tracker.get_dormant_threads(chapter_num)
                if dormant:
                    logging.info(
                        f"🧵 {len(dormant)}条叙事线休眠: "
                        f"{', '.join(d['name'] for d in dormant[:3])}"
                    )
            except Exception as e:
                logging.debug(f"叙事线程更新异常: {e}")

        # 4. 记录叙事模式
        if self.pattern_detector:
            try:
                self.pattern_detector.record_chapter_pattern(final_content, chapter_num)
            except Exception as e:
                logging.debug(f"叙事模式记录异常: {e}")

        # 5. 更新角色声音指纹
        if self.voice_tracker:
            try:
                self.voice_tracker.update_voice_db(final_content, chapter_num)
            except Exception as e:
                logging.debug(f"角色声音指纹更新异常: {e}")

    def _sample_chapter_segments(self, content: str, max_chars: int = 3000) -> str:
        """Sample beginning + middle + end of chapter for diagnosis prompt."""
        if not content or len(content) <= max_chars:
            return content
        per_segment = max_chars // 3
        total = len(content)
        beginning = content[:per_segment]
        mid_start = total // 2 - per_segment // 2
        middle = content[mid_start:mid_start + per_segment]
        ending = content[total - per_segment:]
        return beginning + "\n\n[以下为章节中段,前文已省略]\n\n" + middle + "\n\n[以下为章节尾段,中间已省略]\n\n" + ending

    def _generate_improvement_plan(self, scores: Dict, content: str, chapter_num: int = 0) -> str:
        """Generate specific improvement plan based on weak dimensions."""

        # 找出最低的维度（只专注1个）
        # 🔧 过滤掉非数值类型的维度
        exclude_keys = [
            "字数",
            "综合评分",
            "评分模式",
            "题材维度",
            "题材综合分",
            "检测题材",
            "题材改进建议",
            "_unresolved_conflicts",
            "_safety_issues",
            "_pattern_issues",
            "_timeline_conflicts",
            "毒舌反馈",
        ]
        dimensions = []
        for k, v in scores.items():
            if k not in exclude_keys and isinstance(v, (int, float)):
                dimensions.append(k)

        # 安全的排序：确保值是数值类型
        def safe_get_score(dim):
            val = scores.get(dim, 10)
            if isinstance(val, (int, float)):
                return float(val)
            return 10.0

        sorted_dims = sorted(dimensions, key=safe_get_score)

        # 🆕 Fix 1.4: 差异化重试 — 回退后避免重复优化同一维度
        weakest_dim = sorted_dims[0] if sorted_dims else "写作质量"
        if self._tried_dimensions and weakest_dim in self._tried_dimensions:
            # 尝试选择下一个未尝试过的弱维度
            for dim in sorted_dims:
                if dim not in self._tried_dimensions:
                    logging.info(f"  🎲 差异化策略: 跳过已尝试维度'{weakest_dim}', 切换到'{dim}'")
                    weakest_dim = dim
                    break
        self._tried_dimensions.append(weakest_dim)
        weakest_score = safe_get_score(weakest_dim)

        # 🆕 优先处理毒舌反馈 (Highest Priority)
        toxic_feedback = scores.get("毒舌反馈", "")
        if toxic_feedback:
            # 如果有毒舌反馈，直接覆盖最弱维度逻辑，因为这是S级门槛
            specific_instruction = (
                f"【🔥 S级紧急修正令】\n"
                f"毒舌读者已拒收本章！请立即针对以下批评进行整改（优先级最高）：\n"
                f"{toxic_feedback}\n\n"
                f"请无视其他次要问题，全力解决上述让读者'弃书'的毒点。如果说的是逻辑硬伤，必须修逻辑；如果说是水，必须删。"
            )
            weakest_dim = "读者体验(Critic)"  # 虚拟维度
        else:
            # 正常逻辑：量化优化指令映射
            quantified_instructions = {
                "情感张力": (
                    "1. **两难困境**：制造'不做会死，做了会痛'的选择，拒绝轻松破局。\n"
                    "2. **结尾钩子**：确保章节末尾100-200字内设置强力钩子（悬念式/反转式/危机降临式）。\n"
                    "3. **节奏控制**：高潮段落用短句（5-10字）加速，情感段落用长句铺陈。高潮之后必须有低谷。"
                ),
                "写作质量": (
                    "1. **展示代替讲述**：将'他很害怕'改为'他的手指不自觉地攥紧了衣角'。用动作和感官细节替代标签式形容词。\n"
                    "2. **动态运镜**：拒绝静态说明，使用'特写->全景->特写'的镜头切换语言。\n"
                    "3. **去形容词化**：删掉50%的形容词，改用动词和名词承载力量。"
                ),
                "角色一致性": (
                    "1. **行为一致性**：角色的每个行动必须符合已建立的人设，检查是否有OOC行为。\n"
                    "2. **对话潜台词**：让对话承载潜台词——角色说的话和真实想法之间的落差就是张力。\n"
                    "3. **角色声音区分**：让不同角色的说话方式有辨识度（口头禅、句式长度、用词习惯）。"
                ),
                "剧情连贯性": (
                    "1. **因果链条强化**：检查每一个事件是否有明确的前因后果，确保'危机->决策->行动->新危机'链条完整。\n"
                    "2. **伏笔回收**：检查前文埋设的伏笔是否自然回收，不留下未交代的悬念。\n"
                    "3. **蒙太奇转场**：用声音或视觉焦点作为场景切换锚点，取消生硬的'然后'、'接着'。"
                ),
                "系统机制": (
                    "【本章蓝图指定「无新增机制」】\n"
                    "1. **彻底删除所有系统/面板/经验值/等级/鉴定系统**："
                    "当前文本中出现的任何系统（如「鉴史系统」「残石系统」「XX系统」）、"
                    "面板行、经验值+、经验池、升级进度、综合判定更新等，"
                    "都是违背蓝图的幻觉，必须全部删除。\n"
                    "2. **转为传统手段**："
                    "将所有依赖系统的鉴定/判断/洞察改写为——"
                    "肉眼观察、纸墨触感、笔迹代差、编目体例、钒印序列、"
                    "经验积累、专业训练、工具辅助。这是人类学者的方法，不是系统的功能。\n"
                    "3. **主角例外**：主角既有的金手指可保留，但反馈必须消融进体感/动作/心理，禁止独立成段或面板化表达。"
                    "配角与非主角不得拥有任何系统/面板/金手指。"
                    if self._current_no_mechanism_lock
                    else (
                        "1. **机制与剧情化学反应**：系统/金手指设定必须推动剧情发展，不能是独立的数值面板。\n"
                        "2. **压迫感/爽感**：系统带来的资源约束或突破必须与角色处境紧密咬合。\n"
                        "3. **视觉化呈现**：用体感（掌心发烫、经脉震颤）传达系统反馈，禁止RPG式数值通知。"
                    )
                ),
                "设定遵循度": (
                    "1. **世界观咬合**：所用招式、物品必须符合该世界的底层规则（如五行、灵气体系）。\n"
                    "2. **术语统一**：禁用'系统/精神力/灵气'等通用词，使用本书专属术语（如三轨九术、天书残页）。\n"
                    "3. **设定视觉化**：将抽象设定转化为角色可感知的具象体验。"
                ),
                "架构遵循度": (
                    "1. **主线推进**：本章必须推进核心主线剧情，不能像独立短篇。\n"
                    "2. **前文承接**：检查是否承接前文遗留的冲突和关系变化，而非像新故事开局。\n"
                    "3. **蓝图匹配**：对照本章大纲，确保关键情节点都已覆盖。"
                ),
            }

            specific_instruction = quantified_instructions.get(
                weakest_dim, "请针对该维度进行深度优化，拒绝表面功夫。"
            )

        score_info = self._last_round_score_info or {}
        trigger_reasons = score_info.get("trigger_reasons", []) or ["score_below_threshold"]
        must_fix = []
        if weakest_dim and weakest_dim != "读者体验(Critic)":
            must_fix.append(f"{weakest_dim}必须提升到8.5以上")
        for dim_name, min_target in [
            ("情感张力", 8.0),
            ("角色一致性", 8.0),
            ("剧情连贯性", 8.0),
            ("架构遵循度", 8.0),
        ]:
            dim_score = safe_get_score(dim_name)
            if dim_score < min_target:
                must_fix.append(f"{dim_name}当前{dim_score:.1f}，需提升到{min_target}+")
        if not must_fix:
            must_fix.append("保持已达标维度不回退，并提升叙事张力")
        must_fix_text = "\n".join([f"- {item}" for item in must_fix[:6]])

        reason_text = (
            ", ".join([str(r) for r in trigger_reasons])
            if trigger_reasons
            else "score_below_threshold"
        )
        critic_feedback_text = score_info.get("critic_feedback", "")
        raw_score_val = _safe_cast(score_info.get("raw_score", 0), float, 0.0)
        final_score_val = _safe_cast(score_info.get("final_score", 0), float, 0.0)
        threshold_val = _safe_cast(score_info.get("threshold", 0), float, 0.0)
        iter_val = _safe_cast(score_info.get("iteration", 0), int, 0) + 1
        score_card = f"""
### 整改指令卡（必须逐条落实）
- 章节: 第{chapter_num}章
- 当前轮次: Iter {iter_val}
- 分数: raw={raw_score_val:.2f}, final={final_score_val:.2f}, target={threshold_val:.2f}
- 触发原因: {reason_text}
{f"- Critic反馈: {critic_feedback_text}" if critic_feedback_text else ""}

#### Must Fix 清单
{must_fix_text}

#### 禁改项
- 不得改变章节核心事件结论
- 不得破坏角色既有人设
- 不得删除关键伏笔/系统机制
"""

        # 【黄金三章·特权指令】Ch 1-3 必须执行的最高优先级优化

        # 检查一致性问题 (Fix 1.1: 含二次验证中残留的矛盾)
        consistency_warning = ""
        unresolved = scores.get("_unresolved_conflicts", [])
        if unresolved:
            conflict_msgs = [f"- ⚠️【未修正】{c['message']}" for c in unresolved[:3]]
            consistency_warning = (
                f"\n\n【🔴 一致性问题·二次验证未通过】以下矛盾在上一轮优化后仍然存在，本轮必须优先修正：\n"
                + "\n".join(conflict_msgs)
            )
        elif self.consistency_checker:
            conflicts = self.consistency_checker.check_consistency(content, chapter_num)
            if conflicts:
                conflict_msgs = [f"- {c['message']}" for c in conflicts[:3]]
                consistency_warning = f"\n\n【一致性问题】发现以下矛盾，必须修正：\n" + "\n".join(
                    conflict_msgs
                )

        # 🆕 敏感内容警告
        safety_warning = ""
        safety_issues = scores.get("_safety_issues", [])
        if safety_issues:
            safety_msgs = [f"- 🛡️ {issue}" for issue in safety_issues[:3]]
            safety_warning = f"\n\n【敏感内容警告】以下内容需要修改或软化：\n" + "\n".join(
                safety_msgs
            )

        # 🆕 信息密度警告
        density_warning = ""
        if self.density_checker:
            density_result = self.density_checker.analyze(content)
            if density_result.get("filler_ratio", 0) > 0.2:
                filler_segments = density_result.get("filler_segments", [])[:3]
                density_msgs = [f"- 📝 {seg}" for seg in filler_segments]
                density_warning = (
                    f"\n\n【注水检测】信息密度偏低({density_result.get('filler_ratio', 0):.0%}为填充内容)，请精简以下段落：\n"
                    + "\n".join(density_msgs)
                )
            # FIX-99b: Simile budget feedback is chapter-level, not paragraph-
            # level. Surface it even when filler_ratio is low so the LLM
            # gets actionable feedback to reduce simile count during rewrites.
            _simile_detail = None
            for _sk in ("明喻过密", "明喻偏多"):
                _items = density_result.get("details", {}).get(_sk)
                if _items:
                    _simile_detail = _items[0]
                    break
            if _simile_detail:
                density_warning += (
                    f"\n\n【明喻预算】{_simile_detail}"
                )

        # 🆕 角色声音一致性警告
        voice_warning = ""
        if self.voice_tracker:
            voice_issues = self.voice_tracker.check_voice_consistency(content, chapter_num)
            if voice_issues:
                voice_msgs = [f"- 🎙️ {issue}" for issue in voice_issues[:3]]
                voice_warning = (
                    f"\n\n【角色声音问题】以下角色的说话方式过于相似或偏离人设：\n"
                    + "\n".join(voice_msgs)
                )

        # 🆕 LLM 深度一致性审校警告
        llm_consistency_warning = ""
        llm_conflict_items = scores.get("_llm_conflict_items", [])
        if llm_conflict_items:
            # Use structured conflict items (already parsed by extract_conflict_items)
            # these are clean, actionable, and don't waste tokens on preamble.
            item_msgs = [f"- {item}" for item in llm_conflict_items[:5]]
            llm_consistency_warning = (
                "\n\n【LLM深度一致性审校·硬冲突】以下设定冲突必须在本次重写中逐条修复，"
                "否则章节将被一致性硬门控拦截：\n"
                + "\n".join(item_msgs)
            )
        else:
            llm_consistency_review = scores.get("_llm_consistency_review", "")
            if isinstance(llm_consistency_review, str) and llm_consistency_review.strip():
                lines = [line.strip() for line in llm_consistency_review.splitlines() if line.strip()]
                # Expand preview from 4 to 8 lines so later conflicts (cost, physics) are included
                preview = "\n".join([f"- {line}" for line in lines[:8]])
                llm_consistency_warning = (
                    "\n\n【LLM深度一致性审校】模型发现以下潜在跨章冲突，请优先修复：\n" + preview
                )

        timeline_warning = ""
        timeline_conflicts = scores.get("_timeline_conflicts", [])
        if timeline_conflicts:
            timeline_msgs = [f"- 🕒 {c.get('message', '')}" for c in timeline_conflicts[:3]]
            timeline_warning = (
                "\n\n【时间线冲突】检测到时序问题，请修正章节时间锚点并保持单调前进：\n"
                + "\n".join(timeline_msgs)
            )

        logic_warning = ""
        logic_issues = scores.get("_logic_guard_issues", [])
        if logic_issues:
            logic_msgs = [f"- ⚖️ {msg}" for msg in logic_issues[:3]]
            logic_warning = "\n\n【逻辑硬规则】以下问题不修复将持续触发拒收：\n" + "\n".join(
                logic_msgs
            )

        # 🆕 悬念提醒（来自 hook_tracker）
        hook_reminder = ""
        if self.hook_tracker:
            try:
                hook_reminder = self.hook_tracker.generate_reminder_prompt(chapter_num)
            except Exception as e:
                logging.debug(f"悬念提醒生成异常: {e}")

        # 🆕 叙事线程平衡提醒（来自 thread_tracker）
        thread_reminder = ""
        if self.thread_tracker:
            try:
                thread_reminder = self.thread_tracker.generate_balance_prompt(chapter_num)
            except Exception as e:
                logging.debug(f"叙事线程提醒生成异常: {e}")

        # 🆕 叙事模式重复警告（来自本轮评分中的检测结果）
        pattern_warning = ""
        pattern_issues = scores.get("_pattern_issues", [])
        if pattern_issues:
            pattern_msgs = [f"- 🔄 {pi}" for pi in pattern_issues[:2]]
            pattern_warning = (
                f"\n\n【叙事模式重复警告】本章叙事结构与近期章节过于相似：\n"
                + "\n".join(pattern_msgs)
            )



        # 🆕 文笔风格软信号（对话占比不足/高频词重复）
        style_issue_warning = ""
        _low_dlg = scores.get("_low_dialogue")
        if isinstance(_low_dlg, dict) and _low_dlg.get("ratio", 100) < 20:
            style_issue_warning += (
                f"\n\n【对话不足】当前对话占比仅{_low_dlg.get('ratio', 0):.1f}%（目标≥20%）。"
                f"请增加角色间的直接对话，用对话推进情节和揭示性格。"
            )
        elif isinstance(_low_dlg, str) and _low_dlg.strip():
            style_issue_warning += f"\n\n{_low_dlg}"
        _word_rep = scores.get("_word_repetition")
        if isinstance(_word_rep, dict) and _word_rep.get("overused"):
            _top = _word_rep["overused"]
            _rep_str = ", ".join(f"'{w}'x{c}" for w, c in _top[:5])
            style_issue_warning += (
                f"\n\n【高频词重复】{_rep_str}。请用不同的动作、感官或心理描写替代重复用词。"
            )
        elif isinstance(_word_rep, str) and _word_rep.strip():
            style_issue_warning += f"\n\n{_word_rep}"
        # FIX-56: crutch-word density warning
        _crutch = scores.get("_crutch_words")
        if isinstance(_crutch, dict) and _crutch:
            _crutch_str = ", ".join(f"'{w}'x{c}" for w, c in sorted(
                _crutch.items(), key=lambda x: -x[1])[:5])
            style_issue_warning += (
                f"\n\n【AI腔填充词】{_crutch_str}。"
                f"请用不同的动词、意象或省略来打破重复句式，拒绝模板化描写。"
            )
        # FIX-59: modern vocabulary warning
        _modern = scores.get("_modern_vocab")
        if isinstance(_modern, dict) and _modern:
            _modern_str = ", ".join(f"'{w}'x{c}" for w, c in sorted(
                _modern.items(), key=lambda x: -x[1])[:5])
            style_issue_warning += (
                f"\n\n【现代词汇入侵】{_modern_str}。"
                f"这些词在古典/仙侠语境中极度出戏，必须替换为题材化表达"
                f"（如：概率→七八成/十之八九；变量→变数/未知之数；效率→功效/速效）。"
            )
        # 获取评分返回的具体问题描述和建议
        problem_desc = scores.get("问题描述", "")
        fix_suggestion = scores.get("修改建议", "")

        problem_section = ""
        if problem_desc or fix_suggestion:
            problem_section = f"""
### Detect Problems
{problem_desc if problem_desc else "None"}

### Upgrade Suggestions
{fix_suggestion if fix_suggestion else "None"}
"""

        # 题材维度改进建议
        genre_hints_section = ""
        genre_hints = scores.get("题材改进建议", [])
        if genre_hints:
            hints_text = "\n".join(f"- {hint}" for hint in genre_hints)
            genre_hints_section = f"""

### Genre Enhancements (Genre: {scores.get("检测题材", "Unknown")})
{hints_text}
"""

        _guardrail_block = self._build_guardrail_block()
        prompt = f"""你是一位资深小说编辑。请对本章进行【精准优化诊断】。

### 最弱维度
{weakest_dim}（当前{weakest_score}分，目标8+分）


### Architecture Hard Constraints (suggestions must not violate these rules)
{_guardrail_block}

### 具体优化指令
{specific_instruction}
{score_card}
{problem_section}
{consistency_warning}
{llm_consistency_warning}
{timeline_warning}
{logic_warning}
{safety_warning}
{density_warning}
{voice_warning}
{hook_reminder}
{thread_reminder}
{pattern_warning}
        {style_issue_warning}
{genre_hints_section}

### 章节片段（三段采样）
{self._sample_chapter_segments(content, max_chars=6000)}...

### 输出要求
请提供具体的修改建议，包括：
1. 在哪里添加什么内容
2. 哪些对话或描写需要修改
3. 避免模糊笼统的建议，必须具体到段落和句子

请开始诊断："""
        try:
            result = self._invoke_with_boost(prompt)
            return clean_llm_output(result)
        except Exception as e:
            logging.error(f"[Diagnose] 第{self._current_chapter}章诊断LLM调用失败: {e}")
            return ""

    def _is_response_truncated(self, raw_response: str, expected_min_len: int) -> bool:
        """Detect whether the LLM response was truncated mid-output.

        The signature is: JSON parse fails + revised_text key present but its
        value is not properly closed + extracted content is significantly
        shorter than the original. Returns True only when all conditions hold.
        """
        if not raw_response or not raw_response.strip():
            return False
        source = raw_response.strip()

        try:
            json.loads(source)
            return False
        except (json.JSONDecodeError, ValueError):
            pass

        fenced = re.sub(r"^```\w*\n", "", source)
        fenced = re.sub(r"\n```$", "", fenced).strip()
        try:
            json.loads(fenced)
            return False
        except (json.JSONDecodeError, ValueError):
            pass

        quoted_match = re.search(
            r'"revised_text"\s*:\s*"((?:\\.|[^"\\])*)"', source, re.S
        )
        if quoted_match:
            return False

        if "revised_text" not in source:
            return False

        _extracted = extract_revised_text_payload(source)
        if not _extracted:
            return True
        if expected_min_len > 0 and len(_extracted) < expected_min_len * 0.8:
            return True

        return False

    def _continue_truncated_response(
        self, truncated_content: str, original_content: str
    ) -> str:
        """Ask the LLM (in plain prose, NOT JSON) to finish the chapter
        from where it was truncated. Switching to plain-prose continuation
        lets the model use its full output budget.

        FIX-CONFLICT-FEED-THROUGH: surface the consistency conflicts that
        caused this rewrite, so the recovered prose actually satisfies the
        hard gate. Without this, the continuation blindly continues and the
        gate re-triggers every iteration.
        """
        if not truncated_content:
            return ""

        _seam = truncated_content[-600:] if len(truncated_content) > 600 else truncated_content
        _orig_len = len(original_content)
        _remaining_estimate = max(800, _orig_len - len(truncated_content))

        _no_mech_lock = getattr(self, "_current_no_mechanism_lock", "") or ""

        # Build conflict feedback block from the latest consistency state.
        _llm_items = list(getattr(self, "_current_llm_conflict_items", []) or [])
        _unresolved = list(getattr(self, "_current_unresolved_conflicts", []) or [])
        _conflict_block = ""
        _conflict_lines = []
        for _it in _llm_items[:5]:
            _conflict_lines.append(f"- {_it}")
        for _c in _unresolved[:5]:
            if isinstance(_c, dict):
                _msg = _c.get("message") or _c.get("detail") or str(_c)
                _sev = _c.get("severity", "")
                _conflict_lines.append(f"- [{_sev}] {_msg}" if _sev else f"- {_msg}")
            else:
                _conflict_lines.append(f"- {_c}")
        if _conflict_lines:
            _conflict_block = (
                "\n\n【一致性硬冲突·必须在续写中兑现修复】以下冲突已经触发硬门控，"
                "请在续写过程中自然地落实每一条修复（可融入新写的场景、对话或心理活动），"
                "不要只是复述修复说明，要让正文本身满足这些要求：\n"
                + "\n".join(_conflict_lines)
                + "\n"
            )

        prompt = (
            "你之前正在重写一个小说章节，但输出在中途被截断了。"
            f"原文约{_orig_len}字，你已写了约{len(truncated_content)}字，"
            f"还需要约{_remaining_estimate}字才能完成。\n\n"
            "请从以下内容的结尾处**无缝续写**，完成剩余的章节正文。"
            "不要重复已写的内容，不要添加任何前言、解释、JSON标记或元数据。"
            "只输出续写的小说正文，直到本章自然结束。"
            + (_no_mech_lock if _no_mech_lock else "")
            + _conflict_block
            + f"\n\n【已写内容的末尾】\n{_seam}\n\n"
            "请从此处无缝续写："
        )

        try:
            result = self._invoke_with_boost(prompt)
            continued = clean_llm_output(result)
            if continued and len(continued.strip()) > 100:
                return continued.strip()
            return ""
        except Exception as e:
            logging.error(
                "quality_loop[Ch%s] 截断续写失败: %s",
                getattr(self, "_current_chapter", "?"), e,
            )
            return ""

    def _extract_revised_text(self, response: str) -> str:
        """从结构化回包中提取 revised_text；失败时回退清洗文本。"""
        # FIX-JSON-FIRST: try JSON extraction BEFORE clean_llm_output.
        # clean_llm_output's preamble heuristic can nuke legitimate chapter
        # bodies that start with a denylist prefix (e.g. "这是短章节正文"),
        # and returns '' for raw JSON. JSON extraction is lossless; once it
        # succeeds the payload IS the body, so clean with skip_preamble=True.
        extracted = extract_revised_text_payload(response)
        if isinstance(extracted, str) and len(extracted.strip()) > 100:
            return clean_llm_output(extracted, skip_preamble=True).strip()

        # FIX-PROSE-EXTRACT: marker-delimited prose (long chapters). The text
        # after the marker is already the body, so skip the preamble heuristic.
        for _marker in ("### 最终章节正文", "### Final Chapter Content"):
            if _marker in response:
                _after = response.split(_marker, 1)[1].strip()
                if len(_after) > 100:
                    return clean_llm_output(_after, skip_preamble=True).strip()

        cleaned = clean_llm_output(response)
        if not cleaned:
            return cleaned

        extracted_from_cleaned = extract_revised_text_payload(cleaned)
        if isinstance(extracted_from_cleaned, str) and len(extracted_from_cleaned.strip()) > 100:
            return clean_llm_output(extracted_from_cleaned, skip_preamble=True).strip()

        candidates = []
        if "{" in cleaned and "}" in cleaned:
            candidates.append(cleaned[cleaned.find("{") : cleaned.rfind("}") + 1])
        fence_pattern = re.compile(r"```(?:json)?\s*([\s\S]*?)```", re.IGNORECASE)
        for block in fence_pattern.findall(cleaned):
            block = block.strip()
            if "{" in block and "}" in block:
                candidates.append(block[block.find("{") : block.rfind("}") + 1])

        for candidate in candidates:
            try:
                obj = json.loads(candidate)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict):
                revised = obj.get("revised_text")
                if isinstance(revised, str) and len(revised.strip()) > 100:
                    return revised.strip()

        for marker in ["### 最终章节正文", "### Final Chapter Content"]:
           if marker in cleaned:
               return cleaned.split(marker, 1)[1].strip()
        return self._strip_freeform_preamble(cleaned)

    def _strip_freeform_preamble(self, cleaned: str) -> str:
        # FIX-45: When the LLM returns free-form text (no JSON payload, no
        # "### Final Chapter Content" marker), it may prepend editor analysis
        # or revision notes before the actual chapter body. Truncate to the
        # first chapter heading, but only when the body is at least as long
        # as the preamble (avoids stripping mid-narrative chapter refs).
        _heading = re.search(r"(?m)^#{0,3}\s*\*{0,2}\u7b2c\s*[\d\u4e00-\u9fff]+\s*\u7ae0", cleaned)
        if _heading:
            _body_start = _heading.start()
            _preamble = cleaned[:_body_start]
            _body = cleaned[_body_start:]
            if len(_body.strip()) >= len(_preamble.strip()):
                logging.debug(
                    "quality_loop[_extract_revised_text] stripped %d-char preamble before chapter heading",
                    len(_preamble),
                )
                return _body.strip()
        return cleaned

    @staticmethod
    def _text_change_rate(original: str, revised: str) -> float:
        """Accurate change rate via sequence similarity (LCS-based difflib).

        The old set-based proxy (len(set(a)&set(b))/len(a)) misjudged
        substantive but structure-preserving optimizations as 'destructive':
        a good edit that rewords descriptions using many different characters
        tanks the set-intersection metric (change_rate 0.86) even though
        SequenceMatcher similarity is 0.95 and ~90% of plot anchors survive --
        so the guard REJECTED the optimization and the quality loop could
        never lift a draft (final == best-of-N pick, every iteration 0%
        change). SequenceMatcher ratio measures actual sequence overlap, so a
        structure-preserving edit scores high similarity (low change) while a
        genuine destructive rewrite scores low. Returns 1-ratio.
        """
        if not original:
            return 0.0
        import difflib
        return 1.0 - difflib.SequenceMatcher(
            None, original, revised, autojunk=False
        ).ratio()

    @staticmethod
    def _split_ending_segment(content: str, ratio: float = 0.7) -> tuple[str, str]:
        """Split content into (head, tail) at the last paragraph boundary
        at or before `ratio` of the chapter. The climax resolution lives in
        the final ~30%, so only that segment needs rewriting; keeping the
        head verbatim avoids the text-seam (文本断层) a whole-chapter
        rewrite introduced. Falls back to (content, '') if too short.
        """
        text = str(content or "")
        if len(text) < 1200:
            return text, ""
        target = int(len(text) * max(0.5, min(0.85, ratio)))
        # paragraph boundary at or just before target; prefer blank-line split
        cut = text.rfind("\n", 0, target)
        if cut < int(len(text) * 0.4):
            cut = -1
        if cut < 0:
            # fall back to sentence boundary
            for _end in ("。", "！", "？"):
                _c = text.rfind(_end, int(len(text) * 0.5), target)
                if _c > cut:
                    cut = _c + 1
        if cut <= 0:
            cut = target
        return text[:cut], text[cut:].lstrip()

    def _fix_missing_beats(self, content: str, chapter_num: int) -> str:
        """One-shot: land any blueprint narrative beats the draft dropped.

        Empirical case (wxhyj ch13): drafts drift on the climax to an
        'easy out' (antagonist dismisses the lead, or antagonist helps
        the hero), dropping the blueprint-required payoff thread. The
        loop's regular rewrite is told to preserve plot and so cannot
        fix this. This pass explicitly permits adjusting the climax
        resolution so the required beats (climax payoff + foreshadow
        anchor) land, keeping the rest of the chapter intact. Routed
        through the dedicated rewrite adapter (DeepSeek) so long output
        is not truncated.
        """
        try:
            from novel_generator.blueprint_beat_guard import (
                extract_narrative_beats as _extract_beats,
                detect_missing_beats as _detect_missing_beats,
                missing_beat_summary as _beat_summary,
            )
            _bp_path = os.path.join(
                self.novel_path, "chapter_blueprints", f"chapter_{chapter_num}.txt"
            )
            if not os.path.exists(_bp_path):
                return content
            with open(_bp_path, encoding="utf-8") as _fh:
                _bp = _fh.read()
            _beats = _extract_beats(_bp)
            if not _beats:
                return content
            _missing = _detect_missing_beats(content, _beats)
            if not _missing:
                return content
            logging.warning(
                "quality_loop[Ch%s] narrative beats missing pre-loop: %s",
                chapter_num, _beat_summary(_missing),
            )
            self._current_chapter = chapter_num
            self._current_rewrite_content = content
            _miss_lines = []
            for _b in _missing:
                _miss_lines.append(f"- [{_b.label}] {_b.description[:200]}")
                if _b.key_tokens:
                    _miss_lines.append(
                        f"  正文必须原样出现（设定引线/后续连贯锚点，禁止意译替换）：{_b.key_tokens[:3]}"
                    )
            # Three framings to break the model out of a single easy-out.
            _framing_variants = [
                (
                    "你是网文编辑。下面这章正文遗漏了蓝图指定的关键叙事节点（高潮/伏笔）。\n"
                    "请在保留已有的人物、场景与大部分剧情的前提下，【调整高潮的解决方式】\n"
                    "让以下节点明确落地。注意：\n"
                    "- 反派不得'一句话全盘推翻'主角的发现，也不得主动放水/递线索/留门帮主角；\n"
                    "  反派应是独立压制者，主角的收获必须来自他自己的隐秘操作（如触碰残页感知气息）。\n"
                    "- 验收锚词是专有设定词，必须原样出现，不要为了文笔升华而替换。\n"
                ),
                (
                    "你是资深网文作者。这章的高潮写崩了——要么被反派一句话推翻，\n"
                    "要么反派放水帮忙。两种都是偷懒，都不是顶级网文的做法。\n"
                    "请按蓝图指定的高潮机制重写高潮段落：反派是独立压制者，寸步不让；\n"
                    "主角在被压制的同时，通过自己的隐秘操作（感知/触碰/暗中标记）拿到\n"
                    "蓝图指定的收获。验收锚词必须原样出现。\n"
                ),
                (
                    "重写本章高潮，使主角的收获完全来自他个人能力下的隐秘行动，\n"
                    "而非反派让步或反派失误。反派始终保持高位压制与独立判断。\n"
                    "蓝图要求的验收锚词必须原样落在正文中。\n"
                ),
            ]
            # Targeted rewrite: only the ending segment holds the climax
            # resolution. Rewriting just that segment (with the head as
            # verbatim context) keeps the mid-chapter confrontation intact
            # and avoids the text-seam a whole-chapter rewrite produced.
            _head, _tail = QualityLoopController._split_ending_segment(content)
            if not _tail:
                # chapter too short to split -> whole-chapter rewrite fallback
                _head, _tail = "", content
            _candidates: list = []
            for _variant in _framing_variants:
                _seg_prompt = (
                    _variant
                    + "\n### 本章必须落地的节点\n"
                    + "\n".join(_miss_lines)
                    + (
                        ("\n\n### 前文（保持原样，仅供衔接参考，禁止改写）\n" + _head + "\n")
                        if _head else ""
                    )
                    + "\n### 需要重写的收尾段落（高潮解决发生在这里）\n"
                    + _tail
                    + (
                        "\n\n### 输出要求\n"
                        "只输出【重写后的收尾段落】，不要重复前文，不要解释。"
                        if _head else
                        "\n\n### 输出要求\n直接输出补足节点后的完整章节正文，不要解释。"
                    )
                )
                try:
                    _seg_cand = self._invoke_rewrite(_seg_prompt)
                except Exception as _cand_err:
                    logging.warning(
                        "quality_loop[Ch%s] beat-fix candidate failed: %s",
                        chapter_num, _cand_err,
                    )
                    _seg_cand = ""
                # splice the rewritten segment back onto the head, then verify
                _cand = (_head + "\n" + _seg_cand) if (_head and _seg_cand) else _seg_cand
                if _cand and not _detect_missing_beats(_cand, _beats):
                    _candidates.append(_cand)
                    logging.info(
                        "quality_loop[Ch%s] beat-fix candidate %d/%d landed beats",
                        chapter_num, len(_candidates), len(_framing_variants),
                    )
            if not _candidates:
                logging.warning(
                    "quality_loop[Ch%s] beat-fix: 0/%d candidates passed beat gate",
                    chapter_num, len(_framing_variants),
                )
            elif len(_candidates) == 1:
                logging.info(
                    "quality_loop[Ch%s] beat-fix accepted sole passing candidate",
                    chapter_num,
                )
                return _candidates[0]
            else:
                # Multiple candidates pass the beat gate; pick the one with
                # the highest 架构遵循度 (the dimension that empirically
                # catches character-integrity drift like antagonist-helps,
                # which beat-token presence alone misses).
                _best, _best_arch = None, -1.0
                for _cand in _candidates:
                    try:
                        _sc = self.analyzer.analyze_content(_cand, chapter_num=chapter_num)
                        _arch = float(_sc.get("架构遵循度", _sc.get("architecture_adherence", 0.0)) or 0.0)
                    except Exception:
                        _arch = 0.0
                    if _arch > _best_arch:
                        _best_arch, _best = _arch, _cand
                logging.info(
                    "quality_loop[Ch%s] beat-fix best-of-%d: 架构遵循度=%.2f",
                    chapter_num, len(_candidates), _best_arch,
                )
                return _best
        except Exception as _err:
            logging.warning("quality_loop[Ch%s] beat-fix failed: %s", chapter_num, _err)
        return content

    def _rewrite_chapter(
        self, content: str, plan: str, min_limit: int, target: int, max_limit: int,
        critic_directive: str = "",
    ) -> str:
        """调用LLM根据优化方案重写章节"""

        current_len = count_chapter_words(content)["chinese_chars"]
        # Dynamic word count target
        if current_len > max_limit:
            _over_ratio = current_len / max_limit
            if _over_ratio >= 1.5:
                target_instruction = (
                    f"当前{current_len}字严重超长（上限{max_limit}字）。"
                    f"本轮修改要在解决编辑反馈的同时，把章节精简到{target}字左右——"
                    f"删除重复/车轱辘描写、合并冗余段落、砍掉原地打转的场景。"
                    f"注意：是删冗余而非砍剧情，目标长度{target}字，不要压缩过头。"
                )
            else:
                target_instruction = (
                    f"当前{current_len}字超出上限{max_limit}字，请在修改时精简至{target}字左右——"
                    f"删减冗余描写，保留核心情节。"
                )
        elif current_len < min_limit:
            target_instruction = f"当前{current_len}字偏短，建议适当扩充到{target}字左右。"
        else:
            target_instruction = (
                f"当前{current_len}字合适，请控制在{min_limit}~{max_limit}字范围内。"
            )

        _guardrail_block = self._build_guardrail_block()
        self._current_rewrite_content = content
        _continuity_block = self._build_continuity_context()
        _no_mech_lock = self._current_no_mechanism_lock or ""
        prompt = (
            "你是一位金牌网文作家。请根据编辑反馈对本章进行【精准修改】。\n\n"
            + (_no_mech_lock + "\n" if _no_mech_lock else "")
            + _guardrail_block
            + _continuity_block
            + "### 原章节\n"
            f"{content}\n\n"
            "### 修改反馈\n"
            f"{plan}\n\n"
            + (f"### 🔥 毒舌读者强制修复清单（必须逐条解决，否则视为未完成）\n{critic_directive}\n\n" if critic_directive else "")
            + f"{POSITIVE_QUALITY_STANDARDS}\n\n"  # 🆕 注入正面质量标准
            f"{LITERARY_STYLE_GUIDE}\n\n"  # 🆕 注入 S 级文笔范例
            f"{SUBTEXT_GUIDE}\n\n"  # 🆕 注入潜台词指南
            f"{TWO_TRACK_NARRATIVE_RULE}\n\n"  # 🆕 注入双轨叙事规则
            f"{CULTURAL_DEPTH_GUIDE}\n\n"  # 🆕 注入文化深度指南
            f"{NARRATIVE_PURITY_INSTRUCTION}\n\n"  # 🆕 注入叙事纯度约束（与草稿一致，防重写引入HUD词）
            f"{TIC_BAN_BRIEF}\n\n"  # 🆕 注入 tic 禁令，防重写引入句式 tic（ch13实测）
            "### 修改要求（升维模式）\n"
            "1. **严格保留原有剧情**：剧情走向必须一致，但表现手法要大幅升级。\n"
            "2. **展示而非讲述**：参考【文笔风格·动态范例】，彻底重写那些干瘪的叙述句。\n"
            f"3. **字数控制**：{target_instruction}\n"
            "4. **潜台词植入**：参考【潜台词指南】，确保每一句对话都有弦外之音。\n"
            "5. **输出格式**：必须返回 JSON 对象，字段为 revised_text/change_log/self_check。\n"
            "6. **🚨必须做出实质性/风格化修改**：不仅是改病句，而是要提升整章的文学质感！\n"
            f"7. **🚨字数红线**：revised_text 不得少于原文的90%（至少{int(current_len*0.9)}字）。禁止输出摘要、大纲或缩写版本。必须输出完整的章节正文。\n\n"
            "### 分步执行（High-Light Design）\n"
            "在输出最终文本前，请先设计本章的 3 个高光时刻：\n"
            "1. **视觉奇观点**（Visual Highlight）：设计一个极具冲击力的画面。\n"
            "2. **情感爆发点**（Emotional Highlight）：设计一个触动人心的瞬间。\n"
            "3. **逻辑反转点**（Logical Highlight）：设计一个意料之外情理之中的转折。\n\n"
            "请按以下JSON格式输出（不要额外解释）：\n"
            "{\n"
            '  "change_log": ["改动1", "改动2", "改动3"],\n'
            '  "self_check": [\n'
            '    "must_fix#1是否解决：是/否 + 证据",\n'
            '    "must_fix#2是否解决：是/否 + 证据"\n'
            "  ],\n"
            '  "revised_text": "完整章节正文"\n'
            "}\n\n"
            "请开始升维重写："
        )

        # FIX-PROSE-FORMAT: for long chapters, GLM-5.2 truncates JSON string
        # fields at ~5000 chars regardless of its 32K token budget. Prepend
        # a format override directing the LLM to use marker-delimited prose.
        if current_len > 6000:
            # FIX-7: also REPLACE the JSON instructions in the body,
            # not just prepend an override. A concrete JSON template
            # at the bottom overrides a top-level prepend due to LLM
            # recency bias — GLM-5.2 still emitted JSON and truncated.
            prompt = prompt.replace(
                "5. **输出格式**：必须返回 JSON 对象，字段为 revised_text/change_log/self_check。",
                "5. **输出格式**：纯散文标记格式（禁止JSON，JSON会截断长文）。",
            )
            prompt = prompt.replace(
                '请按以下JSON格式输出（不要额外解释）：\n{\n  "change_log": ["改动1", "改动2", "改动3"],\n  "self_check": [\n    "must_fix#1是否解决：是/否 + 证据",\n    "must_fix#2是否解决：是/否 + 证据"\n  ],\n  "revised_text": "完整章节正文"\n}\n\n请开始升维重写：',
                "请按以下纯散文标记格式输出（不要用JSON，不要用代码块）：\n"
                "1. 先写3-5条改动说明（每条一行，简洁）。\n"
                "2. 另起一行写标记：### 最终章节正文\n"
                "3. 标记下方直接输出完整的章节正文。\n\n"
                "请开始升维重写：",
            )
            # FIX-7c: replace JSON field name in word-count instruction too
            prompt = prompt.replace(
                "7. **🚨字数红线**：revised_text 不得少于原文的90%",
                "7. **🚨字数红线**：章节正文不得少于原文的90%",
            )
            prompt = (
                "【重要·输出格式覆盖·零容忍】本章超过6000字。禁止使用JSON格式输出，"
                "因为JSON会截断超长文本。请改用纯散文标记格式（### 最终章节正文）。\n"
                "此格式覆盖下方任何残留的JSON格式指令。\n\n"
                + prompt
            )

        try:
            result = self._invoke_rewrite(prompt)
        except Exception as e:
            logging.error(f"[Rewrite] 第{self._current_chapter}章 LLM调用失败: {e}")
            return content  # 返回原文，避免丢失

        # 🆕 记录LLM对话
        self._log_llm_conversation(
            self._current_chapter, self._current_iteration, "rewrite", prompt, result
        )

        # FIX-TRUNC: detect JSON-truncated responses and recover.
        # GLM-5.2 truncates at ~5000 chars when writing long text inside
        # a JSON string field. Without this recovery, the quality loop
        # unknowingly accepts a partial chapter, causing score plateau.
        if self._is_response_truncated(result, len(content)):
            logging.warning(
                "quality_loop[Ch%s|Iter%s] rewrite response truncated at %d chars "
                "(expected >=%d), attempting continuation recovery.",
                self._current_chapter, self._current_iteration,
                len(result), int(len(content) * 0.8),
            )
            _extracted = self._extract_revised_text(result)
            _continued = self._continue_truncated_response(_extracted, content)
            if _continued:
                _recovered = _extracted + "\n" + _continued
                logging.info(
                    "quality_loop[Ch%s|Iter%s] truncation recovery: %d+%d=%d chars",
                    self._current_chapter, self._current_iteration,
                    len(_extracted), len(_continued), len(_recovered),
                )
                return _recovered
            logging.warning(
                "quality_loop[Ch%s|Iter%s] truncation recovery failed, "
                "using truncated content.",
                self._current_chapter, self._current_iteration,
            )

        return self._extract_revised_text(result)

    def _targeted_prose_rewrite(self, content: str) -> str:
        """R22: passage-level prose-tic rewrite.

        GLM-5.2 truncates whole-chapter outputs at ~5000 chars, so
        _targeted_optimize silently fails on long chapters (returns original).
        This method finds tic-laden SENTENCES, sends only those short passages
        to the LLM, and splices clean rewrites back — staying within GLM's
        output budget. Directly targets the measured 写作质量 gap.
        """
        passages = _find_tic_passages(content)
        if not passages:
            return content

        logging.info(
            "quality_loop[Ch%s|Iter%s] prose_rewrite: %d tic passages",
            self._current_chapter, self._current_iteration, len(passages),
        )

        passage_blocks = []
        for i, (sent, tic_name) in enumerate(passages, 1):
            passage_blocks.append(f"【段落{i}】套话问题：{tic_name}\n原文：{sent}")
        prompt = (
            "你是网文文笔编辑。以下是"
            f"{len(passages)}"
            "个需要修改的段落，每段标注了【套话问题】。"
            "请逐段改写，消除标注的套话问题，保留全部剧情、人物动作和情绪。\n"
            "要求：换一种表达方式，不要用同类套话替换。保持句子长度接近原文。\n\n"
            + "\n\n".join(passage_blocks)
            + "\n\n请按以下格式输出（每段只输出改写后的正文，不要解释）：\n"
            + "\n".join(f"[{i}] 改写后段落{i}" for i in range(1, len(passages) + 1))
        )

        try:
            result = self._invoke_rewrite(prompt)
        except Exception as e:
            logging.warning("quality_loop prose_rewrite LLM failed: %s", e)
            return content

        self._log_llm_conversation(
            self._current_chapter, self._current_iteration,
            "prose_rewrite", prompt, result,
        )

        import re as _re
        rewrites = {}
        for m in _re.finditer(
            r"\[(\d+)\]\s*(.+?)(?=\n\[\d+\]|$)", result, _re.S
        ):
            idx = int(m.group(1))
            text = m.group(2).strip()
            if idx <= len(passages) and text:
                rewrites[idx] = text

        if not rewrites:
            logging.warning(
                "quality_loop[Ch%s|Iter%s] prose_rewrite: no parseable rewrites",
                self._current_chapter, self._current_iteration,
            )
            return content

        revised = content
        applied = 0
        for idx, (old_sent, _tic) in enumerate(passages, 1):
            new_sent = rewrites.get(idx)
            if not new_sent or new_sent == old_sent:
                continue
            if revised.count(old_sent) == 1:
                revised = revised.replace(old_sent, new_sent)
                applied += 1
            else:
                logging.debug(
                    "prose_rewrite skip non-unique sentence: %s...",
                    old_sent[:30],
                )

        logging.info(
            "quality_loop[Ch%s|Iter%s] prose_rewrite: applied %d/%d rewrites",
            self._current_chapter, self._current_iteration, applied, len(rewrites),
        )

        if len(content) > 500 and len(revised) < len(content) * 0.9:
            logging.warning(
                "quality_loop prose_rewrite shrank content %d->%d, reverting",
                len(content), len(revised),
            )
            return content
        return revised

    def _targeted_optimize(self, content: str, plan: str, weak_dimensions: list, critic_directive: str = "", structural_conflict: bool = False) -> str:
        """
        Targeted optimization for specific weak dimensions.
        :param content: Original content
        :param plan: Optimization plan
        :param weak_dimensions: List of weak dimensions
        :return: Optimized content
        """
        dims_text = "、".join(weak_dimensions) if weak_dimensions else "整体质量"
        _guardrail_block = self._build_guardrail_block()
        self._current_rewrite_content = content
        _continuity_block = self._build_continuity_context()

        # FIX-SURG: build the surgical-convergence constraint block from
        # the accumulated per-chapter state. _preserved_strengths lists
        # dimensions already scoring >= 7.5 (must NOT regress);
        # _persistent_fixes lists dimensions still < 7.5 (keep targeting).
        # This breaks the fix-one-break-another oscillation where each
        # rewrite paraphrases the whole chapter and regresses prior fixes.
        _strengths = list(self._preserved_strengths)
        _fixes = list(self._persistent_fixes)
        # Keep the prompt focused: cap each list and drop weak_dims already
        # being targeted so the preserve block is not noisy.
        _weak_set = set(weak_dimensions or [])
        _strengths = [d for d in _strengths if d not in _weak_set][:6]
        _fixes = [d for d in _fixes if d not in _weak_set][:6]
        _strengths_text = "、".join(_strengths) if _strengths else "（无）"
        _fixes_text = "、".join(_fixes) if _fixes else "（无）"
        _cur_wc = count_chapter_words(content)["chinese_chars"]
        _length_discipline = (
            "### 字数纪律\n"
            f"- 当前{_cur_wc}字。外科手术式优化是精炼，不是扩写。"
            "修复弱项靠改写质量，不靠增加篇幅——禁止新增段落、重复描写或扩写场景。\n\n"
        )
        _surgical_block = (
            "### 已达标维度（原封不动，不得回退）\n"
            f"{_strengths_text}\n\n"
            "### 已修复项（不得回退）\n"
            f"{_fixes_text}\n\n"
            "### 约束（外科手术式重写）\n"
            "- 只动弱项：未涉及这些弱项"
            f"（{dims_text}）的段落请原封保留。\n"
            "- 低变化率可接受：高度相似原文是正常的——"
            "外科手术式编辑本就应该动得少而准。不要为了\"看起来改了很多\"而重写。\n"
            "- 禁止重写整章：不要把未涉及的段落换成同义改写。\n\n"
            + _length_discipline
        )

        _no_mech_lock = self._current_no_mechanism_lock or ""
        _no_mech_lock_block = (_no_mech_lock + "\n\n") if _no_mech_lock else ""
        prompt = f"""{_no_mech_lock_block}你是一位金牌小说编辑。请对本章进行【针对性外科手术式优化】。

### 优化目标
专注提升以下维度：{dims_text}

### 修改反馈
{plan}

### 毒舌读者强制修复清单（必须逐条解决）
{critic_directive}
{_surgical_block}{_guardrail_block}
{_continuity_block}
{POSITIVE_QUALITY_STANDARDS}

{LITERARY_STYLE_GUIDE}

{TWO_TRACK_NARRATIVE_RULE}
{SUBTEXT_GUIDE}
{CULTURAL_DEPTH_GUIDE}
{NARRATIVE_PURITY_INSTRUCTION}


### 原章节
{content}

### 优化要求
1. **外科手术式精准**：只修改与弱项相关的小区域，未涉及这些弱项的段落请原封保留。不要重写整章。
2. **低变化率可接受**：高度相似原文是正常的。外科手术式编辑动得少而准即可，不要为了“看起来改了很多”而重写。
3. **展示而非讲述**：参考【文笔风格·动态范例】，强化感官细节。
4. **保持上下文**：不得改变剧情走向或角色性格。
5. **输出格式**：必须返回 JSON 对象，字段为 revised_text/change_log/self_check。
6. **字数红线**：revised_text 的字数不得少于原文章节的90%。当前原文字数为{len(content)}字，你的输出必须至少{int(len(content)*0.9)}字。禁止输出摘要、大纲、提纲或缩写版本。必须输出完整的章节正文。

请按以下JSON格式输出（不要额外解释）：
{{
  "change_log": ["动了哪里，为什么"],
  "self_check": [
    "弱项是否解决：是/否 + 证据",
    "已达标维度是否原封不动：是/否"
  ],
  "revised_text": "完整章节正文（不少于{int(len(content)*0.9)}字）"
}}

请开始外科手术式优化："""
        # FIX-PROSE-FORMAT: for long chapters, GLM-5.2 truncates JSON string
        # fields at ~5000 chars regardless of its 32K token budget. Prepend
        # a format override directing the LLM to use marker-delimited prose.
        if len(content) > 6000:
            # FIX-7: also REPLACE JSON instructions in the body.
            prompt = prompt.replace(
                "5. **输出格式**：必须返回 JSON 对象，字段为 revised_text/change_log/self_check。",
                "5. **输出格式**：纯散文标记格式（禁止JSON，JSON会截断长文）。",
            )
            prompt = prompt.replace(
                "请按以下JSON格式输出（不要额外解释）：",
                "请按以下纯散文标记格式输出（不要用JSON，不要用代码块）：1.改动说明 2.### 最终章节正文 3.完整正文",
            )
            # FIX-7c: replace JSON field name in word-count instruction too
            prompt = prompt.replace(
                "6. **字数红线**：revised_text 的字数不得少于原文章节的90%",
                "6. **字数红线**：章节正文的字数不得少于原文章节的90%",
            )
            prompt = (
                "【重要·输出格式覆盖·零容忍】本章超过6000字。禁止使用JSON格式输出，"
                "因为JSON会截断超长文本。请改用纯散文标记格式（### 最终章节正文）。\n"
                "此格式覆盖下方任何残留的JSON格式指令。\n\n"
                + prompt
            )

        try:
            result = self._invoke_rewrite(prompt)
        except Exception as e:
            logging.error(f"[TargetedOptimize] 第{self._current_chapter}章 LLM调用失败: {e}")
            return content

        self._log_llm_conversation(
            self._current_chapter, self._current_iteration, "targeted_optimize", prompt, result
        )

        # FIX-TRUNC: detect JSON-truncated responses and recover.
        if self._is_response_truncated(result, len(content)):
            logging.warning(
                "quality_loop[Ch%s|Iter%s] targeted_optimize response truncated "
                "at %d chars (expected >=%d), attempting continuation recovery.",
                self._current_chapter, self._current_iteration,
                len(result), int(len(content) * 0.8),
            )
            _extracted_partial = self._extract_revised_text(result)
            _continued = self._continue_truncated_response(_extracted_partial, content)
            if _continued:
                _recovered = _extracted_partial + "\n" + _continued
                logging.info(
                    "quality_loop[Ch%s|Iter%s] truncation recovery: %d+%d=%d chars",
                    self._current_chapter, self._current_iteration,
                    len(_extracted_partial), len(_continued), len(_recovered),
                )
                revised = _recovered
            else:
                logging.warning(
                    "quality_loop[Ch%s|Iter%s] truncation recovery failed, "
                    "using truncated content.",
                    self._current_chapter, self._current_iteration,
                )
                revised = self._extract_revised_text(result)
        else:
            revised = self._extract_revised_text(result)
        # FIX-SURG: change-rate diagnostic. A high change rate on a
        # surgical-optimize call means the LLM ignored the preserve-
        # strengths / low-change-rate instructions and paraphrased the
        # whole chapter again. Log it so the stagnation logic can react.
        if revised and content:
            _change_rate = self._text_change_rate(content, revised)
            if _change_rate >= 0.6:
                logging.warning(
                    "quality_loop[Ch%s|Iter%s] targeted_optimize_change_rate_high: "
                    "LLM paraphrased instead of editing surgically (change_rate=%.2f)",
                    self._current_chapter, self._current_iteration, _change_rate,
                )
            logging.info(
                "quality_loop[Ch%s|Iter%s] targeted_optimize_change_rate: %.2f",
                self._current_chapter, self._current_iteration, _change_rate,
            )
        # Round-17: guard against destructive full-rewrite. When the LLM
        # changes >=75% of characters, it is paraphrasing (not editing).
        # In a dual-model setup (DeepSeek draft + GLM optimize), this means
        # the weaker rewriter is degrading the stronger drafter's prose.
        # Return original instead of the degraded rewrite.
        if revised and content and _change_rate >= 0.75:
            logging.warning(
                "quality_loop[Ch%s|Iter%s] targeted_optimize_REJECTED: "
                "destructive change_rate=%.2f, keeping original",
                self._current_chapter, self._current_iteration, _change_rate,
            )
            return content
        if revised and len(revised) >= int(len(content) * 0.7):
            return revised
        logging.warning(
            "[TargetedOptimize] 第%s章优化结果字数不足 (%d < %d)，保留原文",
            self._current_chapter, len(revised) if revised else 0, int(len(content) * 0.7),
        )
        return content

    def _polish_content(self, content: str) -> str:
        """Full text polishing to ensure consistency."""
        _guardrail_block = self._build_guardrail_block()
        _continuity_block = self._build_continuity_context()
        prompt = f"""你是一位金牌小说编辑。请对本章进行【终润定稿】。

### 润色目标
将文本提升至**出版级**水准。

### 原章节
{content}

{TWO_TRACK_NARRATIVE_RULE}
{LITERARY_STYLE_GUIDE}
{SUBTEXT_GUIDE}
{CULTURAL_DEPTH_GUIDE}
{_guardrail_block}{_continuity_block}{NARRATIVE_PURITY_INSTRUCTION}

### 润色要求
1. **增强流畅度**：消除生硬表达，确保段落之间过渡自然。
2. **感官沉浸**：用生动的感官细节（视觉、听觉、触觉）增强描写。
3. **情感共鸣**：强化对话和内心独白的情感冲击力。
4. **一致性检查**：修正语气或格式上的细微不一致。
5. **保守编辑**：润色语言但**绝不改变剧情**。
6. **反AI腔约束（硬性，违反即失败）**：润色后不得增加明喻（犹如/宛如/仿佛）、不得增加短句独立成段（全章短句段不超过8处）、不得增加否定三连式。润色是减少tic，不是制造tic。"""
        try:
            result = self._invoke_rewrite(prompt)
            polished = clean_llm_output(result)
        except Exception as e:
            logging.error(f"[Polish] 第{self._current_chapter}章 LLM调用失败: {e}")
            return content

        # Round-18: destructive-rewrite guard (mirrors _targeted_optimize).
        # Polishing must be conservative (prompt rule 5: 绝不改变剧情).
        # In a dual-model setup (DeepSeek draft + GLM polish), a >=75%
        # unique-character change means the weaker rewriter is
        # paraphrasing the whole chapter and degrading the drafter's
        # prose. Keep the original instead.
        _change_rate = self._text_change_rate(content, polished)
        if _change_rate >= 0.75:
            logging.warning(
                "quality_loop[Ch%s|Iter%s] polish_REJECTED: "
                "destructive change_rate=%.2f, keeping original",
                self._current_chapter, self._current_iteration, _change_rate,
            )
            return content
        if _change_rate >= 0.6:
            logging.warning(
                "quality_loop[Ch%s|Iter%s] polish_change_rate_high: "
                "polish may have rewritten instead of editing (change_rate=%.2f)",
                self._current_chapter, self._current_iteration, _change_rate,
            )
        logging.info(
            "quality_loop[Ch%s|Iter%s] polish_change_rate: %.2f",
            self._current_chapter, self._current_iteration, _change_rate,
        )
        return polished

    def _compress_content(
        self,
        content: str,
        chapter_num: int,
        target_length: int = TARGET_WORD_COUNT_AFTER_COMPRESS,
        progress_callback=None,
    ) -> str:
        """
        Compress content while maintaining quality.
        :param content: Original content
        :param chapter_num: Chapter number
        :param target_length: Target word count
        :param progress_callback: UI Callback
        :return: Compressed content
        """
        # FIX-117: compress generates replacement text and must obey
        # the same constraints as draft/expand — otherwise it can
        # delete cost-ledger / cultivation-mechanics content (which the
        # LLM sees as expendable without the guardrail) or introduce
        # modern vocabulary during rewrites.
        _guardrail_block = self._build_guardrail_block()

        current_length = count_chapter_words(content)["chinese_chars"]

        prompt = f"""你是一位金牌网文编辑。请对本章进行【高质量精简】。

### 压缩目标
- 当前字数：{current_length}字
- 目标字数：约{target_length}字
- 压缩比例：约{int(target_length / current_length * 100)}%

### 核心要求：「更精炼，而非仅仅更短」
用户要求分数不能下降。为此你必须**提高信息密度**：
1. **合并而非删除**：将3句松散的话合并成1句有力的复合句。
2. **强化表达**：用更强烈的动词替代副词，让描写更短但更生动。
3. **节奏控制**：加快过渡节奏，但对高潮部分保持（甚至扩展）篇幅。

⚠️ **强制压缩指令**：
当前字数严重超标！必须删减至少30%的冗余描写（如过长的环境渲染、重复的心理活动）。
请保留核心骨架，像修剪盆景一样剪去多余枝叶。


### 原则
1. **保留核心剧情**：主线故事、关键对话、冲突场景、系统提示必须保留完整。
2. **保留精彩亮点**：生动的比喻、感官描写、角色表情必须保留。
3. **消除冗余**：删除"他想到..."、"他感到..."等过滤性表达。
4. **删除水分**：删除重复的内心独白或不必要的过渡。

### 严禁
- 不得删除对话场景
- 不得删除打斗/冲突场景
- 不得删除系统提示/面板
- 不得将场景概括为干巴巴的报告
{_guardrail_block}{NARRATIVE_PURITY_INSTRUCTION}


### 原文内容
{content}

### 输出要求
直接输出压缩后的完整章节正文，不要任何前缀后缀。
        
请开始高质量精简："""

        try:
            compressed = self._invoke_with_boost(prompt)
            compressed = clean_llm_output(compressed)
            if compressed and len(compressed) > 500:  # 确保返回有效内容
                logging.info(
                    f"[Compress] 第{chapter_num}章压缩完成: {current_length}字 -> {len(compressed)}字"
                )
                if progress_callback:
                    progress_callback(f"✅ Compressed: {current_length}->{len(compressed)}", 1.0)
                return compressed
            else:
                logging.warning(f"[Compress] 第{chapter_num}章压缩返回内容过短或无效")
                if progress_callback:
                    progress_callback(f"⚠️ Compression Failed", 1.0)
                return None
        except Exception as e:
            logging.error(f"[Compress] 第{chapter_num}章压缩出错: {e}")
            return None

    def _expand_content(
        self,
        content: str,
        chapter_num: int,
        target_length: int = TARGET_WORD_COUNT_AFTER_EXPAND,
        progress_callback=None,
    ) -> str:
        """
        Expand content that is too short.
        :param content: Original content
        :param chapter_num: Chapter number
        :param target_length: Target word count
        :param progress_callback: UI Callback
        :return: Expanded content
        """
        current_length = count_chapter_words(content)["chinese_chars"]
        # FIX 43: expansion generates new content and must obey the same
        # constraints as the draft/rewrite paths, otherwise it re-introduces
        # HUD vocabulary, violates core mechanics, or invents character state.
        _guardrail_block = self._build_guardrail_block()
        self._current_rewrite_content = content
        _continuity_block = self._build_continuity_context()

        prompt = f"""你是一位金牌网文作家。请对本章进行【高质量扩写】。

{_guardrail_block}{_continuity_block}{NARRATIVE_PURITY_INSTRUCTION}
{TWO_TRACK_NARRATIVE_RULE}
{LITERARY_STYLE_GUIDE}
{SUBTEXT_GUIDE}
{CULTURAL_DEPTH_GUIDE}

### 扩写目标
- 当前字数：{current_length}字
- 目标字数：约{target_length}字
- 需补充：约{target_length - current_length}字

### 扩写原则
1. **保留剧情**：不得改变主线故事或人物关系。
2. **增强感官细节**：扩展环境描写（视觉、听觉、嗅觉）、质感和氛围。
3. **深化人物**：增加微表情、肢体语言和内心独白。
4. **强化冲突**：扩展对话交锋和紧张感。
5. **具象化描写**：用具体的动作、声音、触感替代抽象形容，避免过度使用比喻（'像…'句式）。

### 重点扩展位置
- 环境氛围（沉浸式细节）
- 角色微表情和动作
- 内心独白和情绪变化
- 对话（推动剧情）

### 原文内容
{content}

### 输出要求
直接输出扩写后的完整章节正文，不要任何前缀后缀。

请开始扩写："""

        try:
            expanded = self._invoke_rewrite(prompt)
            expanded = clean_llm_output(expanded)
            if expanded and len(expanded) > current_length:
                logging.info(
                    f"[Expand] 第{chapter_num}章扩写完成: {current_length}字 -> {len(expanded)}字"
                )
                if progress_callback:
                    progress_callback(f"✅ Expanded: {current_length}->{len(expanded)}", 1.0)
                return expanded
            else:
                logging.warning(f"[Expand] 第{chapter_num}章扩写返回内容未达预期或无效")
                if progress_callback:
                    progress_callback(f"⚠️ Expansion Failed", 1.0)
                return None
        except Exception as e:
            logging.error(f"[Expand] 第{chapter_num}章扩写出错: {e}")
            return None
