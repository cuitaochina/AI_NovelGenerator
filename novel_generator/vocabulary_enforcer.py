# -*- coding: utf-8 -*-
"""
术文词汇强制器（P0-B 修复）

从 Novel_architecture.txt 自动提取境界体系，构建“旧词→新词”替换表，
在定稿前对正文执行自动替换。

解决问题：LLM 生成时可能使用旧体系词汇（练气/筑基），
本模块作为最后一道防线，确保定稿文件使用正确的境界词汇。
"""

import logging
import os
import re

logger = logging.getLogger(__name__)

# 运行时缓存
_replacement_cache: dict[str, str] | None = None
_arch_mtime: float = 0.0


def _build_realm_replacement_table(arch_text: str) -> dict[str, str]:
    """从架构文本构建境界词汇替换表。

    策略：如果架构中明确禁用旧词，则构建 旧词→新词 映射。
    否则使用通用替换规则（练气→引气、筑基→锻骨等）。
    """
    table: dict[str, str] = {}

    # 尝试从架构中提取“术语口径禁令”或“旧体系词汇全部停用”
    # 查找禁用词列表
    ban_patterns = [
        # "旧体系词汇全部停用，不在正文并行出现"
        r"旧体系词汇全部停用",
        r"旧体系词汇停用",
        r"旧体系.*禁用",
        r"旧词.*禁用",
    ]
    has_ban = any(p in arch_text for p in [
        "旧体系词汇全部停用",
        "旧体系词汇停用",
    ])

    # 提取实际境界名称。get_realm_names() returns a hardcoded default list and may
    # be None for novels that define their own cultivation system. Fall back to
    # extracting the realms directly from the architecture text so the enforcer
    # actually builds a replacement table for custom-realm novels.
    try:
        import sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from prompts.constants import get_realm_names, extract_realms_from_architecture
        realms = get_realm_names()
        if not realms:
            realms = extract_realms_from_architecture(arch_text) or []
    except Exception:
        realms = []

    # 如果有境界名称且架构明确禁用旧词，构建替换表
    if realms and has_ban:
        # 通用旧体系词 → 项目境界词 映射
        # 引气是第一个境界，锻骨是第二个，依此类推
        generic_to_realm = {
            "练气": realms[0] if len(realms) > 0 else "引气",
            "筑基": realms[1] if len(realms) > 1 else "锻骨",
            "金丹": realms[3] if len(realms) > 3 else "结丹",
            "元婴": realms[4] if len(realms) > 4 else "化婴",
            "化神": realms[6] if len(realms) > 6 else "合道",
            "渡劫": realms[7] if len(realms) > 7 else "归真",
            "飞升": "执笔",
        }
        table.update(generic_to_realm)

    # 如果架构中明确列出了旧词→新词的映射，直接提取
    # 匹配格式如："练气→引气" 或 "练气替换为引气"
    arrow_pattern = r"([一-龥]{1,4})\s*(?:→|替换为|替换成)\s*([一-龥]{1,4})"
    for m in re.finditer(arrow_pattern, arch_text):
        old_word, new_word = m.group(1), m.group(2)
        if old_word != new_word and old_word in ("练气", "筑基", "金丹", "元婴", "化神", "渡劫", "飞升"):
            table[old_word] = new_word

    return table


def get_replacement_table(filepath: str) -> dict[str, str]:
    """获取替换表（带文件 mtime 缓存）。"""
    global _replacement_cache, _arch_mtime

    arch_path = os.path.join(filepath, "Novel_architecture.txt")
    if not os.path.exists(arch_path):
        return {}

    current_mtime = os.path.getmtime(arch_path)
    if _replacement_cache is not None and current_mtime == _arch_mtime:
        return _replacement_cache

    with open(arch_path, "r", encoding="utf-8") as f:
        arch_text = f.read()

    _replacement_cache = _build_realm_replacement_table(arch_text)
    _arch_mtime = current_mtime
    return _replacement_cache


def enforce_canonical_vocabulary(text: str, filepath: str) -> tuple[str, list[str]]:
    """对正文执行境界词汇替换。

    Args:
        text: 章节正文。
        filepath: 项目路径（用于读取架构文件）。

    Returns:
        (replacement_count): 替换后的文本和替换记录列表。
    """
    table = get_replacement_table(filepath)
    if not table:
        return text, []

    changes: list[str] = []
    result = text

    for old_word, new_word in table.items():
        if old_word in result:
            count = result.count(old_word)
            result = result.replace(old_word, new_word)
            if count > 0:
                changes.append(f"“{old_word}”→“{new_word}” ×{count}")

    if changes:
        logger.info("术文词汇替换: %s", "; ".join(changes))

    return result, changes


def reset_cache() -> None:
    """重置缓存（测试用）。"""
    global _replacement_cache, _arch_mtime
    _replacement_cache = None
    _arch_mtime = 0.0
