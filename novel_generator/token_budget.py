# -*- coding: utf-8 -*-
"""
Token Budget - CJK-aware token estimation and context block management.

Ported from TypeScript contextBudget.ts with CJK optimization.
Uses heuristic token estimation instead of real tokenizer (tiktoken).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


# CJK Unicode ranges for efficient detection
CJK_RANGES = [
    (0x4E00, 0x9FFF),  # CJK Unified Ideographs
    (0x3400, 0x4DBF),  # CJK Unified Ideographs Extension A
    (0x20000, 0x2A6DF),  # CJK Unified Ideographs Extension B
    (0x2A700, 0x2B73F),  # CJK Unified Ideographs Extension C
    (0x2B740, 0x2B81F),  # CJK Unified Ideographs Extension D
    (0x2B820, 0x2CEAF),  # CJK Unified Ideographs Extension E
    (0x2CEB0, 0x2EBEF),  # CJK Unified Ideographs Extension F
    (0x30000, 0x3134F),  # CJK Unified Ideographs Extension G
    (0xF900, 0xFAFF),  # CJK Compatibility Ideographs
    (0x2F800, 0x2FA1F),  # CJK Compatibility Ideographs Supplement
    (0x3000, 0x303F),  # CJK Symbols and Punctuation
    (0xFF00, 0xFFEF),  # Halfwidth and Fullwidth Forms
    (0xAC00, 0xD7AF),  # Hangul Syllables
    (0x3040, 0x309F),  # Hiragana
    (0x30A0, 0x30FF),  # Katakana
]


def _is_cjk_char(char: str) -> bool:
    """Check if a character is CJK using Unicode ranges."""
    code_point = ord(char)
    for start, end in CJK_RANGES:
        if start <= code_point <= end:
            return True

    # Also check using unicodedata category for CJK ideographs
    # 'Lo' = Letter, Other (includes CJK ideographs)
    category = unicodedata.category(char)
    if category == "Lo":
        # Additional check to avoid false positives for non-CJK Lo chars
        name = unicodedata.name(char, "")
        if any(term in name for term in ["CJK", "IDEOGRAPH", "HIRAGANA", "KATAKANA", "HANGUL"]):
            return True

    return False


def estimate_tokens(text: str) -> int:
    """
    Estimate token count for text with CJK-aware calculation.

    Strategy:
    - CJK characters: ~2 tokens each (more complex, multi-token)
    - ASCII/other characters: ~0.25 tokens each (~4 chars per token)
    - Whitespace is normalized before counting

    Args:
        text: Input text to estimate tokens for

    Returns:
        Estimated token count (minimum 1 for non-empty text)
    """
    if not text:
        return 0

    # Normalize whitespace: collapse multiple spaces, strip leading/trailing
    normalized = re.sub(r"\s+", " ", text).strip()

    if not normalized:
        return 0

    cjk_count = 0
    non_cjk_count = 0

    for char in normalized:
        if _is_cjk_char(char):
            cjk_count += 1
        else:
            non_cjk_count += 1

    # CJK: ~2 tokens per character
    # ASCII/other: ~0.25 tokens per character (4 chars = 1 token)
    estimated = (cjk_count * 2) + (non_cjk_count / 4)

    # Minimum 1 token for non-empty text
    return max(1, int(estimated + 0.5))  # Round to nearest integer


@dataclass
class ContextBlockConfig:
    """Configuration for creating a context block."""

    id: str
    group: str
    priority: int  # 1-10, higher = more important
    content: str
    required: bool = False
    conflict_group: str | None = None
    allow_summary: bool = True
    freshness: float | None = None  # Higher = more recent/relevant

    def __post_init__(self) -> None:
        # Validate priority range
        if not 1 <= self.priority <= 10:
            raise ValueError(f"Priority must be 1-10, got {self.priority}")
        # Trim content
        self.content = self.content.strip()


@dataclass
class ContextBlock:
    """A context block with estimated token count."""

    id: str
    group: str
    priority: int
    content: str
    estimated_tokens: int
    required: bool = False
    conflict_group: str | None = None
    allow_summary: bool = True
    freshness: float | None = None
    summarized: bool = False

    @classmethod
    def from_config(cls, config: ContextBlockConfig) -> ContextBlock:
        """Create a ContextBlock from a ContextBlockConfig."""
        return cls(
            id=config.id,
            group=config.group,
            priority=config.priority,
            content=config.content.strip(),
            estimated_tokens=estimate_tokens(config.content),
            required=config.required,
            conflict_group=config.conflict_group,
            allow_summary=config.allow_summary,
            freshness=config.freshness,
            summarized=False,
        )


def create_context_block(config: ContextBlockConfig) -> ContextBlock:
    """
    Create a context block from configuration.

    Args:
        config: Configuration for the context block

    Returns:
        A new ContextBlock with estimated tokens
    """
    return ContextBlock.from_config(config)


def summarize_block(block: ContextBlock, max_tokens: int) -> ContextBlock | None:
    """
    Summarize a context block to fit within token budget.

    Uses line-by-line truncation: keeps the header (first line) and as many
    subsequent lines as fit within the budget. Appends a summary marker.

    Args:
        block: The context block to summarize
        max_tokens: Maximum tokens allowed for the summarized content

    Returns:
        A new summarized ContextBlock, or None if summarization not possible
    """
    if not block.allow_summary or max_tokens <= 0:
        return None

    lines = [line.strip() for line in block.content.split("\n") if line.strip()]

    if not lines:
        return None

    header = lines[0]
    body = lines[1:]
    summary_lines = [header]
    used_tokens = estimate_tokens(header)

    for line in body:
        line_tokens = estimate_tokens(line)
        if used_tokens + line_tokens > max_tokens:
            break
        summary_lines.append(line)
        used_tokens += line_tokens

    # If everything fits and original was already within budget, return original
    if len(summary_lines) == len(lines) and block.estimated_tokens <= max_tokens:
        return block

    # Append summary marker
    summary_marker = "[内容已摘要]"
    marker_tokens = estimate_tokens(summary_marker)

    # If marker doesn't fit, we need to trim more
    while summary_lines and used_tokens + marker_tokens > max_tokens and len(summary_lines) > 1:
        removed = summary_lines.pop()
        used_tokens -= estimate_tokens(removed)

    if len(summary_lines) < 1:
        return None

    # Build summarized content
    summarized_content = "\n".join(summary_lines) + f"\n{summary_marker}"

    return ContextBlock(
        id=block.id,
        group=block.group,
        priority=block.priority,
        content=summarized_content,
        estimated_tokens=estimate_tokens(summarized_content),
        required=block.required,
        conflict_group=block.conflict_group,
        allow_summary=block.allow_summary,
        freshness=block.freshness,
        summarized=True,
    )


def allocate_budget(
    blocks: list[ContextBlock],
    total_budget: int,
) -> list[ContextBlock]:
    """
    Allocate token budget across context blocks using priority-based selection.

    Algorithm:
    1. Always include all required blocks (they cannot be dropped)
    2. Resolve conflict groups: keep only the highest priority block in each group
    3. Sort non-required blocks by priority (descending)
    4. Add blocks until budget exhausted
    5. Auto-summarize blocks that exceed remaining budget

    Args:
        blocks: List of context blocks to allocate
        total_budget: Total token budget available

    Returns:
        List of allocated (and possibly summarized) context blocks
    """
    if not blocks:
        return []

    # Separate required and optional blocks
    required_blocks = [b for b in blocks if b.required]
    optional_blocks = [b for b in blocks if not b.required]

    # Resolve conflict groups among optional blocks
    # Keep highest priority block in each conflict group
    conflict_winners: dict[str, ContextBlock] = {}
    no_conflict: list[ContextBlock] = []

    for block in optional_blocks:
        if block.conflict_group:
            existing = conflict_winners.get(block.conflict_group)
            if existing is None or block.priority > existing.priority:
                conflict_winners[block.conflict_group] = block
        else:
            no_conflict.append(block)

    # Combine conflict winners with no-conflict blocks
    resolved_optional = list(conflict_winners.values()) + no_conflict

    # Sort optional blocks by priority (descending), then by freshness (descending)
    resolved_optional.sort(key=lambda b: (b.priority, b.freshness or 0), reverse=True)

    # Calculate tokens used by required blocks
    required_tokens = sum(b.estimated_tokens for b in required_blocks)
    remaining_budget = total_budget - required_tokens

    # If required blocks exceed budget, still include them but log warning
    # (required blocks are mandatory)
    result: list[ContextBlock] = list(required_blocks)

    # Add optional blocks within remaining budget
    for block in resolved_optional:
        if remaining_budget <= 0:
            break

        if block.estimated_tokens <= remaining_budget:
            # Block fits entirely
            result.append(block)
            remaining_budget -= block.estimated_tokens
        elif block.allow_summary:
            # Try to summarize to fit
            summarized = summarize_block(block, remaining_budget)
            if summarized:
                result.append(summarized)
                remaining_budget -= summarized.estimated_tokens

    return result


def remaining_budget(blocks: list[ContextBlock], total_budget: int) -> int:
    """
    Calculate remaining token budget after allocating blocks.

    Args:
        blocks: List of context blocks
        total_budget: Total token budget

    Returns:
        Remaining tokens (may be negative if budget exceeded)
    """
    used = sum(b.estimated_tokens for b in blocks)
    return total_budget - used


# Convenience function for batch token estimation
def estimate_total_tokens(texts: list[str]) -> int:
    """
    Estimate total tokens for multiple texts.

    Args:
        texts: List of text strings

    Returns:
        Total estimated token count
    """
    return sum(estimate_tokens(text) for text in texts)
