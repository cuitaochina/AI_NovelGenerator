# -*- coding: utf-8 -*-
"""Regression tests for LLM chapter output cleaning utilities."""

from novel_generator.common import clean_llm_output, extract_revised_text_payload, sanitize_final_chapter_output


def test_extract_revised_text_from_half_structured_payload() -> None:
    long_body = "这是正文。" * 80
    payload = (
        '"change_log": ["修复1"],\n'
        '"self_check": ["ok"],\n'
        f'"revised_text": "第7章 请君入瓮\\n\\n{long_body}'
    )

    extracted = extract_revised_text_payload(payload)

    assert extracted is not None
    assert extracted.startswith("第7章 请君入瓮")
    assert "change_log" not in extracted
    assert "\\n" not in extracted


def test_clean_llm_output_removes_editorial_preamble_and_appendix() -> None:
    text = (
        "你好，我是负责本项目的金牌编辑。\n\n"
        "第14章 腥红画屏后的妖瞳\n\n"
        "正文第一段。\n\n"
        "编辑修改精评\n"
        "*   视觉优化\n"
    )

    cleaned = clean_llm_output(text)

    assert cleaned.startswith("第14章 腥红画屏后的妖瞳")
    assert "金牌编辑" not in cleaned
    assert "编辑修改精评" not in cleaned


def test_clean_llm_output_prefers_revised_text_field() -> None:
    body = "正文段落。" * 100
    payload = (
        "{\n"
        '  "change_log": ["改动A"],\n'
        '  "self_check": ["通过"],\n'
        f'  "revised_text": "第5章 剜心之偿\\n\\n{body}"\n'
        "}\n"
    )

    cleaned = clean_llm_output(payload)

    assert cleaned.startswith("第5章 剜心之偿")
    assert "change_log" not in cleaned
    assert "self_check" not in cleaned


def test_sanitize_final_chapter_output_strips_editorial_preface_variant() -> None:
    sanitized = sanitize_final_chapter_output(
        (
            "这份稿件的底子很好，冲突紧凑，信息量也足，但部分语言质感略显粗糙，像是未打磨的原石。\n\n"
            "“出版级”意味着不仅要讲清楚故事，更要让读者在阅读时忘记自己在看书。\n\n"
            "第10章 猩红婚约的通缉令\n\n"
            "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
        ),
        chapter_num=10,
        chapter_title="猩红婚约的通缉令",
    )

    assert sanitized == (
        "第10章 猩红婚约的通缉令\n\n"
        "苏醒的过程，像是将一具破碎的瓷偶强行拼凑。"
    )


def test_sanitize_final_chapter_output_strips_colon_style_followup_title() -> None:
    sanitized = sanitize_final_chapter_output(
        (
            "第75章 灰烬河湾\n\n"
            "第一章：薪尽火冷\n\n"
            "河雾贴着岸边翻涌，像一层迟迟不散的旧梦。"
        ),
        chapter_num=75,
        chapter_title="灰烬河湾",
    )

    assert sanitized == (
        "第75章 灰烬河湾\n\n"
        "河雾贴着岸边翻涌，像一层迟迟不散的旧梦。"
    )


def test_sanitize_final_chapter_output_strips_editorial_strength_review_and_finish_note() -> None:
    sanitized = sanitize_final_chapter_output(
        (
            "这份稿件的基础非常扎实，尤其是双轨叙事与代价机制已经立住。\n\n"
            "终润思路：进一步压低说明感，保留痛感与悬念。\n\n"
            "第1章 寒门血夜\n\n"
            "冷雨砸进破庙的瓦缝，像有人在黑夜里一遍遍敲门。"
        ),
        chapter_num=1,
        chapter_title="寒门血夜",
    )

    assert sanitized == (
        "第1章 寒门血夜\n\n"
        "冷雨砸进破庙的瓦缝，像有人在黑夜里一遍遍敲门。"
    )
