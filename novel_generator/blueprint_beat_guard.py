# -*- coding: utf-8 -*-
"""Narrative-beat enforcement for chapter drafts.

The existing chapter_contract_guard covers surface anchors (characters,
items, locations) but NOT narrative beats — the climax, the ending payoff,
and the foreshadowing the blueprint explicitly requires. A draft can drift
on the climax (e.g. deflating a required reversal into a flat resolution)
and still satisfy the surface contract, so it silently passes the quality
loop. Empirical case: wxhyj ch13 dropped the blueprint-required climax
("将因果逆乱气息刻入神魂") — the draft had the antagonist dismiss it as
wax residue — and all five key tokens were absent from the final text, yet
the chapter passed with an 8.11 overall.

This module extracts the must-deliver narrative beats from a blueprint and
lets the workflow (a) inject them as a prominent verifiable contract into
the draft prompt and (b) verify them post-draft so a drifted draft does
not pass silently.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Quoted / book-title terms are the most reliable verification anchors:
# blueprints use them to name the exact beat (因果逆乱, 残缺青铜书签).
_QUOTED_RE = re.compile(r"[“\"][^”\"]{2,12}[”\"]")
# longest contiguous run of CJK characters (used to clean noisy anchors)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_BOOK_RE = re.compile(r"[《][^》]{2,16}[》]")

# Labels in section 6 (剧情精要) we treat as must-deliver beats.
_BEAT_LABELS = ("高潮", "转折", "收尾")

# Section headers (number-optional, several phrasings seen in real blueprints).
_PLOT_SECTION_RE = re.compile(r"##\s*6[\.\s、:：]*\s*(?:剧情精要|剧情梗概|剧情概要|剧情要点)")
_FORESHADOW_SECTION_RE = re.compile(r"##\s*4[\.\s、:：]*\s*(?:伏笔与信息差|伏笔(?:与线索)?|信息差与伏笔)")

# Generic tokens that must not serve as verification anchors.
_TOKEN_STOPWORDS = {
    "本章", "正文", "内容", "场景", "主角", "反派", "一切",
    "不可能", "为什么", "怎么办", "不知道", "没有", "不能",
}

# World-level book titles / recurring terms that are not beat-specific; we do
# not reject them but deprioritize them in ordering.
_WORLD_GENERIC_TITLES = ("山川志怪", "边荒断命")


@dataclass
class Beat:
    """A narrative beat the chapter must deliver.

    key_tokens are the distinctive terms extracted from the beat description
    that the workflow verifies are present in the draft. A beat with no
    distinctive tokens cannot be verified reliably and is dropped.
    """

    label: str
    description: str
    key_tokens: list[str] = field(default_factory=list)


def _extract_section(text: str, header_re: re.Pattern) -> str:
    """Return section body from its ## header until the next ## header."""
    m = header_re.search(text)
    if not m:
        return ""
    start = m.end()
    nxt = re.search(r"\n##\s*", text[start:])
    return text[start : start + nxt.start()] if nxt else text[start:]


def _extract_labeled(text: str, label: str) -> str:
    """Body after `label：` until the next sibling label or section break."""
    m = re.search(rf"{label}\s*[:：]\s*", text)
    if not m:
        return ""
    rest = text[m.end():]
    end = re.search(
        r"\n\s*(?:开场|发展|高潮|收尾|转折|承接|启下|系统机制变化|执行要点|"
        r"本章植入伏笔|本章回收伏笔|本章埋伏笔|信息差控制|世界观锚点)"
        r"\s*[:：]",
        rest,
    )
    return (rest[: end.start()] if end else rest).strip()


