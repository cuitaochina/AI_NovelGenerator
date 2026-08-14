#!/usr/bin/env python3
"""
恢复乱码章节：从迭代日志中提取最后一次正常的 LLM response。

用法:
    python scripts/recover_garbled_chapters.py --dry-run   # 预览
    python scripts/recover_garbled_chapters.py              # 执行恢复

原理：
    乱码章节的 llm_logs/ 目录里保存了每次迭代的完整 LLM 交互。
    初始稿可能乱码（DeepSeek temp=1.5），但迭代重写通常会修复。
    此脚本从最后一次迭代的 JSON response 中提取 revised_text 字段，
    用正常版本覆盖乱码的章节文件。
"""

import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime

# 项目根目录
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
CHAPTERS_DIR = os.path.join(PROJECT_ROOT, "wxhyj", "chapters")
LLM_LOGS_DIR = os.path.join(PROJECT_ROOT, "wxhyj", "llm_logs")
BACKUP_DIR = os.path.join(PROJECT_ROOT, "wxhyj", "chapters_garbled_backup")


def detect_garbled(text: str) -> list[str]:
    """检测文字沙拉。返回问题列表（空 = 正常）。"""
    content = text.strip()
    issues = []
    # 连续无标点中文字符段（>100字几乎确定是乱码）
    cn_chunks = re.findall(r"[\u4e00-\u9fff]{100,}", content)
    severe = [c for c in cn_chunks if len(c) > 100]
    if severe:
        total = sum(len(c) for c in severe)
        ratio = total / max(len(content), 1) * 100
        issues.append(f"GARBLED: {len(severe)} chunks, {ratio:.0f}% of text")
    # 标点密度
    puncts = sum(1 for c in content if c in "，。！？；：、""''（）——…")
    density = puncts / max(len(content), 1) * 100
    if density < 3.5 and len(content) > 1000:
        issues.append(f"LOW_PUNCT: {density:.1f}%")
    return issues


def extract_revised_text(log_path: str) -> str | None:
    """提取日志中的 revised_text 字段，处理 JSON 截断情况。"""
    with open(log_path, "r", encoding="utf-8") as f:
        content = f.read()

    idx = content.find("## Response")
    if idx < 0:
        return None
    response = content[idx:]

    for field_name in ("revised_text", "revised_content", "final_text"):
        text = _extract_json_field(response, field_name)
        if text and len(text) > 500:
            return text

    try:
        json_start = response.find("{")
        json_end = response.rfind("}") + 1
        if json_start >= 0 < json_end:
            data = json.loads(response[json_start:json_end])
            for val in data.values():
                if isinstance(val, str) and len(val) > 1000 and not detect_garbled(val):
                    return val
    except json.JSONDecodeError:
        pass

    return None


def _extract_json_field(response: str, field_name: str) -> str | None:
    """从可能截断的 JSON 中提取字符串字段值。"""
    pattern = rf'"{field_name}"\s*:\s*"'
    match = re.search(pattern, response)
    if not match:
        return None

    start = match.end()
    pos = start
    while pos < len(response):
        if response[pos] == "\\":
            pos += 2
            continue
        if response[pos] == '"':
            raw = response[start:pos]
            return raw.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")
        pos += 1

    raw = response[start:]
    raw = re.sub(r"\n```\s*$", "", raw).rstrip()
    return raw.replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")


def find_best_recovery(chapter_num: int) -> tuple[str | None, str | None]:
    """在章节的所有日志中找最好的正常版本。
    返回 (recovered_text, source_log_filename)。
    """
    log_dir = os.path.join(LLM_LOGS_DIR, f"chapter_{chapter_num}")
    if not os.path.isdir(log_dir):
        return None, None

    # 按修改时间排序，优先看最后的迭代（通常是最佳版本）
    log_files = sorted(
        os.listdir(log_dir),
        key=lambda f: os.path.getmtime(os.path.join(log_dir, f)),
    )

    # 从后往前找（最后的迭代 = 最佳版本）
    best_text = None
    best_source = None
    for fname in reversed(log_files):
        if not fname.endswith(".md"):
            continue
        path = os.path.join(log_dir, fname)
        text = extract_revised_text(path)
        if text and not detect_garbled(text):
            best_text = text
            best_source = fname
            break  # 找到最新的正常版本

    return best_text, best_source


