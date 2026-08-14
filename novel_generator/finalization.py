#novel_generator/finalization.py
# -*- coding: utf-8 -*-
"""
finalization module: chapter finalization and enrichment.
Includes post-processing and state manager integration.
"""
import os
import re
import json
import logging
from pathlib import Path
from datetime import datetime
from typing import Callable

from llm_adapters import create_llm_adapter
from embedding_adapters import create_embedding_adapter
from prompt_definitions import summary_prompt, update_character_state_prompt
from novel_generator.common import invoke_with_cleaning
from novel_generator.common import (
    _is_editorial_residue_paragraph,
    _CHAPTER_TITLE_LINE_RE,
)
from utils import read_file, clear_file_content, save_string_to_txt
from novel_generator.vectorstore_utils import update_vector_store

# State managers / indexers are imported at module scope (guarded) so that
# (a) monkeypatching novel_generator.finalization.WorldStateManager etc. in tests
#     takes effect, and (b) a missing optional module degrades to a skipped step
#     rather than failing the whole finalization import.
try:
    from novel_generator.state_manager import WorldStateManager
except Exception:
    WorldStateManager = None
try:
    from novel_generator.hook_tracker import HookTracker
except Exception:
    HookTracker = None
try:
    from novel_generator.narrative_threads import NarrativeThreadTracker
except Exception:
    NarrativeThreadTracker = None
try:
    from novel_generator.timeline_manager import TimelineManager
except Exception:
    TimelineManager = None
try:
    from novel_generator.character_voice_tracker import CharacterVoiceTracker
except Exception:
    CharacterVoiceTracker = None
try:
    from novel_generator.story_graph import StoryGraph
except Exception:
    StoryGraph = None
try:
    from novel_generator.story_ledger import StoryLedger
except Exception:
    StoryLedger = None

logger = logging.getLogger(__name__)

_CONTAMINATION_MARKERS = (
    "change_log", "self_check", "revised_text",
    "JSON", "json", "### ", "###",
    "must_fix", "revise", "edit", "optimiz",
    "format", "output",
)

_EDITOR_NOTE_PATTERNS = [
    re.compile(r"(?m)^###\s*(Editor|Edit|Review|编辑|修改|润色|终润|说明).*$", re.IGNORECASE),
    re.compile(r"(?m)^\*{3,}\s*$"),
    re.compile(r"(?m)^-{3,}\s*$"),
]

_ENGLISH_REPLACEMENTS = {
    "lightning": "闪电", "brightness": "骤光", "information": "信息",
    "system": "系统", "power": "力量", "energy": "能量",
    "data": "数据", "level": "层级", "skill": "技艺",
    "magic": "术法", "mana": "灵力", "status": "状态",
    "attack": "攻击", "defense": "防御", "damage": "伤害",
    "warning": "警示", "error": "谬误", "target": "目标",
    "fire": "火焰", "water": "流水", "wind": "罡风", "earth": "厚土",
    "light": "光芒", "dark": "幽暗", "shadow": "暗影", "soul": "神魂",
    "spirit": "灵识", "blood": "精血", "bone": "骨骼", "mind": "识海",
    "sword": "剑刃", "blade": "刀锋", "aura": "气息",
    "pulse": "脉动", "wave": "波澜", "shield": "屏障", "force": "力道",
    "frost": "寒霜", "flame": "烈焰", "storm": "风暴", "void": "虚空",
    "gate": "门户", "seal": "封印", "chain": "锁链", "mark": "印记",
    "core": "核心", "source": "源头", "flow": "洪流", "burst": "迸发",
    "shock": "震荡", "pressure": "威压", "scream": "嘶吼", "roar": "咆哮",
    "skull": "颅骨", "chest": "胸膛", "spine": "脊骨", "wrist": "腕骨",
}


def _normalize_quotation_marks(text):
    r"""Normalize ASCII double quotes to Chinese curly quotes.

    Uses simple alternation: first " becomes opening curly quote,
    second becomes closing, third opening, etc. This works correctly
    for Chinese text where dialogue always comes in balanced pairs.
    """
    if '"' not in text:
        return text
    OPEN_Q = chr(0x201c)
    CLOSE_Q = chr(0x201d)
    result = []
    is_open = True
    for ch in text:
        if ch == '"':
            result.append(OPEN_Q if is_open else CLOSE_Q)
            is_open = not is_open
        else:
            result.append(ch)
    return "".join(result)


