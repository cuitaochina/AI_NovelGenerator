import io, pytest
from novel_generator.finalization import _normalize_quotation_marks

class TestQuoteNormalization:
    def test_ascii_quotes_converted(self):
        text = '"对话内容"'
        result = _normalize_quotation_marks(text)
        assert '"' not in result
        assert chr(0x201c) in result
        assert chr(0x201d) in result

    def test_mixed_quotes_normalized(self):
        # Simulate the pattern found in actual chapters
        text = '他说"你好"。然后她说\u201c再见\u201d。'
        result = _normalize_quotation_marks(text)
        assert '"' not in result
        # Curly quotes from original should be preserved
        assert result.count(chr(0x201c)) + result.count(chr(0x201d)) >= 4

    def test_no_ascii_quotes_unchanged(self):
        text = '没有引号的纯文本。'
        result = _normalize_quotation_marks(text)
        assert result == text

    def test_balanced_output(self):
        # Four ASCII quotes: two dialogue pairs with narrative between
        # Context detection may produce imbalance, but alternation
        # fallback should guarantee balanced output.
        text = '"第一段对话。"他说。"第二段对话。"'
        result = _normalize_quotation_marks(text)
        opens = result.count(chr(0x201c))
        closes = result.count(chr(0x201d))
        assert opens == closes, f"Unbalanced: open={opens}, close={closes}"
        assert '"' not in result, "ASCII quotes remain"

    def test_alternation_first_open_second_close(self):
        # Pure alternation: first quote opens, second closes
        text = '"对话"'
        result = _normalize_quotation_marks(text)
        assert result[0] == chr(0x201c)  # First is opening
        assert result[-1] == chr(0x201d)  # Last is closing

    def test_multiple_pairs_alternate(self):
        text = '"第一段。""第二段。"'
        result = _normalize_quotation_marks(text)
        quotes = [(i, c) for i, c in enumerate(result) if c in (chr(0x201c), chr(0x201d))]
        # Should alternate: open, close, open, close
        for idx, (pos, ch) in enumerate(quotes):
            if idx % 2 == 0:
                assert ch == chr(0x201c), f"Position {idx} should be opening"
            else:
                assert ch == chr(0x201d), f"Position {idx} should be closing"

    def test_preserves_existing_curly_quotes(self):
        text = '\u201c已有的弯引号\u201d'
        result = _normalize_quotation_marks(text)
        assert chr(0x201c) in result
        assert chr(0x201d) in result
        assert '"' not in result