def recover_chapter(chapter_num: int, dry_run: bool = False) -> dict:
    """恢复单个章节。返回操作结果。"""
    result = {
        "chapter": chapter_num,
        "action": "skip",
        "detail": "",
    }

    chapter_path = os.path.join(CHAPTERS_DIR, f"chapter_{chapter_num}.txt")
    if not os.path.exists(chapter_path):
        result["detail"] = "章节文件不存在"
        return result

    with open(chapter_path, "r", encoding="utf-8") as f:
        original = f.read()

    original_issues = detect_garbled(original)
    if not original_issues:
        result["action"] = "skip_ok"
        result["detail"] = "章节正常，无需恢复"
        return result

    # 尝试恢复
    recovered, source = find_best_recovery(chapter_num)
    if not recovered:
        result["action"] = "no_recovery"
        result["detail"] = f"日志中未找到正常版本（乱码特征: {original_issues}）"
        return result

    recovered_issues = detect_garbled(recovered)
    if recovered_issues:
        result["action"] = "recovery_also_garbled"
        result["detail"] = f"恢复版本也有问题: {recovered_issues}"
        return result

    orig_len = len(original)
    recv_len = len(recovered)

    if dry_run:
        result["action"] = "would_recover"
        result["detail"] = (
            f"将从 {source} 恢复 "
            f"(乱码 {orig_len}B → 正常 {recv_len}B)"
        )
        return result

    # 备份原始乱码文件
    os.makedirs(BACKUP_DIR, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(
        BACKUP_DIR, f"chapter_{chapter_num}_garbled_{timestamp}.txt"
    )
    shutil.copy2(chapter_path, backup_path)

    # 写入恢复版本
    with open(chapter_path, "w", encoding="utf-8") as f:
        f.write(recovered)
        if not recovered.endswith("\n"):
            f.write("\n")

    result["action"] = "recovered"
    result["detail"] = (
        f"已恢复 (乱码 {orig_len}B → 正常 {recv_len}B, 源: {source}, 备份: {os.path.basename(backup_path)})"
    )
    return result


def main():
    parser = argparse.ArgumentParser(description="恢复乱码章节")
    parser.add_argument(
        "--dry-run", action="store_true", help="只预览不修改"
    )
    parser.add_argument(
        "--chapters", type=str, default=None, help="指定章节号（逗号分隔），默认自动检测"
    )
    args = parser.parse_args()

    # 确定要检查的章节
    if args.chapters:
        chapter_nums = [int(x.strip()) for x in args.chapters.split(",")]
    else:
        # 自动扫描所有章节
        chapter_nums = []
        for f in sorted(os.listdir(CHAPTERS_DIR)):
            if f.startswith("chapter_") and f.endswith(".txt"):
                num = int(f.replace("chapter_", "").replace(".txt", ""))
                chapter_nums.append(num)

    print(f"=== 乱码章节恢复工具 ===")
    print(f"扫描 {len(chapter_nums)} 个章节...{' (DRY RUN)' if args.dry_run else ''}")
    print()

    recovered = 0
    skipped = 0
    failed = 0

    for num in chapter_nums:
        result = recover_chapter(num, dry_run=args.dry_run)
        action = result["action"]
        detail = result["detail"]

        if action == "recovered" or action == "would_recover":
            print(f"  ✅ ch{num:>3}: {detail}")
            recovered += 1
        elif action == "skip_ok":
            skipped += 1
        elif action == "no_recovery" or action == "recovery_also_garbled":
            print(f"  ❌ ch{num:>3}: {detail}")
            failed += 1
        else:
            print(f"  ⚠️  ch{num:>3}: {detail}")

    print()
    print(f"总计: {recovered} 恢复, {failed} 无法恢复, {skipped} 正常跳过")
    if failed > 0:
        print(f"\n⚠️ {failed} 个章节无法从日志恢复，需要重新生成。")
    if recovered > 0 and not args.dry_run:
        print(f"\n✅ 恢复完成。乱码原件已备份到: {BACKUP_DIR}")


if __name__ == "__main__":
    main()