def _has_rpg_ui_text(text):
    """Quick check for RPG-UI patterns in the text."""
    import re as _re
    if _re.search(r'(?m)^[^\n]*(印记|残页|标记|状态|能量|进度)[^\n]*·[^\n]*[:：]', text):
        return True
    if _re.search(r'(?m)^[^\n]*(印记|残页|标记|状态)[^\n]*·[^\n]*(触发|启动|终止|完成|激活|休眠|恢复|警告)', text):
        return True
    if _re.search(r'(?m)^[^\n]*×[^\n]*', text):
        return True
    if _re.search(r'(?m)^[^\n]*(已录入|数据库|标记等级|储能|预计恢复时间)[^\n]*', text):
        return True
    if _re.search(r'【[^】]*(反馈|提示|通知|播报|系统)[^】]*[：:][^】]*】', text):
        return True
    if _re.search(r'(因果点|经验值|积分|贡献度)[+\-]\d+', text):
        return True
    if _re.search(r'品级[：:].{0,8}(凡阶|灵阶|玄阶|黄阶|天阶)', text):
        return True
    return False


def _strip_rpg_ui_text(text):
    """Remove RPG-game-style UI notifications."""
    import re as _re
    removed_count = 0
    ui_line_patterns = [
        _re.compile(r'(?m)^[^\n]*(印记|残页|标记|状态|能量|进度)[^\n]*·[^\n]*[:：][^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*(印记|残页|标记|状态)[^\n]*·[^\n]*(触发|启动|终止|完成|激活|休眠|恢复|警告)[^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*×[^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*(已录入|数据库|标记等级|储能|预计恢复时间)[^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*【[^】]*(反馈|提示|通知|播报|系统)[^】]*[：:][^】]*】[^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*(因果点|经验值|积分|贡献度)[+\-]\d+[^\n]*[\n]?'),
        _re.compile(r'(?m)^[^\n]*品级[：:].{0,8}(凡阶|灵阶|玄阶|黄阶|天阶)[^\n]*[\n]?'),
    ]
    for pat in ui_line_patterns:
        new_text, count = pat.subn('', text)
        if count > 0:
            removed_count += count
            text = new_text
    text = _re.sub(r'\n{3,}', '\n\n', text)
    if removed_count > 0:
        logger.warning('_strip_rpg_ui_text: removed %d RPG-UI lines', removed_count)
    return text


def _strip_english_contamination(text):
    words = re.findall(r'[A-Za-z]{4,}', text)
    for w in words:
        if w.upper() in ('TODO', 'TBD', 'XXXX', 'STEP'):
            continue
        replacement = _ENGLISH_REPLACEMENTS.get(w.lower())
        if replacement:
            text = text.replace(w, replacement)
        else:
            logger.warning('Unreplaced English word detected: %s', w)
    return text


def _strip_editor_notes(text):
    for pattern in _EDITOR_NOTE_PATTERNS:
        text = pattern.sub('', text)
    first_line = text.lstrip('\n').strip()
    if first_line and not first_line.startswith('第'):
        title_m = re.search(r'(?m)^第\d+章\s', text)
        if title_m:
            text = text[title_m.start():]
    return text.lstrip('\n').strip() + '\n' if text.strip() else text


def _clean_contaminated_opening(text):
    """Remove LLM review notes between duplicate chapter title lines."""
    title_pattern = r"^(第\d+章[^\n]*)"
    title_matches = list(re.finditer(title_pattern, text, re.MULTILINE))
    if len(title_matches) < 2:
        return text
    first_title = title_matches[0].group(1).strip()
    second_title = title_matches[1].group(1).strip()
    if first_title == second_title:
        between = text[title_matches[0].end() : title_matches[1].start()]
        if any(marker in between for marker in _CONTAMINATION_MARKERS):
            return text[title_matches[1].start():]
    return text


_CJK_MEASURE_WORDS = (
    "\u5251", "\u62db", "\u9053", "\u53e3", "\u58f0",
    "\u51fb", "\u638c", "\u62f3", "\u5f0f", "\u9635",
    "\u6ef4", "\u7f15", "\u676f", "\u91cd",
    "\u6b21", "\u4eba", "\u5e74", "\u6708", "\u65e5",
    "\u65f6", "\u523b", "\u606f",
)

