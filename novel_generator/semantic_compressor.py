# -*- coding: utf-8 -*-
"""
语义记忆压缩器
将章节正文压缩为结构化摘要包，替代原始全文注入。
解决 chapter.py 中 global_summary / character_state 双重注入问题。
"""

import json
import logging
import os
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)


@dataclass
class ChapterSummaryPack:
    chapter_number: int
    plot_compressed: str
    active_hooks: List[str]
    character_changes: Dict[str, str]
    timeline_anchor: str
    key_dialogues: List[str]
    emotional_tone: str
    cliffhanger: Optional[str]


def compress_chapter_summary(
    chapter_text: str,
    chapter_number: int,
    llm_adapter: Any = None,
    max_chars: int = 800,
) -> ChapterSummaryPack:
    if llm_adapter and len(chapter_text) > 2000:
        return _llm_compress(chapter_text, chapter_number, llm_adapter, max_chars)
    return _rule_compress(chapter_text, chapter_number, max_chars)


def _llm_compress(
    text: str, ch_num: int, adapter: Any, max_chars: int
) -> ChapterSummaryPack:
    prompt = (
        "请将以下章节正文压缩为结构化摘要，严格按 JSON 格式输出，不要输出其他内容：\n\n"
        f"章节正文（截取前6000字）：\n{text[:6000]}\n\n"
        "输出 JSON：\n"
        '{"plot_compressed": "500字以内的核心情节压缩", '
        '"active_hooks": ["伏笔1"], '
        '"character_changes": {"角色名": "状态变化"}, '
        '"timeline_anchor": "世界时间", '
        '"key_dialogues": ["关键对话≤100字"], '
        '"emotional_tone": "情绪基调", '
        '"cliffhanger": "章末悬念或null"}'
    )
    try:
        response = adapter.invoke(prompt)
        data = _safe_json_parse(response)
        if not data:
            return _rule_compress(text, ch_num, max_chars)
        return ChapterSummaryPack(
            chapter_number=ch_num,
            plot_compressed=str(data.get("plot_compressed", ""))[:max_chars],
            active_hooks=list(data.get("active_hooks", []))[:10],
            character_changes=dict(data.get("character_changes", {})),
            timeline_anchor=str(data.get("timeline_anchor", "")),
            key_dialogues=[str(d)[:100] for d in data.get("key_dialogues", [])][:3],
            emotional_tone=str(data.get("emotional_tone", "")),
            cliffhanger=data.get("cliffhanger") if data.get("cliffhanger") != "null" else None,
        )
    except Exception as e:
        logger.warning("LLM 压缩失败，降级规则式: %s", e)
        return _rule_compress(text, ch_num, max_chars)


def _rule_compress(text: str, ch_num: int, max_chars: int) -> ChapterSummaryPack:
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not paragraphs:
        return ChapterSummaryPack(ch_num, text[:max_chars], [], {}, "", [], "", None)
    plot = paragraphs[0][:300]
    if len(paragraphs) > 2:
        mid = paragraphs[len(paragraphs) // 2][:200]
        plot += "\n...\n" + mid
    if len(paragraphs) > 1:
        plot += "\n...\n" + paragraphs[-1][:300]
    return ChapterSummaryPack(
        chapter_number=ch_num,
        plot_compressed=plot[:max_chars],
        active_hooks=[],
        character_changes={},
        timeline_anchor="",
        key_dialogues=[],
        emotional_tone="",
        cliffhanger=paragraphs[-1][:100] if paragraphs else None,
    )


def _safe_json_parse(text: str) -> Optional[dict]:
    candidates = []
    if "```json" in text:
        start = text.index("```json") + 7
        end = text.index("```", start) if "```" in text[start:] else len(text)
        candidates.append(text[start:end])
    if "```" in text:
        start = text.index("```") + 3
        end = text.index("```", start) if "```" in text[start:] else len(text)
        candidates.append(text[start:end])
    first_brace = text.find("{")
    last_brace = text.rfind("}")
    if first_brace != -1 and last_brace != -1:
        candidates.append(text[first_brace : last_brace + 1])
    for c in candidates:
        try:
            return json.loads(c)
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def build_injection_context(
    summary_packs: List[Dict[str, Any]],
    recent_n: int = 3,
) -> str:
    recent = summary_packs[-recent_n:]
    sections = []
    for pack in recent:
        ch = pack.get("chapter_number", "?")
        section = f"【第{ch}章摘要】\n"
        plot = pack.get("plot_compressed", "")
        if plot:
            section += f"情节：{plot}\n"
        changes = pack.get("character_changes", {})
        if changes:
            change_str = "; ".join(f"{k}: {v}" for k, v in changes.items())
            section += f"角色变化：{change_str}\n"
        hooks = pack.get("active_hooks", [])
        if hooks:
            section += f"伏笔：{', '.join(hooks)}\n"
        cliffhanger = pack.get("cliffhanger")
        if cliffhanger:
            section += f"悬念：{cliffhanger}\n"
        sections.append(section)
    return "\n".join(sections)


def load_recent_packs(story_ledger_dir: str, current_chapter: int, n: int = 3) -> List[Dict]:
    """Load up to ``n`` most recent summary packs before ``current_chapter``.

    Prefers the exact window (current_chapter-n .. current_chapter-1). When that
    window is empty (e.g. packs for early chapters were never persisted because a
    prior finalization step crashed), fall back to the nearest ``n`` existing
    packs so cross-chapter context degrades gracefully instead of vanishing.
    """
    packs = []
    chapters_dir = os.path.join(story_ledger_dir, "chapters")

    def _try_load(i: int) -> Optional[Dict[str, Any]]:
        pack_path = os.path.join(chapters_dir, f"chapter_{i:06d}_pack.json")
        if not os.path.exists(pack_path):
            return None
        try:
            with open(pack_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None

    for i in range(max(1, current_chapter - n), current_chapter):
        rec = _try_load(i)
        if rec is not None:
            packs.append(rec)

    if packs:
        return packs

    # Fallback: scan backwards for the nearest n existing packs so memory
    # context degrades gracefully when the recent window has gaps.
    fallback: List[Dict[str, Any]] = []
    i = current_chapter - 1
    while i >= 1 and len(fallback) < n:
        rec = _try_load(i)
        if rec is not None:
            fallback.append(rec)
        i -= 1
    fallback.reverse()
    return fallback


def save_pack(pack: ChapterSummaryPack, story_ledger_dir: str) -> None:
    chapters_dir = os.path.join(story_ledger_dir, "chapters")
    os.makedirs(chapters_dir, exist_ok=True)
    pack_path = os.path.join(chapters_dir, f"chapter_{pack.chapter_number:06d}_pack.json")
    with open(pack_path, "w", encoding="utf-8") as f:
        json.dump(asdict(pack), f, ensure_ascii=False, indent=2)
