"""Blueprint text processing utilities.

Extracted from `novel_generator/blueprint.py` (5438 lines) as part of the
P1-#1 refactor. These are pure text-processing helpers that do not depend
on `StrictChapterGenerator` state and are independently testable.

See `docs/archive/root_reports/BLUEPRINT_REFACTOR_PLAN.md` for the full
extraction strategy.
"""

from __future__ import annotations

import hashlib
import re


def normalize_consistency_text(text: str) -> str:
    """Collapse common synonyms into canonical forms for consistency checks.

    Death synonyms (陨落/殒落/殒命/死亡) collapse to 身死; manifestation
    synonyms (显化/显现) collapse to 显字; first-occurrence synonyms
    (首次/首度) collapse to 第一次. Whitespace is stripped; None becomes
    an empty string before processing.

    Args:
        text: Input text, possibly None.

    Returns:
        Canonicalized text with synonyms collapsed.
    """
    normalized = str(text or "").strip()
    replacements = {
        "陨落": "身死",
        "殒落": "身死",
        "殒命": "身死",
        "死亡": "身死",
        "显化": "显字",
        "显现": "显字",
        "首次": "第一次",
        "首度": "第一次",
    }
    for source, target in replacements.items():
        normalized = normalized.replace(source, target)
    return normalized


def compute_token_jaccard(
    tokens_a: list[str], tokens_b: list[str]
) -> tuple[float, list[str]]:
    """Compute Jaccard similarity between two token lists.

    Tokens are deduplicated into sets; empty/None entries are filtered.
    The overlap is returned sorted by descending length then lexical order
    so longer, more specific tokens appear first.

    Args:
        tokens_a: First token list.
        tokens_b: Second token list.

    Returns:
        Tuple of (similarity_score in [0.0, 1.0], sorted_overlap_list).
        Returns (0.0, []) if either input set is empty.
    """
    set_a = {token for token in tokens_a if token}
    set_b = {token for token in tokens_b if token}
    if not set_a or not set_b:
        return 0.0, []

    overlap = sorted(set_a & set_b, key=lambda token: (-len(token), token))
    union_size = len(set_a | set_b)
    if union_size <= 0:
        return 0.0, overlap
    return len(overlap) / union_size, overlap


def hash_text(text: str) -> str:
    """Compute SHA-256 hex digest of UTF-8 encoded text.

    None or empty input is treated as an empty string.

    Args:
        text: Input text, possibly None.

    Returns:
        Lowercase hex SHA-256 digest.
    """
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def extract_directory_chapter_numbers(directory_text: str) -> list[int]:
    """Extract chapter numbers from a directory text.

    Looks for lines like "第N章" optionally followed by separator (- – — : ：)
    and title text. Falls back to bare "第N章" headers (no separator, no
    title) if the primary pattern finds nothing.

    Note: "第N章 标题" (space-separated, no separator char) is NOT matched
    by either pattern — this is intentional behavior preserved from the
    original implementation. Use the bare form "第N章" (line ends after 章)
    or add a separator character.

    Args:
        directory_text: Multi-line directory text.

    Returns:
        List of chapter numbers in document order. Empty if no match or
        empty/None input.
    """
    text = str(directory_text or "").strip()
    if not text:
        return []
    chapter_pattern = r"(?m)^(?:#+\s*)?(?:\*\*)?\s*第\s*(\d+)\s*章(?:\s*[-–—:：]\s*[^\n]*)?\s*(?:\*\*)?\s*$"
    numbers = [int(num) for num in re.findall(chapter_pattern, text)]
    if numbers:
        return numbers
    fallback_pattern = r"(?m)^(?:#+\s*)?(?:\*\*)?\s*第\s*(\d+)\s*章\s*(?:\*\*)?\s*$"
    return [int(num) for num in re.findall(fallback_pattern, text)]


def iter_chapter_blocks(content: str) -> list[tuple[int, int, int]]:
    """Locate chapter header positions and return (num, start, end) tuples.

    Scans for headers matching "第N章" (with optional markdown prefix, bold
    markers, or separator + title). The end of each block is the start of
    the next header, or the end of content for the final block.

    Args:
        content: Multi-line text containing chapter headers.

    Returns:
        List of (chapter_num, start_offset, end_offset) tuples. Empty if
        input is falsy or no headers are found.
    """
    if not content:
        return []

    header_pattern = re.compile(
        r"(?m)^(?:#+\s*)?(?:\*\*)?\s*第\s*(\d+)\s*章(?:\s*[-–—:：]\s*[^\n*]+)?\s*(?:\*\*)?\s*$"
    )
    headers = list(header_pattern.finditer(content))
    if not headers:
        return []

    blocks: list[tuple[int, int, int]] = []
    for idx, match in enumerate(headers):
        chapter_num = int(match.group(1))
        start = match.start()
        end = headers[idx + 1].start() if idx + 1 < len(headers) else len(content)
        blocks.append((chapter_num, start, end))
    return blocks