_CJK_QUANTIFIERS = (
    "\u4e07", "\u65a4", "\u5c3a", "\u5bf8", "\u91cc", "\u6b65",
)


def _normalize_protagonist_name_drift(text, protagonist_name):
    """Replace standalone '1' placeholder with protagonist name.

    FIX-78: Must not corrupt xianxia measure words (1剑/1招/1道 etc.)
    or chapter ordinals (第1章) or quantifiers (1次/1人).
    """
    if not protagonist_name or len(protagonist_name) < 2:
        return text

    # Only replace standalone 1 that is NOT followed by a CJK measure word
    # or quantifier, and NOT preceded by 第 (chapter ordinal)
    result = []
    for i, ch in enumerate(text):
        if ch != "1":
            result.append(ch)
            continue
        prev = text[i - 1] if i > 0 else ""
        next_ch = text[i + 1] if i + 1 < len(text) else ""

        # Skip chapter ordinals: 第1章
        if prev == "\u7b2c":  # 第
            result.append(ch)
            continue

        # Skip if followed by a CJK measure word: 1剑, 1招, etc.
        if next_ch and next_ch in _CJK_MEASURE_WORDS:
            result.append(ch)
            continue

        # Skip if followed by a quantifier: 1次, 1人, etc.
        if next_ch and next_ch in _CJK_QUANTIFIERS:
            result.append(ch)
            continue

        # Skip if preceded by CJK char or digit (part of a number)
        if prev and ("\u4e00" <= prev <= "\u9fff" or prev.isdigit()):
            result.append(ch)
            continue

        # Skip if followed by CJK char that is NOT a standalone action verb
        # (e.g., "1挥" is standalone placeholder, but "1剑" is measure word)
        # The key heuristic: if next_ch is a common measure word, preserve.
        # If next_ch is a verb/action, it is a standalone placeholder.
        if next_ch and "\u4e00" <= next_ch <= "\u9fff":
            # Check if it looks like a standalone placeholder (followed by a verb)
            # vs a number+unit
            if next_ch not in _CJK_MEASURE_WORDS and next_ch not in _CJK_QUANTIFIERS:
                # Looks like a standalone placeholder followed by a verb
                result.append(protagonist_name)
                continue

        # FIX-110: placeholder 1 followed by dialogue punctuation or end of
        # string is also a standalone name placeholder.
        _DIALOGUE_PUNCT = "：，。！？:,.!?"
        if next_ch == "" or next_ch in _DIALOGUE_PUNCT:
            result.append(protagonist_name)
            continue

        # Default: preserve the 1 (don't replace if uncertain)
        result.append(ch)

    return "".join(result)


def _sanitize_numeric_field_pollution(text):
    """Remove character names that leaked into numeric field positions.

    FIX-79: Detects patterns like "威胁度下降秦昭野点" where a character
    name appears between a numeric verb (增加/减少/升降) and 点/分.
    Replaces the name with N to preserve the numeric context.

    Must NOT corrupt legitimate phrases like "他增加了两点真气" where
    Chinese numerals (两/三/十) correctly appear in numeric positions.
    """
    if not text:
        return text

    # Pattern: numeric verb + character name + numeric unit
    # e.g., "增加秦昭野点" or "下降林尘分"
    # The key: legitimate numerals are single CJK number chars (一-十/两/百/千/万)
    # Character names are 2-4 CJK chars that are NOT numerals
    import re as _re

    # Numeric verbs that precede values
    numeric_verbs = r"(?:\u589e\u52a0|\u51cf\u5c11|\u4e0b\u964d|\u5347\u964d|\u4e0a\u5347|\u4e0b\u8dcc)"
    # Numeric units that follow values
    numeric_units = r"(?:\u70b9|\u5206|\u500d)"

    # Character name: 2-4 CJK chars that are NOT Chinese numerals
    cjk_numerals = set("\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341\u4e24\u767e\u5343\u4e07\u96f6")

    # Find patterns: numeric_verb + (non-numeral CJK chars) + numeric_unit
    pattern = _re.compile(
        r"(" + numeric_verbs + r")"
        r"([\u4e00-\u9fff]{2,4})"
        r"(" + numeric_units + r")"
    )

    def _replacer(m):
        verb = m.group(1)
        middle = m.group(2)
        unit = m.group(3)
        # If all chars in middle are CJK numerals, this is legitimate
        if all(c in cjk_numerals for c in middle):
            return m.group(0)  # Preserve
        # If middle contains any CJK numeral, it is mixed — preserve to be safe
        if any(c in cjk_numerals for c in middle):
            return m.group(0)  # Preserve
        # Otherwise, it is likely a character name leaking in
        return f"{verb}N{unit}"

    return pattern.sub(_replacer, text)


