# -*- coding: utf-8 -*-
"""确定性 tic 修复器：程序化合并连续短句独立段，不调 LLM。

设计动机：LLM 生成章节常出现短句独立成段的节奏 tic（"他睁开眼。""孟獠。""废脉。"），
prompt 约束对模型服从性要求高且不稳定。本模块用纯确定性规则合并连续 ≥2 个的短句段，
零 token 成本、零回退风险，作为 quality_loop 的最终后处理步骤。

阈值：连续 ≥2 个短句段（≤12字独立成行）才合并；单个短句段保留（合理重音）。
"""
from __future__ import annotations

import re

_TITLE_RE = re.compile(r"^\s*第[零一二三四五六七八九十百千0-9]+章")


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]


def is_short_standalone(paragraph: str, max_chars: int = 8) -> bool:
    """短句独立成段：整段是单个短句（≤max_chars，去引号后以句末标点结尾，无逗号连接）。"""
    s = paragraph.strip()
    if len(s) > max_chars:
        return False
    clean = s.replace("\u201c", "").replace("\u201d", "").replace('"', "")
    return bool(re.fullmatch(r"[^，；]{1,8}[。！？…]", clean))


def merge_short_para_runs(text: str, max_chars: int = 8) -> tuple[str, dict]:
    """合并连续的短句独立段。

    策略：连续 ≥2 个短句段时，合并成一个段落（空格连接）。
    单个短句段保留（可能是合理的情绪重音）。

    Returns:
        (修复后文本, 统计字典)
    """
    paras = _split_paragraphs(text)
    if not paras:
        return text, {"merged": 0, "before": 0, "after": 0, "reduction": 0}

    before_short = sum(1 for p in paras if is_short_standalone(p, max_chars))

    result: list[str] = []
    i = 0
    merged_count = 0
    while i < len(paras):
        if is_short_standalone(paras[i], max_chars):
            run = [paras[i]]
            j = i + 1
            while j < len(paras) and is_short_standalone(paras[j], max_chars):
                run.append(paras[j])
                j += 1
            if len(run) >= 2:
                result.append(" ".join(run))
                merged_count += len(run)
            else:
                result.append(paras[i])
            i = j
        else:
            result.append(paras[i])
            i += 1

    new_text = "\n\n".join(result)
    after_short = sum(1 for p in _split_paragraphs(new_text) if is_short_standalone(p, max_chars))

    return new_text, {
        "merged": merged_count,
        "before": before_short,
        "after": after_short,
        "reduction": before_short - after_short,
    }


def apply_deterministic_tic_fix(content: str) -> str:
    """对章节内容做确定性 tic 修复，返回修复后内容。

    供 quality_loop 在最终返回前调用。仅当短句段 ≥4 时才触发，
    避免对本来就干净的章节做无谓改动。
    """
    if not content or len(content) < 50:
        return content
    fixed, stats = merge_short_para_runs(content)
    if stats["before"] < 4 or stats["reduction"] <= 0:
        return content  # 短句段太少或无连续可合并，保持原样
    return fixed



def strip_opening_echo(
    chapter_content: str,
    prev_excerpt: str,
    *,
    min_echo: int = 25,
    max_scan: int = 400,
) -> tuple[str, dict]:
    """剥离新章开头对上一章结尾的逐字复述（衔接 tic）。

    网文章节常以「重述上一章最后几句」作为新章开头（LLM 衔接惯性），
    prompt 规则不能稳定消除。本函数找出新章正文开头最长的一段、在
    prev_excerpt 中逐字出现的连续前缀（>= min_echo 字）并删除，保留标题行
    与后续新内容。利用「前缀的子串必是子串」的单调性：遇首个不匹配即停。

    安全限制：剥离量受 max_scan 绝对上限约束，且必须保留非空正文，避免误伤。
    """
    stats = {"echo_len": 0}
    if not chapter_content or not prev_excerpt:
        return chapter_content, stats

    # 拆出标题行，只处理正文
    nl = chapter_content.find("\n")
    if nl != -1 and _TITLE_RE.match(chapter_content):
        title_line = chapter_content[: nl + 1]
        body = chapter_content[nl + 1 :]
    else:
        title_line = ""
        body = chapter_content

    body = body.lstrip()
    if len(body) < min_echo:
        return chapter_content, stats

    # 找最长连续前缀（在 prev_excerpt 中逐字出现）。遇首个不匹配即停。
    echo_len = 0
    limit = min(len(body), max_scan)
    for length in range(1, limit + 1):
        if body[:length] in prev_excerpt:
            echo_len = length
        else:
            break

    if echo_len < min_echo:
        return chapter_content, stats  # 仅短促巧合（如人名），不动

    remainder = body[echo_len:].lstrip()
    if not remainder:
        return chapter_content, stats  # 剥光正文，放弃

    stats["echo_len"] = echo_len
    if title_line:
        if not title_line.endswith("\n"):
            title_line += "\n"
        return title_line + remainder, stats
    return remainder, stats
