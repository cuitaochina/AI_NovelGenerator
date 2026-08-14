"""质量闭环工具函数（纯函数 / 无 LLM 依赖）。

拆分自 `novel_generator/quality_loop_controller.py`（T3a，见
deliverables/software-company/debt-cleanup-architecture.md §1.3 映射表）。

本模块包含的函数全部是无状态纯函数：
  * 文本检测（crutch words / modern vocabulary / intensifier cap）
  * 输入归一化（safe_cast / safe_bool / normalize_*）
  * 综合分计算（_resolve_overall_score）
  * 文本变化率度量（_text_change_rate，迁移自原行 4893）
  * prose-tic passage 定位（_find_tic_passages）

依赖说明：
  * ``chapter_quality_analyzer`` 是根目录活跃模块（11 importers），运行时可
    正常导入；这里保持延迟 import 模式以匹配原文件行为（原文件也是模块顶
    部 import，但本模块在 quality_loop 包内，绝对导入路径不变）。
  * 仅依赖标准库 + chapter_quality_analyzer。
"""

from __future__ import annotations

import re
from typing import Any, Dict

from chapter_quality_analyzer import (
    DIMENSION_WEIGHTS,
    PROSE_TIC_RULES,
    calculate_weighted_score,
)

from .policy import QualityLoopPolicy  # noqa: F401  (re-export for back-compat)


# ─────────────────────────────────────────────────────────────────────────────
# 1. _find_tic_passages（原行 325-372）
# ─────────────────────────────────────────────────────────────────────────────


def _find_tic_passages(content: str, max_passages: int = 8) -> list:
    """Find passages containing prose tics, return (passage, tic_name) pairs.

    Locates tics via full-text regex match (not per-sentence split), because
    many tics are CROSS-SENTENCE (e.g. "不是X。是Y。" — the author heavily uses
    the period-separated form, which sentence-splitting would break in two).
    For each match, expand to the surrounding clause bounded by paragraph
    breaks / strong punctuation so GLM sees enough context to rewrite cleanly.
    """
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


# ─────────────────────────────────────────────────────────────────────────────
# 2. _safe_cast / _safe_bool / _normalize_* （原行 411-729）
# ─────────────────────────────────────────────────────────────────────────────


def _safe_cast(raw: Any, caster, default):
    try:
        return caster(raw)
    except (TypeError, ValueError):
        return default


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


# ─────────────────────────────────────────────────────────────────────────────
# 3. _resolve_overall_score（原行 732-761）
# ─────────────────────────────────────────────────────────────────────────────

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


# ─────────────────────────────────────────────────────────────────────────────
# 4. crutch words / modern vocabulary / intensifier cap（原行 418-680）
# ─────────────────────────────────────────────────────────────────────────────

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
    cn_chars = len(re.findall(r"[\u4e00-\u9fff]", content))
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
    cn_chars = len(re.findall(r"[一-鿿]", content))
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


# ─────────────────────────────────────────────────────────────────────────────
# 5. _text_change_rate（原行 4893-4913，预留迁移）
# ─────────────────────────────────────────────────────────────────────────────

# 注：该函数将在 T3b 阶段从 QualityLoopController 抽出，迁移到此处作为静态
# 方法→模块函数。当前先占位，避免 import 时缺符号导致兼容性问题。
# def _text_change_rate(old: str, new: str) -> float:
#     ...


__all__ = [
    # 纯函数
    "_find_tic_passages",
    "_safe_cast",
    "_safe_bool",
    "_normalize_score_floor",
    "_normalize_quality_loop_inputs",
    "_normalize_initial_content",
    "_resolve_overall_score",
    "detect_crutch_words",
    "detect_modern_vocabulary",
    "clean_modern_vocabulary",
    "cap_intensifier_frequency",
    # 常量
    "_PRIMARY_SCORE_DIMENSIONS",
    "_CRUTCH_WORDS",
    "_MODERN_VOCAB_WORDS",
    "_MODERN_VOCAB_WARN",
    "_MODERN_VOCAB_REPLACEMENTS",
    "_INTENSIFIER_SYNONYMS",
    # 再导出
    "QualityLoopPolicy",
]