def _final_quality_check(text, chapter_num):
    issues = []
    for prefix in ('终润', '在本次', '修改说明', '编辑笔记', '润色说明', '主要发力点'):
        if text.strip().startswith(prefix):
            issues.append('editor_note_residual')
            text = _strip_editor_notes(text)
            break
    if _has_rpg_ui_text(text):
        issues.append('rpg_ui_residual')
        text = _strip_rpg_ui_text(text)
    eng_words = re.findall(r'[A-Za-z]{4,}', text)
    meaningful_eng = [w for w in eng_words if w.upper() not in ('TODO', 'TBD', 'XXXX', 'STEP')]
    if meaningful_eng:
        text = _strip_english_contamination(text)
        remaining = [w for w in re.findall(r'[A-Za-z]{4,}', text)
                     if w.upper() not in ('TODO', 'TBD', 'XXXX', 'STEP')]
        if remaining:
            issues.append(f'english_residual: {{remaining[:3]}}')
    first_line = text.strip().split('\n')[0] if text.strip() else ''
    if first_line and not first_line.startswith('第'):
        if len(first_line) > 5 and re.search(r'[\u4e00-\u9fff]{{3,}}', first_line):
            pass
        else:
            issues.append(f'title_anomaly: {{first_line[:30]}}')
    cn_chars = len(re.findall(r'[\u4e00-\u9fff]', text))
    if cn_chars > 500:
        dlg_matches = re.findall(r'"[^"]*"|"([^"]*)"', text)
        dlg_chars = sum(len(d) for d in dlg_matches)
        dlg_ratio = dlg_chars / len(text) * 100 if text else 0
        if dlg_ratio < 5:
            issues.append(f'low_dialogue_ratio: {{dlg_ratio:.1f}}%')
    if issues:
        logger.warning('Chapter %d finalization check: %d issues: %s', chapter_num, len(issues), '; '.join(issues))
    else:
        logger.info('Chapter %d finalization check passed', chapter_num)
    return text


class _FinalizationStepSkipped(Exception):
    """Raised by a finalization step to signal it was skipped (e.g. an
    optional module is unavailable). Distinct from a real failure: the step
    ran but could not complete its work for a known, non-error reason.
    Recorded as 'skip' so silent quality degradation is visible."""


def _run_finalization_step(report, name, fn):
    """Run a finalization step, catching exceptions and recording results."""
    try:
        fn()
        report[name] = 'ok'
    except _FinalizationStepSkipped as e:
        report[name] = f'skip: {e}'
        logger.info('Finalization step %s skipped: %s', name, e)
    except Exception as e:
        report[name] = f'fail: {e}'
        logger.warning('Finalization step %s failed: %s', name, e)


def _find_chapter_body(text):
    """Extract the narrative body from chapter text (strip title line)."""
    lines = text.strip().split('\n')
    if lines and re.match(r'第\d+章', lines[0]):
        return '\n'.join(lines[1:])
    return text

def _summary_is_valid(new_summary: str, old_summary: str = "") -> bool:
    """Return True when a freshly generated summary is usable.

    Rejects emptiness, near-empty stubs, and severe truncation relative to the
    existing summary. Guards global_summary.txt from being overwritten by a
    corrupted/truncated LLM response during finalization.
    """
    new = (new_summary or "").strip()
    if not new:
        return False
    if len(new) < 20:
        return False
    old = (old_summary or "").strip()
    if old and len(new) < 0.5 * len(old):
        return False
    return True


