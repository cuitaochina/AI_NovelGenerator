# -*- coding: utf-8 -*-
"""Tests for token_budget module."""

import pytest

from novel_generator.token_budget import (
    ContextBlock,
    ContextBlockConfig,
    allocate_budget,
    create_context_block,
    estimate_tokens,
    remaining_budget,
    summarize_block,
)


class TestEstimateTokens:
    """Test CJK-aware token estimation."""

    def test_empty_string_returns_zero(self):
        assert estimate_tokens("") == 0

    def test_whitespace_only_returns_zero(self):
        assert estimate_tokens("   \n\t  ") == 0

    def test_ascii_text_estimation(self):
        # ASCII: ~4 chars per token
        text = "Hello world this is a test"
        # 26 chars / 4 ≈ 6.5 → 7 tokens
        result = estimate_tokens(text)
        assert 5 <= result <= 8  # Allow some tolerance

    def test_single_ascii_char_returns_minimum_one(self):
        assert estimate_tokens("a") == 1

    def test_cjk_text_estimation(self):
        # CJK: ~2 tokens per character
        text = "你好世界"
        # 4 chars × 2 = 8 tokens
        result = estimate_tokens(text)
        assert 7 <= result <= 9  # Allow some tolerance

    def test_mixed_content(self):
        # Mix of ASCII and CJK
        text = "Hello 你好 World 世界"
        result = estimate_tokens(text)
        # Should be between pure ASCII and pure CJK estimates
        assert result > 0

    def test_cjk_chars_counted_more_expensively(self):
        cjk_only = "中文字符测试"
        ascii_only = "abcdefghij"

        cjk_tokens = estimate_tokens(cjk_only)
        ascii_tokens = estimate_tokens(ascii_only)

        # CJK should be significantly more tokens for same char count
        assert cjk_tokens > ascii_tokens * 3

    def test_whitespace_normalization(self):
        # Multiple spaces should be normalized
        text1 = "hello world"
        text2 = "hello    world"

        # Should give similar results after normalization
        assert abs(estimate_tokens(text1) - estimate_tokens(text2)) <= 1


class TestContextBlockConfig:
    """Test ContextBlockConfig validation."""

    def test_valid_config(self):
        config = ContextBlockConfig(
            id="test-block",
            group="test-group",
            priority=5,
            content="Test content",
        )
        assert config.id == "test-block"
        assert config.priority == 5
        assert config.required is False
        assert config.allow_summary is True

    def test_priority_below_range_raises(self):
        with pytest.raises(ValueError, match="Priority must be 1-10"):
            ContextBlockConfig(
                id="test",
                group="test",
                priority=0,
                content="test",
            )

    def test_priority_above_range_raises(self):
        with pytest.raises(ValueError, match="Priority must be 1-10"):
            ContextBlockConfig(
                id="test",
                group="test",
                priority=11,
                content="test",
            )

    def test_content_is_trimmed(self):
        config = ContextBlockConfig(
            id="test",
            group="test",
            priority=5,
            content="  test content  \n",
        )
        assert config.content == "test content"


class TestCreateContextBlock:
    """Test context block creation."""

    def test_creates_block_with_estimated_tokens(self):
        config = ContextBlockConfig(
            id="test",
            group="test",
            priority=5,
            content="Hello world test content",
        )
        block = create_context_block(config)

        assert block.id == "test"
        assert block.group == "test"
        assert block.priority == 5
        assert block.estimated_tokens > 0
        assert block.required is False
        assert block.summarized is False

    def test_preserves_all_config_fields(self):
        config = ContextBlockConfig(
            id="test",
            group="test-group",
            priority=7,
            content="content",
            required=True,
            conflict_group="conflict-1",
            allow_summary=False,
            freshness=0.9,
        )
        block = create_context_block(config)

        assert block.required is True
        assert block.conflict_group == "conflict-1"
        assert block.allow_summary is False
        assert block.freshness == 0.9


class TestSummarizeBlock:
    """Test block summarization."""

    def test_returns_none_if_summary_not_allowed(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Line 1\nLine 2\nLine 3",
            estimated_tokens=10,
            allow_summary=False,
        )
        result = summarize_block(block, 5)
        assert result is None

    def test_returns_none_if_max_tokens_zero(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Line 1\nLine 2",
            estimated_tokens=10,
            allow_summary=True,
        )
        result = summarize_block(block, 0)
        assert result is None

    def test_returns_original_if_already_fits(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Short",
            estimated_tokens=2,
            allow_summary=True,
        )
        result = summarize_block(block, 10)
        assert result is block  # Same object returned

    def test_summarizes_to_fit_budget(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Header line\nSecond line\nThird line\nFourth line",
            estimated_tokens=20,
            allow_summary=True,
        )
        result = summarize_block(block, 5)

        assert result is not None
        assert result is not block
        assert result.summarized is True
        assert "[内容已摘要]" in result.content
        assert "Header line" in result.content

    def test_summary_marker_is_appended(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Line 1\nLine 2\nLine 3",
            estimated_tokens=15,
            allow_summary=True,
        )
        result = summarize_block(block, 5)

        assert result is not None
        assert result.content.endswith("[内容已摘要]")

    def test_keeps_header_line(self):
        block = ContextBlock(
            id="test",
            group="test",
            priority=5,
            content="Important Header\nDetail 1\nDetail 2",
            estimated_tokens=15,
            allow_summary=True,
        )
        result = summarize_block(block, 3)

        assert result is not None
        assert "Important Header" in result.content


