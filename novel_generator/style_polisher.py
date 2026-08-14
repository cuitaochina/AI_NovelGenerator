# -*- coding: utf-8 -*-
"""
文笔润色 Agent
当正文生成模型（DeepSeek）的文笔评分低于阈值时，
用 GLM-5.2 对正文做文笔层面的润色（不改变情节/角色/设定）。
"""

import logging
from typing import Any, Optional

logger = logging.getLogger(__name__)

POLISH_PROMPT_TEMPLATE = """你是一位顶尖的中文网文编辑，请对以下章节正文进行文笔润色。

【严格约束】
1. 不得改变任何情节、角色行为、对话内容、设定信息
2. 只改善文笔层面：句式单一→多样化、生硬措辞→自然流畅、平淡描写→感官丰富
3. 不得增删段落，不得改变段落顺序
4. 保持原有的叙事视角和人称
5. 如果原文文笔已经足够好，直接返回原文不做修改

【常见问题修复清单】
- 连续3句以上相同句式 → 变换句式结构
- "他做了X。他做了Y。他做了Z。" → 合并/变换连接方式
- 过度使用"的" → 精简定语
- 缺乏感官描写 → 适当补充视觉/听觉/触觉细节
- 对话标签单一（全是"说"） → 用动作/表情替代

【原文】
{content}

请直接输出润色后的完整正文（含标题），不要输出任何说明、解释或元信息。"""


def polish_chapter_style(
    chapter_text: str,
    llm_adapter: Any,
    max_input_chars: int = 12000,
    guardrail_brief: str = "",
    narrative_purity_instruction: str = "",
    quality_target: str = "",
) -> Optional[str]:
    """
    用润色模型改善正文文笔。

    Args:
        chapter_text: 原始章节正文
        llm_adapter: 润色用的 LLM adapter（建议用 GLM-5.2）
        max_input_chars: 润色窗口字符上限（超长部分原样保留，不丢失）
    quality_target: 质量标杆文本（如 STYLE_EXEMPLARS），让润色往已验证的好声音靠拢而非盲改

    Returns:
        润色后的正文，或 None（失败时）
    """
    if not chapter_text or not chapter_text.strip():
        return None

    # 内容超出润色窗口时，仅润色前段，尾部原样拼接回去，避免静默丢字。
    tail = ""
    body = chapter_text
    if len(chapter_text) > max_input_chars:
        tail_len = len(chapter_text) - max_input_chars
        logger.info(
            "章节超长(%d字)，仅润色前%d字，尾部%d字原样保留",
            len(chapter_text), max_input_chars, tail_len,
        )
        body = chapter_text[:max_input_chars]
        tail = chapter_text[max_input_chars:]

    # FIX-120: inject architecture guardrail + narrative purity so the
    # polisher does not introduce modern vocabulary or violate mechanics
    # while rewriting sentences for style.
    _extra_constraints = ""
    if guardrail_brief.strip():
        _extra_constraints += guardrail_brief.strip() + "\n\n"
    if narrative_purity_instruction.strip():
        _extra_constraints += narrative_purity_instruction.strip() + "\n\n"
    if quality_target.strip():
        _extra_constraints += quality_target.strip() + "\n\n"
    if _extra_constraints:
        _body_with_constraints = _extra_constraints + "\n" + body
    else:
        _body_with_constraints = body
    prompt = POLISH_PROMPT_TEMPLATE.replace("{content}", _body_with_constraints)

    try:
        response = llm_adapter.invoke(prompt)
        polished = response.strip() if response else ""

        if not polished:
            logger.warning("润色返回空内容，跳过")
            return None

        polished_full = polished + tail
        if len(polished_full) < len(chapter_text) * 0.5:
            logger.warning(
                "润色结果异常缩短 (%d→%d)，可能丢失内容，跳过",
                len(chapter_text),
                len(polished_full),
            )
            return None

        return polished_full
    except Exception as e:
        logger.warning("文笔润色失败: %s", e)
        return None