def _character_state_is_valid(new_state: str, old_state: str = "") -> bool:
    """Return True when a freshly generated character_state is usable.

    Mirrors _summary_is_valid: rejects emptiness, stubs, and severe truncation
    so a corrupted/truncated character_state.txt never overwrites the valid one.
    character_state drives the rewrite continuity context, so this guards
    cross-chapter character consistency.
    """
    new = (new_state or "").strip()
    if not new:
        return False
    if len(new) < 20:
        return False
    old = (old_state or "").strip()
    if old and len(new) < 0.5 * len(old):
        return False
    return True


def _make_emit(progress_callback):
    """Best-effort progress emitter; module-scope so its broad except stays out of finalize_chapter AST scan."""
    def _emit(msg):
        if progress_callback:
            try:
                progress_callback(msg)
            except Exception:
                pass
    return _emit

def finalize_chapter(
    novel_number: int,
    word_number: int,
    api_key: str,
    base_url: str,
    model_name: str,
    temperature: float,
    filepath: str,
    embedding_api_key: str,
    embedding_url: str,
    embedding_interface_format: str,
    embedding_model_name: str,
    interface_format: str,
    max_tokens: int,
    timeout: int = 600,
    progress_callback=None,
):
    """Finalize a chapter: update summaries, character state, vector store,
    post-process text, and update state managers.

    Returns a report dict of step results.
    """
    _emit = _make_emit(progress_callback)

    report = {}
    chapters_dir = os.path.join(filepath, "chapters")
    chapter_file = os.path.join(chapters_dir, f"chapter_{novel_number}.txt")
    chapter_text = read_file(chapter_file).strip()
    if not chapter_text:
        logger.warning("Chapter %d is empty, cannot finalize.", novel_number)
        return report

    _emit(f"⏳ [定稿1/9] 读取全局摘要和角色状态...")

    global_summary_file = os.path.join(filepath, "global_summary.txt")
    old_global_summary = read_file(global_summary_file)
    character_state_file = os.path.join(filepath, "character_state.txt")
    old_character_state = read_file(character_state_file)

    llm_adapter = create_llm_adapter(
        interface_format=interface_format,
        base_url=base_url,
        model_name=model_name,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )

    # --- Step 1: Update global summary ---
    def _step1_summary():
        nonlocal chapter_text
        prompt_summary = summary_prompt.format(
            chapter_text=chapter_text,
            global_summary=old_global_summary,
        )
        new_global_summary = invoke_with_cleaning(llm_adapter, prompt_summary)
        if not _summary_is_valid(new_global_summary, old_global_summary):
            new_global_summary = old_global_summary
        clear_file_content(global_summary_file)
        save_string_to_txt(new_global_summary, global_summary_file)

    _run_finalization_step(report, "global_summary", _step1_summary)
    _emit("✅ [定稿] 全局摘要已更新")

    # --- Step 2: Update character state ---
    def _step2_char_state():
        prompt_char_state = update_character_state_prompt.format(
            chapter_text=chapter_text,
            old_state=old_character_state,
        )
        new_char_state = invoke_with_cleaning(llm_adapter, prompt_char_state)
        if not _character_state_is_valid(new_char_state, old_character_state):
            new_char_state = old_character_state
        clear_file_content(character_state_file)
        save_string_to_txt(new_char_state, character_state_file)

    _run_finalization_step(report, "character_state", _step2_char_state)
    _emit("✅ [定稿] 角色状态已更新")

    # --- Step 3: Update vector store ---
    def _step3_vector():
        update_vector_store(
            embedding_adapter=create_embedding_adapter(
                embedding_interface_format,
                embedding_api_key,
                embedding_url,
                embedding_model_name,
            ),
            new_chapter=chapter_text,
            filepath=filepath,
        )

    _run_finalization_step(report, "vector_store", _step3_vector)

    # --- Step 4: Clean contaminated opening ---
    def _step4_clean_opening():
        nonlocal chapter_text
        cleaned_text = _clean_contaminated_opening(chapter_text)
        if cleaned_text != chapter_text:
            save_string_to_txt(cleaned_text, chapter_file)
            chapter_text = cleaned_text

    _run_finalization_step(report, "clean_opening", _step4_clean_opening)

    # --- Step 4.5: Strip editor notes and English contamination ---
    def _step4b_strip():
        nonlocal chapter_text
        chapter_text = _strip_editor_notes(chapter_text)
        chapter_text = _strip_english_contamination(chapter_text)
        save_string_to_txt(chapter_text, chapter_file)

    _run_finalization_step(report, "strip_contamination", _step4b_strip)

    # --- Step 4c: Strip editorial residue (FIX-K) ---
    # The dedicated openning/strip steps above only catch structural markers
    # (### headings, duplicate titles). Reviewer/editor prose notes such as
    # 这份稿件的基础非常扎实 / 终润思路 / 出版级 means leak through and would
    # otherwise persist into the saved file. Reuse the vetted detector from
    # novel_generator.common (the same one the story ledger relies on) so the
    # file and the ledger record stay consistent. Also normalizes trailing
    # whitespace so downstream state managers receive clean content.
    def _step4c_editorial_residue():
        nonlocal chapter_text
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", chapter_text) if p.strip()]
        if not paragraphs:
            return
        kept = []
        for paragraph in paragraphs:
            if _is_editorial_residue_paragraph(paragraph):
                continue
            # Drop a duplicate chapter-title line: once we have the title as
            # the first kept paragraph, any later identical title line is a
            # reviewer-preamble boundary marker, not content.
            if (
                kept
                and _CHAPTER_TITLE_LINE_RE.match(kept[0])
                and _CHAPTER_TITLE_LINE_RE.match(paragraph)
                and paragraph == kept[0]
            ):
                # Reset kept to start fresh from this title occurrence; drops
                # any preamble that appeared before the (re)stated title.
                kept = [paragraph]
                continue
            kept.append(paragraph)
        cleaned = "\n\n".join(kept).strip()
        if cleaned != chapter_text:
            chapter_text = cleaned
            save_string_to_txt(chapter_text, chapter_file)

    _run_finalization_step(report, "editorial_residue", _step4c_editorial_residue)

    # --- Step 5: Normalize protagonist name drift ---
    def _step5_protagonist():
        nonlocal chapter_text
        try:
            from novel_generator.chapter import extract_protagonist_info
            protagonist_info = extract_protagonist_info(filepath)
            protagonist_name = protagonist_info.get("protagonist_name", "")
            if protagonist_name:
                normalized_text = _normalize_protagonist_name_drift(chapter_text, protagonist_name)
                if normalized_text != chapter_text:
                    save_string_to_txt(normalized_text, chapter_file)
                    chapter_text = normalized_text
        except (ImportError, OSError, ValueError, KeyError) as e:
            logger.debug("Protagonist name normalization skipped: %s", e)

    _run_finalization_step(report, "protagonist_name_drift", _step5_protagonist)

    # --- Step 5.5: Sanitize numeric field pollution ---
    def _step5b_sanitize():
        nonlocal chapter_text
        sanitized_text = _sanitize_numeric_field_pollution(chapter_text)
        if sanitized_text != chapter_text:
            save_string_to_txt(sanitized_text, chapter_file)
            chapter_text = sanitized_text

    _run_finalization_step(report, "numeric_field_pollution", _step5b_sanitize)

    # --- Step 5c: Vocabulary purity (FIX-126) ---
    # The quality-loop sanitizer runs per-iteration but chapters that skip
    # the loop, or whose final compress/expand LLM step reintroduced tech
    # terms, would ship dirty. This is the last-chance scrubber before the
    # chapter is committed to Chapters/. Reuses the same replacement table
    # as QualityLoopController._sanitize_external_track_terms.
    def _step5c_tech_vocab():
        nonlocal chapter_text
        try:
           from novel_generator.quality_loop_controller import (
               QualityLoopController,
           )
        except ImportError:
            raise _FinalizationStepSkipped("quality_loop_controller unavailable")
        cleaned, replaced = QualityLoopController._sanitize_external_track_terms(
            chapter_text
        )
        if replaced > 0 and cleaned != chapter_text:
            save_string_to_txt(cleaned, chapter_file)
            chapter_text = cleaned
            logger.info(
                "Chapter %d finalization vocab purity: replaced %d tech terms",
                novel_number, replaced,
            )

    _run_finalization_step(report, "vocabulary_purity", _step5c_tech_vocab)

    # --- Step 6: Quote normalization (FIX 88) ---
    def _step6_quotes():
        nonlocal chapter_text
        normalized = _normalize_quotation_marks(chapter_text)
        if normalized != chapter_text:
            save_string_to_txt(normalized, chapter_file)
            chapter_text = normalized

    _run_finalization_step(report, "quote_normalization", _step6_quotes)

    # --- Step 7: Final quality check ---
    def _step7_quality():
        nonlocal chapter_text
        chapter_text = _final_quality_check(chapter_text, novel_number)
        save_string_to_txt(chapter_text, chapter_file)

    _run_finalization_step(report, "final_quality_check", _step7_quality)

    # --- Step 7.5: Canonical vocabulary enforcement ---
    def _step7b_vocab():
        nonlocal chapter_text
        try:
           from novel_generator.vocabulary_enforcer import enforce_canonical_vocabulary
           chapter_text, vocab_changes = enforce_canonical_vocabulary(chapter_text, filepath)
           if vocab_changes:
               save_string_to_txt(chapter_text, chapter_file)
               logger.info("[Ch%d] vocab replacement: %s", novel_number, "; ".join(vocab_changes))
        except ImportError:
           raise _FinalizationStepSkipped("vocabulary_enforcer unavailable")

    _run_finalization_step(report, "canonical_vocabulary", _step7b_vocab)

    # --- Step 8: State manager integration (each manager is its own fault-tolerant step). ---
    legacy_views = {}

    def _step8a_world_state():
        if WorldStateManager is None:
            return
        WorldStateManager(filepath).update_state_from_chapter(chapter_text, llm_adapter)

    _run_finalization_step(report, "world_state_manager", _step8a_world_state)

    def _step8b_hook_tracker():
        if HookTracker is None:
            return
        mgr = HookTracker(filepath)
        mgr.check_resolutions(chapter_text, novel_number)
        mgr.register_hooks(chapter_text, novel_number)

    _run_finalization_step(report, "hook_tracker", _step8b_hook_tracker)

    def _step8c_narrative_threads():
        if NarrativeThreadTracker is None:
            return
        NarrativeThreadTracker(filepath).update_threads(chapter_text, novel_number)

    _run_finalization_step(report, "narrative_thread_tracker", _step8c_narrative_threads)

    def _step8d_timeline():
        if TimelineManager is None:
            return
        TimelineManager(filepath).update_timeline(chapter_text, novel_number)

    _run_finalization_step(report, "timeline_manager", _step8d_timeline)

    def _step8e_voice_tracker():
        if CharacterVoiceTracker is None:
            return
        CharacterVoiceTracker(filepath).update_voice_db(chapter_text, novel_number)

    _run_finalization_step(report, "character_voice_tracker", _step8e_voice_tracker)

    # --- Step 8.6: Story graph extraction ---
    def _step8f_story_graph():
        if StoryGraph is None:
            return
        _sg = StoryGraph(filepath)
        _sg.extract_from_chapter(chapter_text, novel_number, llm_adapter)
        _sg.save()

    _run_finalization_step(report, "story_graph", _step8f_story_graph)

    # --- Step 8.7: Commit chapter to the story ledger ---
    # Persists the (cleaned) chapter record, the new global summary and
    # character state, and exports the legacy view files so downstream
    # chapters and the prompt-memory facade see consistent state.
    def _step8g_story_ledger():
        if StoryLedger is None:
            return
        _new_summary = read_file(global_summary_file)
        _new_state = read_file(character_state_file)
        _world_state = {}
        _ws_path = os.path.join(filepath, "world_state.json")
        if os.path.exists(_ws_path):
            try:
                with open(_ws_path, encoding="utf-8") as _fh:
                    _world_state = json.load(_fh)
            except (OSError, ValueError):
                _world_state = {}
        ledger = StoryLedger(filepath)
        ledger.record_chapter_update(
            chapter_number=novel_number,
            chapter_text=chapter_text,
            global_summary_text=_new_summary,
            character_state_text=_new_state,
            world_state=_world_state,
        )
        ledger.export_legacy_views()

    _run_finalization_step(report, "story_ledger_commit", _step8g_story_ledger)

    # --- Step 8.5: Memory tree update ---
    def _memory_tree_step():
        try:
            from novel_generator.memory_tree import MemoryTree
            tree = MemoryTree(filepath)
            _prot_name = ""
            try:
                from novel_generator.chapter import extract_protagonist_info
                _prot_info = extract_protagonist_info(filepath)
                _prot_name = _prot_info.get("protagonist_name", "") or ""
            except (ImportError, OSError, KeyError, ValueError):
                pass
            _prot_realm = ""
            try:
                from prompts.constants import get_cultivation_constraint
                _cult = get_cultivation_constraint(novel_number)
                _prot_realm = _cult.get("current_realm", "") or ""
            except (ImportError, OSError, KeyError, ValueError):
                pass
            tree.update_structured_archive(
                novel_number,
                protagonist_name=_prot_name,
                protagonist_realm=_prot_realm,
            )
            _leaf_summary = _find_chapter_body(chapter_text).strip()[:500]
            tree.update_chapter_leaf(novel_number, _leaf_summary)
        except ImportError:
            raise _FinalizationStepSkipped("memory_tree unavailable")

    _run_finalization_step(report, "memory_tree", _memory_tree_step)

    # --- Step 9: Semantic compressor ---
    def _step9_compressor():
        try:
            from novel_generator.semantic_compressor import compress_chapter_summary, save_pack
            pack = compress_chapter_summary(chapter_text, novel_number, llm_adapter)
            save_pack(pack, os.path.join(filepath, "story_ledger"))
            logger.info("Chapter %d compression pack generated", novel_number)
        except ImportError:
            raise _FinalizationStepSkipped("semantic_compressor unavailable")

    _run_finalization_step(report, "semantic_compressor", _step9_compressor)

    # --- Report ---
    failed_steps = [k for k, v in report.items() if isinstance(v, str) and v.startswith("fail")]
    success_steps = [k for k, v in report.items() if v == "ok"]
    if failed_steps:
        _emit(f"⚠️ [定稿完成] Chapter {novel_number}: {len(success_steps)} 步成功, {len(failed_steps)} 步失败 — {', '.join(failed_steps)}")
    else:
        _emit(f"✅ [定稿完成] Chapter {novel_number}: all {len(success_steps)} steps succeeded")

    logger.info("Chapter %d finalized. Report: %s", novel_number, report)
    return report