def _distinctive_tokens(text: str, limit: int = 4) -> list[str]:
    """Pull quoted/book-title terms, deprioritizing world-generic ones.

    Quoted terms are the primary anchor: the blueprint puts the exact beat
    token in quotes (因果逆乱, 残缺青铜书签). Book titles are secondary.
    """
    seen: list[str] = []
    secondary: list[str] = []
    for rx in (_QUOTED_RE,):
        for m in rx.finditer(text):
            # keep the longest contiguous CJK run so noise like
            # "异常温热+极微弱光芒" collapses to a clean anchor
            runs = _CJK_RUN_RE.findall(m.group(0)[1:-1])
            inner = max(runs, key=len).strip() if runs else ""
            if 2 <= len(inner) <= 12 and inner not in _TOKEN_STOPWORDS and inner not in seen:
                (secondary if any(g in inner for g in _WORLD_GENERIC_TITLES) else seen).append(inner)
    for rx in (_BOOK_RE,):
        for m in rx.finditer(text):
            inner = m.group(0)[1:-1].strip()
            if 2 <= len(inner) <= 12 and inner not in _TOKEN_STOPWORDS and inner not in seen:
                secondary.append(inner)
    # primary (setting-specific quoted terms) first, then secondary
    ordered = [t for t in seen if t not in secondary] + secondary
    return ordered[:limit]


def extract_narrative_beats(blueprint_text: str) -> list[Beat]:
    """Extract must-deliver narrative beats (高潮/转折/收尾 + 植入伏笔).

    Returns beats with descriptions and distinctive verification tokens.
    Blueprints without a section 6 yield []. Beats with no verifiable token
    are dropped (cannot be enforced reliably).
    """
    bp = str(blueprint_text or "")
    if not bp.strip():
        return []
    beats: list[Beat] = []

    plot_section = _extract_section(bp, _PLOT_SECTION_RE)
    if plot_section:
        for label in _BEAT_LABELS:
            body = _extract_labeled(plot_section, label)
            if body and len(body) >= 8:
                toks = _distinctive_tokens(body)
                if toks:
                    beats.append(Beat(label=label, description=body, key_tokens=toks))

    fore_section = _extract_section(bp, _FORESHADOW_SECTION_RE)
    if fore_section:
        for lbl in ("本章植入伏笔", "本章埋伏笔", "植入伏笔"):
            plant = _extract_labeled(fore_section, lbl)
            if plant and len(plant) >= 6:
                toks = _distinctive_tokens(plant)
                if toks:
                    beats.append(Beat(label="植入伏笔", description=plant, key_tokens=toks))
                break

    return beats


def build_beat_contract_prompt(beats: list[Beat]) -> str:
    """Prominent, verifiable narrative-beat contract for the draft prompt."""
    if not beats:
        return ""
    lines = [
        "【本章叙事硬节点·零容忍·最高优先级】",
        "以下剧情节点本章【必须】兑现，缺一不可。禁止软化、回避、降级或替换：",
    ]
    for b in beats:
        desc = b.description[:160].replace("\n", " ")
        lines.append(f"- 【{b.label}】{desc}{'…' if len(b.description) > 160 else ''}")
        if b.key_tokens:
            lines.append(f"    验收锚词（正文必须【原样】出现，禁止意译/替换/升华替代）：{'、'.join(b.key_tokens[:3])}")
            lines.append("    锚词是专有设定词/剧情引线，后续章节依赖其原词建立连贯——不得用看似更高级的表述替代。")
    lines.append(
        "若正文未兑现以上任一节点（任一验收锚词缺失即判定该节点未兑现），视为废稿。"
        "注意：高潮节点不得被反派'一句话全盘推翻'替代；即使主角受阻，本章指定的"
        "实质收获/伏笔也必须发生，且验收锚词必须原样出现在正文中。"
    )
    return "\n".join(lines)


def detect_missing_beats(content: str, beats: list[Beat]) -> list[Beat]:
    """Return beats whose key tokens are ALL absent from content.

    Tolerant: a single present token means the beat landed (avoids false
    alarms from paraphrase). Only flag a beat when every one of its anchors
    is missing — the strong signal of a drifted/deflated beat.
    """
    text = str(content or "")
    missing: list[Beat] = []
    for b in beats:
        if not b.key_tokens:
            continue
        if not any(tok in text for tok in b.key_tokens):
            missing.append(b)
    return missing


def missing_beat_summary(missing: list[Beat]) -> str:
    """Human-readable summary of missing beats (for logging / loop feedback)."""
    if not missing:
        return ""
    parts = []
    for b in missing:
        parts.append(f"{b.label}（缺：{'、'.join(b.key_tokens[:3])}）")
    return "；".join(parts)
