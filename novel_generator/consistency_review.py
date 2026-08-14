# -*- coding: utf-8 -*-
"""
LLM 一致性审校服务。
统一替代根目录 legacy consistency_checker.py 中的实现，避免多入口分叉。
"""

import os
import re

from llm_adapters import create_llm_adapter
from novel_generator.common import write_llm_interaction_log
from novel_generator.generation_state_facade import GenerationStateFacade
from novel_generator.architecture_runtime_slice import build_runtime_architecture_context


CONSISTENCY_PROMPT = """\
请检查以下内容，按“问题-原因-建议修复”格式列出（如无问题请返回“无明显冲突”）：

一、设定冲突：小说设定与最新章节是否存在明显冲突或不一致？
- 小说设定：
{novel_setting}

- 角色状态（可能包含重要信息）：
{character_state}

- 前文摘要：
{global_summary}

- 已记录的未解决冲突或剧情要点：
{plot_arcs}

- 最新章节内容：
{chapter_text}

二、信息透支（设定硬伤）：本章是否提前“完整解释、命名定义或身份实锤”了架构预留至远期卷次才揭面的终局级设定？仅当被完整解释或实锤才算透支；“残缺暗示/谜团碎片/角色不自知”不算。重点核查以下几类（架构均预留卷29及以后）：
- 执笔者/执笔席位的完整机制、运作与真实身份（预留卷33）
- 天书源海的本质、起源与设定揭面（预留卷33）
- 命轨税的起源与终极运作机制（预留卷35）
- 商青阙等关键角色的真实身份实锤（预留卷33）
- 伪重启、静默王朝、众生议会等终局机制概念（预留卷29及以后）
若发现上述任一被完整解释或身份实锤，请按“问题-原因-建议修复”格式列出，在“问题”中标注“信息透支”与对应预留卷次，在“原因”中引用本章原文作为证据。
"""


CONFLICT_KEYWORDS = r"(冲突|矛盾|不一致|前后不符|违背设定|时间线错误|逻辑硬伤|设定硬伤|OOC|互斥)"
CERTAINTY_MARKERS = r"(存在|发现|出现|检测到|命中|确认|明确|严重|必须修复|仍有)"
NEGATION_MARKERS = r"(无|未|没有|并无|未见|不存在)"
TENTATIVE_MARKERS = r"(可能|疑似|潜在|建议关注|建议优化|可考虑|或许|倾向)"
HARD_CONFLICT_MARKERS = r"(硬性冲突|致命冲突|逻辑崩坏|无法自洽|完全矛盾|明确冲突)"
POLICY_SUGGESTION_MARKERS = (
    "设定集",
    "条款",
    "口径",
    "补充",
    "建议",
    "可考虑",
    "优化",
    "完善",
    "映射",
    "统一",
    "术语修正",
    "概念",
    "规则层",
    "在`",
    "在“",
    '在"',
    "请在",
)
EVIDENCE_MARKERS = (
    "证据",
    "原文",
    "原句",
    "上一章",
    "前文",
    "本章",
    "片段",
    "句子",
    "段落",
    "写道",
    "提到",
    "显示",
    "出现在",
)
MAX_CONFLICT_ITEM_CHARS = 320

MAX_REVIEW_NOVEL_SETTING_CHARS = 18000
MAX_REVIEW_CHARACTER_STATE_CHARS = 7000
MAX_REVIEW_GLOBAL_SUMMARY_CHARS = 6000
MAX_REVIEW_PLOT_ARCS_CHARS = 2500
MAX_REVIEW_CHAPTER_TEXT_CHARS = 14000


def _load_plot_arcs_text(filepath: str, plot_arcs_text: str | None = None) -> str:
    if plot_arcs_text is not None:
        return str(plot_arcs_text or "").strip()
    plot_arcs_file = os.path.join(filepath, "plot_arcs.txt")
    if not os.path.exists(plot_arcs_file):
        return ""
    try:
        with open(plot_arcs_file, "r", encoding="utf-8") as handle:
            return handle.read().strip()
    except OSError:
        return ""


def build_ledger_backed_review_inputs(
    filepath: str,
    chapter_number: int,
    plot_arcs_text: str | None = None,
) -> tuple[str, str, str]:
    current_plot_arcs_text = _load_plot_arcs_text(filepath, plot_arcs_text=plot_arcs_text)
    memory_context = GenerationStateFacade(filepath).load_review_memory_context(
        current_chapter_num=chapter_number,
        plot_arcs_text=current_plot_arcs_text,
    )
    return (
        memory_context.character_state_text,
        memory_context.global_summary_text,
        memory_context.plot_arcs_text,
    )