def extract_chapter_titles_only(
    existing_content: str, max_chapters: int = 10
) -> str:
    """Extract recent chapter titles from existing directory content.

    Iterates lines in reverse so the most recent chapters appear first in
    the returned list. Returns a formatted string with a header explaining
    the list is for continuity reference, with a warning that the latest
    chapter's title matters most for承上 (carry-over) references.

    Args:
        existing_content: Multi-line directory content.
        max_chapters: Maximum number of titles to include.

    Returns:
        Formatted string starting with an explanatory header followed by
        one title per line. Empty string if input is empty or no titles
        matched.
    """
    if not existing_content:
        return ""

    patterns = [
        r'^(第\d+章[：\s\-——]+.+?)(?:\n|$)',
        r'^第(\d+)章[：\s\-——]*(.+?)(?:\n|$)',
        r'^【(.+?)】.*?章节.*?[:：](.+?)(?:\n|$)',
    ]

    titles = []
    seen_chapters = set()

    all_lines = existing_content.split('\n')
    for line in reversed(all_lines):
        line = line.strip()
        if not line:
            continue

        for pattern in patterns:
            match = re.match(pattern, line)
            if match:
                if '第' in line and '章' in line:
                    title = line
                    chapter_match = re.search(r'第(\d+)章', title)
                    if chapter_match:
                        chapter_num = chapter_match.group(1)
                        if chapter_num not in seen_chapters:
                            seen_chapters.add(chapter_num)
                            titles.insert(0, title)
                break

        if len(titles) >= max_chapters:
            break

    if titles:
        result = "以下是已生成章节的标题列表（仅用于了解剧情连贯性，⚠️最近一章的标题最重要，承上必须引用）：\n"
        result += "\n".join(titles)
        return result
    else:
        return ""


def detect_location_placeholder_tokens(location_text: str) -> list[str]:
    """Detect placeholder tokens in a location/定位 field.

    Scans for five placeholder patterns commonly left by LLMs:
      - "第X卷" (volume number placeholder)
      - "子幕X" (sub-arc placeholder)
      - "卷名待定" (volume name TBD)
      - "待定" (generic TBD, with optional bracket wrapping)
      - "TBD" or "TODO" (English placeholders)

    Args:
        location_text: Single location field value.

    Returns:
        List of hit labels (in definition order). Empty if input is empty
        or no placeholder matched.
    """
    text = str(location_text or "").strip()
    if not text:
        return []

    checks: list[tuple[str, str]] = [
        ("第X卷", r"第\s*[XxＸｘ]\s*卷"),
        ("子幕X", r"子幕\s*[XxＸｘ]"),
        ("卷名待定", r"卷名\s*待定"),
        ("待定", r"(?:\[|\(|（)?\s*待定\s*(?:\]|\)|）)?"),
        ("TBD/TODO", r"\b(?:TBD|TODO)\b"),
    ]
    hits: list[str] = []
    for label, pattern in checks:
        if re.search(pattern, text, flags=re.IGNORECASE):
            hits.append(label)
    return hits


def extract_chapter_number_from_content(content: str) -> int:
    """Extract the first chapter number from arbitrary content.

    Tries multiple patterns in order: "第N章", "chapter N", "N、",
    "【第N章】" / "【N章】". Returns the first match found.

    Args:
        content: Text that may contain a chapter reference.

    Returns:
        The first matched chapter number. Returns 1 (default) if no pattern
        matches or if matched group is not a valid integer.
    """
    patterns = [
        r"第\s*(\d+)\s*章",
        r"chapter\s*(\d+)",
        r"(\d+)\s*、",
        r"【\s*第?\s*(\d+)\s*章\s*】"
    ]

    for pattern in patterns:
        match = re.search(pattern, content, re.IGNORECASE)
        if match:
            try:
                return int(match.group(1))
            except (ValueError, IndexError):
                continue

    return 1  # 默认返回第1章