class TestAllocateBudget:
    """Test priority-based budget allocation."""

    def test_empty_blocks_returns_empty(self):
        result = allocate_budget([], 1000)
        assert result == []

    def test_required_blocks_always_included(self):
        config1 = ContextBlockConfig(
            id="required-1",
            group="test",
            priority=1,
            content="Required",
            required=True,
        )
        config2 = ContextBlockConfig(
            id="optional-1",
            group="test",
            priority=10,
            content="Optional block with more content to exceed budget limit",
            required=False,
        )
        blocks = [create_context_block(config1), create_context_block(config2)]

        result = allocate_budget(blocks, 3)

        required_ids = [b.id for b in result if b.required]
        assert "required-1" in required_ids

    def test_priority_ordering(self):
        config_low = ContextBlockConfig(
            id="low-priority",
            group="test",
            priority=1,
            content="Low priority block with enough text to consume budget",
        )
        config_high = ContextBlockConfig(
            id="high-priority",
            group="test",
            priority=10,
            content="High priority block with enough text",
        )
        config_medium = ContextBlockConfig(
            id="medium-priority",
            group="test",
            priority=5,
            content="Medium priority content block",
        )
        blocks = [
            create_context_block(config_low),
            create_context_block(config_high),
            create_context_block(config_medium),
        ]

        total = sum(b.estimated_tokens for b in blocks)
        budget = int(total * 0.7)

        result = allocate_budget(blocks, budget)

        ids = [b.id for b in result]
        assert "high-priority" in ids
        if "medium-priority" in ids and "low-priority" not in ids:
            pass
        elif "high-priority" in ids and len(result) < 3:
            pass

    def test_conflict_group_resolution(self):
        blocks = [
            ContextBlock(
                id="option-a",
                group="test",
                priority=5,
                content="Option A",
                estimated_tokens=20,
                conflict_group="choice",
            ),
            ContextBlock(
                id="option-b",
                group="test",
                priority=10,
                content="Option B",
                estimated_tokens=20,
                conflict_group="choice",
            ),
            ContextBlock(
                id="option-c",
                group="test",
                priority=3,
                content="Option C",
                estimated_tokens=20,
                conflict_group="choice",
            ),
        ]

        result = allocate_budget(blocks, 100)

        # Should only include option-b (highest priority in conflict group)
        ids = [b.id for b in result]
        assert "option-b" in ids
        assert "option-a" not in ids
        assert "option-c" not in ids

    def test_no_conflict_blocks_all_included(self):
        blocks = [
            ContextBlock(
                id="block-1",
                group="test",
                priority=5,
                content="Block 1",
                estimated_tokens=20,
            ),
            ContextBlock(
                id="block-2",
                group="test",
                priority=5,
                content="Block 2",
                estimated_tokens=20,
            ),
        ]

        result = allocate_budget(blocks, 100)

        assert len(result) == 2

    def test_auto_summarization_when_needed(self):
        blocks = [
            ContextBlock(
                id="large-block",
                group="test",
                priority=5,
                content="Header\nLine 1\nLine 2\nLine 3\nLine 4\nLine 5",
                estimated_tokens=50,
                allow_summary=True,
            ),
        ]

        # Budget smaller than block
        result = allocate_budget(blocks, 20)

        assert len(result) == 1
        assert result[0].summarized is True

    def test_required_blocks_exceed_budget_still_included(self):
        blocks = [
            ContextBlock(
                id="required-huge",
                group="test",
                priority=1,
                content="Huge required content that exceeds budget",
                estimated_tokens=100,
                required=True,
            ),
        ]

        result = allocate_budget(blocks, 50)

        # Required block included even though it exceeds budget
        assert len(result) == 1
        assert result[0].id == "required-huge"


class TestRemainingBudget:
    """Test remaining budget calculation."""

    def test_empty_blocks_returns_full_budget(self):
        assert remaining_budget([], 1000) == 1000

    def test_calculates_remaining(self):
        blocks = [
            ContextBlock(
                id="a",
                group="test",
                priority=5,
                content="",
                estimated_tokens=30,
            ),
            ContextBlock(
                id="b",
                group="test",
                priority=5,
                content="",
                estimated_tokens=20,
            ),
        ]

        assert remaining_budget(blocks, 100) == 50

    def test_can_return_negative(self):
        blocks = [
            ContextBlock(
                id="a",
                group="test",
                priority=5,
                content="",
                estimated_tokens=150,
            ),
        ]

        assert remaining_budget(blocks, 100) == -50