def _clip_with_head_tail(text: str, max_chars: int, label: str) -> str:
    content = (text or "").strip()
    if not content:
        return ""
    if len(content) <= max_chars:
        return content

    head_chars = max(200, int(max_chars * 0.72))
    tail_chars = max(120, max_chars - head_chars - 120)
    omitted = max(0, len(content) - head_chars - tail_chars)
    head = content[:head_chars].rstrip()
    tail = content[-tail_chars:].lstrip()
    return f"{head}\n\n...[{label}内容较长，已省略约{omitted}字符]...\n\n{tail}"


def _prepare_review_inputs(
    novel_setting: str,
    character_state: str,
    global_summary: str,
    plot_arcs: str,
    chapter_text: str,
) -> tuple[str, str, str, str, str]:
    # If the caller already injected volume plot (header marker present),
    # the text is pre-sliced and re-running build_runtime_architecture_context
    # would truncate the appended plot sections. Use as-is in that case.
    if "【当前卷" in novel_setting:
        _novel_setting_for_review = novel_setting
    else:
    # FIX-112: a 142K-char, 141-section architecture was head+tail clipped, dropping
    # the hard-constraint sections (cost ledger, three-track-nine-arts vocabulary) that
    # chapters then violate. Use the section-aware slicer focused on the chapter so the
    # relevant rules surface. Required sections are the global brief (0), the cultivation /
    # combat system (4), the unified cost-ledger canon (133), the nine-arts canon (139),
    # and the v3.0 effective-section index (141).
        _novel_setting_for_review = build_runtime_architecture_context(
            novel_setting,
            max_chars=MAX_REVIEW_NOVEL_SETTING_CHARS,
            required_sections=(0, 4, 133, 139, 141),
            focus_text=chapter_text,
            section_numbers_hint=(0, 4, 133, 139, 141),
            max_chars_per_section=max(2000, MAX_REVIEW_NOVEL_SETTING_CHARS // 6),
        )
    return (
        _novel_setting_for_review,
        _clip_with_head_tail(character_state, MAX_REVIEW_CHARACTER_STATE_CHARS, "角色状态"),
        _clip_with_head_tail(global_summary, MAX_REVIEW_GLOBAL_SUMMARY_CHARS, "前文摘要"),
        _clip_with_head_tail(plot_arcs, MAX_REVIEW_PLOT_ARCS_CHARS, "剧情要点"),
        _clip_with_head_tail(chapter_text, MAX_REVIEW_CHAPTER_TEXT_CHARS, "最新章节"),
    )


def _normalize_line(line: str) -> str:
    text = (line or "").strip()
    text = re.sub(r"^\s*#{1,6}\s*", "", text)
    text = re.sub(r"^\s*[\-\*\d\.\)、:：]+\s*", "", text)
    return text.strip()


def _has_evidence_hint(text: str) -> bool:
    if not text:
        return False
    if any(marker in text for marker in EVIDENCE_MARKERS):
        return True
    if re.search(r"[“\"'].*?[”\"']", text):
        return True
    return False


def _is_policy_suggestion(text: str) -> bool:
    if not text:
        return False
    return any(marker in text for marker in POLICY_SUGGESTION_MARKERS)


def _truncate_conflict_item(text: str, max_chars: int = MAX_CONFLICT_ITEM_CHARS) -> str:
    content = (text or "").strip()
    if len(content) <= max_chars:
        return content
    return content[:max_chars].rstrip() + "..."


def check_consistency(
    novel_setting: str,
    character_state: str,
    global_summary: str,
    chapter_text: str,
    api_key: str,
    base_url: str,
    model_name: str,
    temperature: float = 0.3,
    plot_arcs: str = "",
    interface_format: str = "OpenAI",
    max_tokens: int = 2048,
    timeout: int = 600,
) -> str:
    """调用 LLM 做一致性审校，返回纯文本结果。"""
    (
        novel_setting_for_review,
        character_state_for_review,
        global_summary_for_review,
        plot_arcs_for_review,
        chapter_text_for_review,
    ) = _prepare_review_inputs(
        novel_setting=novel_setting,
        character_state=character_state,
        global_summary=global_summary,
        plot_arcs=plot_arcs,
        chapter_text=chapter_text,
    )

    prompt = CONSISTENCY_PROMPT.format(
        novel_setting=novel_setting_for_review,
        character_state=character_state_for_review,
        global_summary=global_summary_for_review,
        plot_arcs=plot_arcs_for_review,
        chapter_text=chapter_text_for_review,
    )
    llm_adapter = create_llm_adapter(
        interface_format=interface_format,
        base_url=base_url,
        model_name=model_name,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        # R37: 一致性审校输出结构化分析，关 thinking 避免烧预算。
        disable_thinking=True,
    )
    try:
        response = llm_adapter.invoke(prompt)
    except Exception as e:
        import logging

        logging.error(f"一致性审校调用超时或失败: {e}")
        return "审校Agent调用失败"

    write_llm_interaction_log(
        prompt=prompt,
        response=str(response or ""),
        stage="consistency_review",
        extra_meta={
            "model_name": model_name,
            "interface_format": interface_format,
        },
    )
    if not response:
        return "审校Agent无回复"
    return response.strip()


def has_obvious_conflict(review_text: str) -> bool:
    """判断 LLM 审校是否报告了明确冲突。

    仅在出现“明确存在冲突/矛盾/不一致”的表达时返回 True，
    避免把“未发现冲突但给出优化建议”的回复误判为硬阻断。
    """
    text = (review_text or "").strip()
    if not text:
        return False

    no_conflict_patterns = [
        r"无明显冲突",
        r"未发现明显冲突",
        r"未发现冲突",
        r"未检测到冲突",
        r"未见明显矛盾",
        r"不存在明显(冲突|矛盾|不一致)",
        r"总体(一致|连贯)",
        r"基本(一致|连贯)",
        r"无实质(冲突|矛盾)",
        r"无硬性(冲突|矛盾)",
    ]
    if any(re.search(p, text, flags=re.IGNORECASE) for p in no_conflict_patterns):
        # 若文本明确声明“无冲突”，仅当同时存在明确冲突证据时才拦截。
        # 这里不直接 return，交给下方逐句规则二次确认。
        pass

    clauses = [c.strip() for c in re.split(r"[。\n；;!?！？]+", text) if c.strip()]
    global_has_evidence = _has_evidence_hint(text)
    for raw_clause in clauses:
        clause = _normalize_line(raw_clause)
        if not clause:
            continue
        problem_prefix = re.search(r"^\s*问题\s*\d*\s*[:：]", clause) is not None
        has_conflict_kw = re.search(CONFLICT_KEYWORDS, clause, flags=re.IGNORECASE) is not None
        has_evidence = _has_evidence_hint(clause)
        is_policy = _is_policy_suggestion(clause)

        if not has_conflict_kw:
            if (
                problem_prefix
                and (has_evidence or global_has_evidence)
                and not re.search(TENTATIVE_MARKERS, clause, flags=re.IGNORECASE)
            ):
                return True
            continue

        has_negation = re.search(NEGATION_MARKERS, clause, flags=re.IGNORECASE) is not None
        has_certainty = re.search(CERTAINTY_MARKERS, clause, flags=re.IGNORECASE) is not None
        is_tentative = re.search(TENTATIVE_MARKERS, clause, flags=re.IGNORECASE) is not None
        has_hard_marker = re.search(HARD_CONFLICT_MARKERS, clause, flags=re.IGNORECASE) is not None

        # 常见表达："未发现硬性冲突，但存在潜在风险" -> 仅提示风险，不做硬阻断
        if re.search(r"未发现硬性(冲突|矛盾).*(潜在|可能|建议)", clause):
            continue

        # 否定表达优先判为非冲突，如“未发现冲突/无明显矛盾”。
        if has_negation and not re.search(r"(但|不过|然而|仍|依然|仍有|但有)", clause):
            continue

        # 仅“潜在/可能”风险不触发硬阻断。
        if is_tentative and not re.search(r"(严重|硬性|重大|必须修复)", clause):
            continue

        # 纯“设定条款优化/口径补充”类建议，不做硬阻断（除非给出明确证据）。
        if is_policy and not has_evidence and not has_hard_marker:
            continue

        # 结构化“问题X”默认视为冲突项（排除建议/口径类）。
        if problem_prefix and not is_tentative and not is_policy:
            return True

        # 对 LLM 结论做保守约束：默认要求“冲突 + 证据”才硬阻断。
        # 仅在明确使用“硬性/致命/无法自洽”等词时允许无证据阻断。
        if not has_evidence and not has_hard_marker:
            continue

        # 有冲突关键词 + 明确性表达，或直接出现强冲突词，即判定为冲突。
        if has_hard_marker or has_certainty or re.search(r"(严重|硬性|重大)", clause):
            return True

    return False


def extract_conflict_items(review_text, limit=3):
    text = (review_text or "").strip()
    if not text:
        return []
    items = []
    raw_all = (review_text or "").splitlines()
    lines = [line.strip(" -\t") for line in raw_all if line.strip()]
    global_has_evidence = _has_evidence_hint(text)
    for idx, raw_line in enumerate(lines):
        if len(items) >= limit:
            break
        line = _normalize_line(raw_line)
        if not line:
            continue
        if re.search(r"(结论|报告|如下|存在\s*\d+\s*处|存在明显冲突|明显冲突与不一致)", line):
            continue
        if re.search(r"^(经|经过|基于|根据|检查|核对|比对|复核).*(存在|发现).*(冲突|不一致)", line):
            continue
        if re.search(r"(存在|发现).*(\d+|多处).*(冲突|不一致)", line) and "问题" not in line:
            continue
        has_conflict_kw = re.search(CONFLICT_KEYWORDS, line, flags=re.IGNORECASE) is not None
        has_evidence = _has_evidence_hint(line)
        is_policy = _is_policy_suggestion(line)
        has_hard_marker = re.search(HARD_CONFLICT_MARKERS, line, flags=re.IGNORECASE) is not None
        merged = _absorb_continuation(line, raw_line, lines, idx)
        if not has_conflict_kw:
            if (
                re.search(r"^\s*问题\s*\d*\s*[:：]", line)
                and (has_evidence or global_has_evidence)
                and not re.search(TENTATIVE_MARKERS, line, flags=re.IGNORECASE)
            ):
                items.append(_truncate_conflict_item(merged))
            continue
        if re.search(NEGATION_MARKERS, line, flags=re.IGNORECASE) and not re.search(r"(但|不过|然而|仍|依然|仍有|但有)", line):
            continue
        if re.search(TENTATIVE_MARKERS, line, flags=re.IGNORECASE) and not re.search(r"(严重|硬性|重大|必须修复)", line):
            continue
        if is_policy and not has_evidence and not has_hard_marker:
            continue
        if re.search(r"^\s*问题\s*\d*\s*[:：]", line) and not is_policy:
            items.append(_truncate_conflict_item(merged))
            continue
        if not has_evidence and not has_hard_marker:
            continue
        items.append(_truncate_conflict_item(merged))
    return items


# Minor-severity markers: a reviewer self-declaring a conflict with one of these
# terms is signalling it is cosmetic/transitional, not a setting-breaking clash.
MINOR_CONFLICT_MARKERS = (
    "轻微",
    "较轻",
    "轻度",
    "较小",
    "小幅度",
    "微小",
    "小小",
)
# Severe markers override minor: if both appear the conflict is NOT minor.
SEVERE_CONFLICT_MARKERS = ("严重", "硬性", "崩坏", "致命", "必须修复", "无法自洽")


def conflict_is_minor(text: str) -> bool:
    """Return True when a conflict item reads as a minor/cosmetic inconsistency.

    Used by the quality-loop hard gate so a reviewer self-declared 'minor'
    conflict still delivers its fix advice to the rewrite prompt (soft
    feedback) but does NOT force a hard abort. A conflict is minor only when
    it carries a minor marker AND no severe marker.
    """
    if not text:
        return False
    has_minor = any(m in text for m in MINOR_CONFLICT_MARKERS)
    has_severe = any(m in text for m in SEVERE_CONFLICT_MARKERS)
    return has_minor and not has_severe


def _absorb_continuation(heading_line, heading_raw, stripped_lines, idx):
    parts = [heading_line]
    for nxt in stripped_lines[idx + 1 : idx + 6]:
        if not nxt.strip():
            break
        normalized = _normalize_line(nxt)
        if not normalized:
            break
        if normalized.startswith("问题") or normalized.startswith("结论"):
            break
        detail_kw = any(kw in normalized for kw in ("原因", "建议修复", "建议", "??", "??", "???"))
        if not detail_kw:
            break
        parts.append(normalized)
    return " | ".join(p for p in parts if p)