def extract_single_chapter(content: str, chapter_num: int) -> str:
    """Extract the text of a single chapter from multi-chapter content.

    Locates the chapter header via :func:`iter_chapter_blocks` and returns
    the slice from the header start to the next header (or end of content),
    stripped of leading/trailing whitespace.

    Args:
        content: Multi-chapter text.
        chapter_num: Chapter number to extract.

    Returns:
        The chapter block text, stripped. Empty string if input is falsy
        or the chapter is not found.
    """
    if not content:
        return ""

    for num, start, end in iter_chapter_blocks(content):
        if num == chapter_num:
            return content[start:end].strip()
    return ""


def extract_chapter_range_content(
    content: str, start_chapter: int, end_chapter: int
) -> str:
    """Extract chapters in an inclusive range, joined by blank lines.

    If ``end_chapter < start_chapter`` the two are swapped automatically.
    Each chapter block is stripped individually; empty blocks are skipped.

    Args:
        content: Multi-chapter text.
        start_chapter: First chapter to include.
        end_chapter: Last chapter to include.

    Returns:
        Concatenated chapter blocks separated by ``\\n\\n``. Empty string
        if input is falsy or no chapters in range are found.
    """
    if not content:
        return ""
    start = int(start_chapter)
    end = int(end_chapter)
    if end < start:
        start, end = end, start

    selected_blocks: list[str] = []
    for num, block_start, block_end in iter_chapter_blocks(content):
        if start <= int(num) <= end:
            selected_blocks.append(content[block_start:block_end].strip())
    return "\n\n".join([blk for blk in selected_blocks if blk]).strip()


def dedupe_required_sections_in_block(chapter_block: str) -> tuple[str, int]:
    """Deduplicate the seven canonical required sections in a chapter block.

    Only sections named exactly matching the canonical list (1.基础元信息,
    2.张力与冲突, 3.匠心思维应用, 4.伏笔与信息差, 5.暧昧与修罗场,
    6.剧情精要, 7.衔接设计) are deduplicated — non-canonical section names
    (e.g. a stray "8. …") are preserved as-is. The first occurrence of
    each canonical section is kept; later duplicates are removed. Excess
    blank lines (4+) introduced by removal are collapsed to two.

    Args:
        chapter_block: Single chapter block text.

    Returns:
        Tuple of (deduplicated_block, removed_count). If no duplicates
        were removed, the original block is returned unchanged with count 0.
    """
    if not chapter_block:
        return chapter_block, 0

    required_lookup = {
        1: "基础元信息",
        2: "张力与冲突",
        3: "匠心思维应用",
        4: "伏笔与信息差",
        5: "暧昧与修罗场",
        6: "剧情精要",
        7: "衔接设计",
    }
    section_pattern = re.compile(r"(?m)^\s*(?:##\s*)?([1-7])\.\s*([^\n]+?)\s*$")
    matches = list(section_pattern.finditer(chapter_block))
    if not matches:
        return chapter_block, 0

    rebuilt_parts: list[str] = []
    cursor = 0
    removed_duplicates = 0
    seen_required: set[tuple[int, str]] = set()

    for idx, match in enumerate(matches):
        seg_start = match.start()
        seg_end = matches[idx + 1].start() if idx + 1 < len(matches) else len(chapter_block)

        if cursor < seg_start:
            rebuilt_parts.append(chapter_block[cursor:seg_start])

        section_num = int(match.group(1))
        section_name = match.group(2).strip()
        segment = chapter_block[seg_start:seg_end]

        canonical_name = required_lookup.get(section_num)
        if canonical_name and section_name == canonical_name:
            key = (section_num, canonical_name)
            if key in seen_required:
                removed_duplicates += 1
            else:
                seen_required.add(key)
                rebuilt_parts.append(segment)
        else:
            rebuilt_parts.append(segment)

        cursor = seg_end

    if cursor < len(chapter_block):
        rebuilt_parts.append(chapter_block[cursor:])

    if removed_duplicates <= 0:
        return chapter_block, 0

    deduped = "".join(rebuilt_parts)
    deduped = re.sub(r"\n{4,}", "\n\n\n", deduped).strip()
    return deduped, removed_duplicates


__all__ = [
    "normalize_consistency_text",
    "compute_token_jaccard",
    "hash_text",
    "extract_directory_chapter_numbers",
    "iter_chapter_blocks",
    "extract_chapter_titles_only",
    "detect_location_placeholder_tokens",
    "extract_chapter_number_from_content",
    "extract_single_chapter",
    "extract_chapter_range_content",
    "dedupe_required_sections_in_block",
]
