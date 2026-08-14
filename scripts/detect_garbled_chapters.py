#!/usr/bin/env python3
import argparse
import os
import re
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)


def is_garbled(text: str) -> list[str]:
    content = text.strip()
    if len(content) < 500:
        return [f"too_short:{len(content)}B"]
    issues = []
    severe = [c for c in re.findall(r"[\u4e00-\u9fff]{100,}", content) if len(c) > 100]
    if severe:
        ratio = sum(len(c) for c in severe) / len(content) * 100
        issues.append(f"GARBLED:{len(severe)}chunks,{ratio:.0f}%")
    puncts = sum(1 for c in content if c in "，。！？；：、""''（）——…")
    density = puncts / len(content) * 100
    if density < 3.5 and len(content) > 1000:
        issues.append(f"LOW_PUNCT:{density:.1f}%")
    return issues


def scan_dir(chapters_dir: str) -> list[tuple[int, int, list[str]]]:
    problems = []
    for f in sorted(
        os.listdir(chapters_dir),
        key=lambda x: int(x.replace("chapter_", "").replace(".txt", ""))
        if x.startswith("chapter_") and x.endswith(".txt")
        else 99999,
    ):
        if not (f.startswith("chapter_") and f.endswith(".txt")):
            continue
        path = os.path.join(chapters_dir, f)
        with open(path, encoding="utf-8") as fh:
            issues = is_garbled(fh.read())
        if issues:
            num = int(f.replace("chapter_", "").replace(".txt", ""))
            problems.append((num, os.path.getsize(path), issues))
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="检测乱码章节")
    parser.add_argument(
        "--dir",
        default=os.path.join(PROJECT_ROOT, "wxhyj", "chapters"),
        help="章节目录",
    )
    args = parser.parse_args()

    if not os.path.isdir(args.dir):
        print(f"错误：目录不存在 {args.dir}", file=sys.stderr)
        return 1

    problems = scan_dir(args.dir)
    if not problems:
        print("✅ 全部章节正常，未检测到乱码。")
        return 0

    print(f"⚠️ 发现 {len(problems)} 个乱码章节：")
    for num, size, issues in problems:
        print(f"  ❌ chapter_{num}.txt ({size}B): {', '.join(issues)}")
    print(f"\n修复：python scripts/recover_garbled_chapters.py")
    return 2


if __name__ == "__main__":
    sys.exit(main())
