# -*- coding: utf-8 -*-
"""Regression: style-polisher 元文本泄漏到正文（chapter_12 实测）。

背景：文笔润色模型（LoRA-Qwen 4B）无视 "不要输出任何说明" 的指令，
在正文前吐出 "这里是为您【终润定稿】的出版级章节……（剔除现代感词汇，
如"物理结构""认知层""放大镜"等）……" 这类编辑自述 preamble，
并连带把禁用科技词带进正文。`_is_editorial_residue_paragraph` 未识别该句式，
导致 finalization step4c（段落级编辑残留清理）与 story_ledger 双双放行。

本测试断言该 preamble 被识别为编辑残留，从而被既有清理流程丢弃。
"""
from __future__ import annotations

import re

from novel_generator.finalization import _is_editorial_residue_paragraph

# 来自 wxhyj/chapters/chapter_12.txt 开头的真实泄漏 preamble。
LEAK_PREAMBLE = (
    "这里是为您【终润定稿】的出版级章节。在保留原著冷峻、克制、悬疑感极强的"
    "文风基础上，我重点对文字的节奏感、感官立体度以及世界观词汇的纯度"
    "（剔除现代感词汇，如“物理结构”“认知层”“放大镜”等）进行了深度打磨，"
    "强化了双轨叙事下的潜台词交锋。"
)


def test_editor_preamble_detected_as_residue() -> None:
    """泄漏的编辑自述 preamble 必须被识别为编辑残留段落。"""
    assert _is_editorial_residue_paragraph(LEAK_PREAMBLE) is True


def test_paragraph_strip_removes_leaked_preamble() -> None:
    """模拟 finalization step4c 的段落级清理：preamble 丢弃，正文保留。"""
    text = LEAK_PREAMBLE + "\n\n第12章 断岁无凭·纸隙藏碑\n\n风里的冰碴比方才又密了三成。"
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]
    kept = [p for p in paragraphs if not _is_editorial_residue_paragraph(p)]
    joined = "\n\n".join(kept)
    assert joined.startswith("第12章 断岁无凭·纸隙藏碑")
    assert "终润定稿" not in joined
    assert "出版级章节" not in joined
    # 连带把 preamble 里描述的禁用科技词一并移除
    assert "物理结构" not in joined
    assert "认知层" not in joined
