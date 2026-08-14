# -*- coding: utf-8 -*-
"""Chapter continuity validator - detects text repetition between consecutive chapters."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def _read_json_safe(path: Path, default: Any) -> Any:
    """Safely read JSON file, return default on any error."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


class ChapterContinuityValidator:
    """Validates chapter continuity by detecting repetition between chapter endings and openings.

    Uses Jaccard similarity on character bigrams to detect when a chapter opening
    repeats too much content from the previous chapter's ending.
    """

    def __init__(self, novel_path: str | None = None) -> None:
        """Initialize the validator.

        Args:
            novel_path: Path to the novel project root (contains story_ledger/).
        """
        self._novel_path = Path(novel_path) if novel_path else None
        self._similarity_threshold: float = 0.7
        self._tail_length: int = 300
        self._head_length: int = 300

    def _get_previous_chapter_text(self, chapter_num: int) -> str:
        """Retrieve the previous chapter's text from ledger or fallback txt file.

        Args:
            chapter_num: Current chapter number (will look for chapter_num - 1).

        Returns:
            Previous chapter text, or empty string if not found.
        """
        if self._novel_path is None:
            return ""

        prev_chapter = chapter_num - 1

        ledger_path = (
            self._novel_path / "story_ledger" / "chapters" / f"chapter_{prev_chapter:06d}.json"
        )
        if ledger_path.exists():
            record = _read_json_safe(ledger_path, {})
            if record:
                summary = record.get("chapter_summary", "")
                if len(summary) >= 50:
                    return summary
                excerpt = record.get("chapter_excerpt", "")
                if excerpt:
                    return excerpt

        txt_path = self._novel_path / "chapters" / f"chapter_{prev_chapter}.txt"
        if txt_path.exists():
            try:
                full_text = txt_path.read_text(encoding="utf-8")
                return (
                    full_text[-self._tail_length :]
                    if len(full_text) > self._tail_length
                    else full_text
                )
            except OSError:
                pass

        return ""

    def _char_bigrams(self, text: str) -> set[str]:
        """Generate character bigrams from text after removing CJK punctuation and whitespace.

        Args:
            text: Input text to process.

        Returns:
            Set of character bigram strings.
        """
        cjk_punctuation_pattern = r'[\s\u3000-\u303f\uff00-\uffef，。！？；：""' "【】《》（）…—]"
        cleaned = re.sub(cjk_punctuation_pattern, "", text)

        if len(cleaned) < 2:
            return set()

        return {cleaned[i : i + 2] for i in range(len(cleaned) - 1)}

    def _jaccard_similarity(self, set_a: set[str], set_b: set[str]) -> float:
        """Calculate Jaccard similarity between two sets.

        Args:
            set_a: First set of items.
            set_b: Second set of items.

        Returns:
            Jaccard similarity score between 0.0 and 1.0.
        """
        if not set_a and not set_b:
            return 0.0

        intersection = set_a & set_b
        union = set_a | set_b

        if not union:
            return 0.0

        return len(intersection) / len(union)

    def validate(self, chapter_text: str, chapter_num: int | None = None) -> list[str]:
        """Validate chapter continuity by checking for repetition with previous chapter.

        Args:
            chapter_text: The current chapter's text content.
            chapter_num: Current chapter number (must be >= 2 to check continuity).

        Returns:
            List of error messages (in Chinese) if continuity issues detected.
        """
        errors: list[str] = []

        if chapter_num is None or chapter_num < 2 or self._novel_path is None:
            return errors

        prev_text = self._get_previous_chapter_text(chapter_num)
        if not prev_text:
            return errors

        prev_tail = (
            prev_text[-self._tail_length :] if len(prev_text) > self._tail_length else prev_text
        )
        curr_head = (
            chapter_text[: self._head_length]
            if len(chapter_text) > self._head_length
            else chapter_text
        )

        prev_bigrams = self._char_bigrams(prev_tail)
        curr_bigrams = self._char_bigrams(curr_head)

        similarity = self._jaccard_similarity(prev_bigrams, curr_bigrams)

        if similarity >= self._similarity_threshold:
            errors.append(
                f"章节开头与前章结尾文本重复度过高 (相似度: {similarity:.2f}，阈值: {self._similarity_threshold})"
            )

        return errors


__all__ = ["ChapterContinuityValidator"]