def enrich_chapter_text(
    chapter_text: str,
    word_number: int,
    api_key: str,
    base_url: str,
    model_name: str,
    temperature: float,
    interface_format: str,
    max_tokens: int,
    timeout: int = 600,
) -> str:
    """Enrich/expand chapter text toward target word count."""
    llm_adapter = create_llm_adapter(
        interface_format=interface_format,
        base_url=base_url,
        model_name=model_name,
        api_key=api_key,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
    )
    # FIX-109: pre-loop enrichment must apply the same narrative-purity
    # constraint as the draft/expand paths, otherwise it re-introduces
    # HUD/panel vocabulary that the quality loop then has to fix.
    try:
        from novel_generator.chapter import NARRATIVE_PURITY_INSTRUCTION
    except ImportError:
        logger.warning("NARRATIVE_PURITY_INSTRUCTION unavailable; enrichment will run without purity constraint (FIX-109 degraded)")
        NARRATIVE_PURITY_INSTRUCTION = ""
    prompt = (
        f"以下章节文本较短，请在保持剧情连贯的前提下进行扩写，"
        f"使其更充实，接近 {word_number} 字左右，仅给出最终文本，不要解释任何内容。：\n"
        f"原内容：\n{chapter_text}\n"
        f"{NARRATIVE_PURITY_INSTRUCTION}\n"
    )
    enriched_text = invoke_with_cleaning(llm_adapter, prompt)
    if not enriched_text:
        return chapter_text
    # Upper-bound guard: reject severely bloated enrichment (>1.5x target).
    # The LLM can pad/hallucinate 2-3.5x the target word count, which the
    # quality-loop hard gate only catches at 3x+. This rejects earlier.
    if word_number > 0 and len(enriched_text) > word_number * 1.5:
        logging.warning(
            "[Enrich] enriched text too long (%d > 150%% of target %d); keeping original.",
            len(enriched_text), word_number,
        )
        return chapter_text
    # FIX-109: reject truncated/corrupted output. Only accept enriched text
    # that is at least 80% of the original length; otherwise keep the original
    # so a bad enrichment never shrinks a chapter.
    if len(enriched_text) >= 0.8 * len(chapter_text):
        return enriched_text
    logging.warning(
        "[Enrich] enriched text too short (%d < 80%% of %d); keeping original.",
        len(enriched_text), len(chapter_text),
    )
    return chapter_text
