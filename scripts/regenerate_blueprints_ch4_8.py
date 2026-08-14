# -*- coding: utf-8 -*-
"""
清理 ch4-8 的错误蓝图，为重新生成做准备。

问题：ch4-8 蓝图是在修复前生成的，不知道 ch3 已定稿"葛彪之死"，
导致批量生成时硬门控拦截。本脚本删除 ch4-8 的蓝图文件，
并截断 Novel_directory.txt 到 ch1-3，使蓝图生成从 ch4 重新开始。

用法：
  python scripts/regenerate_blueprints_ch4_8.py wxhyj          # 预览（dry-run）
  python scripts/regenerate_blueprints_ch4_8.py wxhyj --apply   # 实际执行
"""
import os
import re
import sys
import shutil
from datetime import datetime


def main():
    if len(sys.argv) < 2:
        print("用法: python scripts/regenerate_blueprints_ch4_8.py <novel_dir> [--apply]")
        sys.exit(1)

    novel_dir = sys.argv[1]
    apply = "--apply" in sys.argv

    if not os.path.isdir(novel_dir):
        print(f"错误：目录不存在: {novel_dir}")
        sys.exit(1)

    bp_dir = os.path.join(novel_dir, "chapter_blueprints")
    nd_path = os.path.join(novel_dir, "Novel_directory.txt")

    if not os.path.isfile(nd_path):
        print(f"错误：Novel_directory.txt 不存在于 {novel_dir}")
        sys.exit(1)

    # 1. 备份
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_dir = os.path.join(novel_dir, f"backup_pre_regen_{timestamp}")
    if apply:
        os.makedirs(backup_dir, exist_ok=True)
        shutil.copy2(nd_path, os.path.join(backup_dir, "Novel_directory.txt"))
        print(f"已备份 Novel_directory.txt 到 {backup_dir}")

    # 2. 扫描 ch4-8 split files
    chapters_to_clean = list(range(4, 9))
    deleted_files = []
    for ch in chapters_to_clean:
        fp = os.path.join(bp_dir, f"chapter_{ch}.txt")
        if os.path.isfile(fp):
            content = open(fp, encoding="utf-8").read()
            gb_count = len(re.findall("葛彪", content))
            print(f"  ch{ch}: {len(content)}字, 葛彪={gb_count}次 -> 将删除")
            deleted_files.append((ch, fp, len(content), gb_count))
            if apply:
                shutil.copy2(fp, os.path.join(backup_dir, f"chapter_{ch}.txt"))
                os.remove(fp)

    if not deleted_files:
        print("没有找到 ch4-8 蓝图文件，无需清理。")
        return

    # 3. 截断 Novel_directory.txt 到 ch1-3
    nd_content = open(nd_path, encoding="utf-8").read()
    lines = nd_content.splitlines()
    kept_lines = []
    cut_at = None
    for i, line in enumerate(lines):
        ch_match = re.match(r"^\s*第(\d+)章", line)
        if ch_match:
            ch_num = int(ch_match.group(1))
            if ch_num >= 4:
                cut_at = i
                break
        kept_lines.append(line)

    if cut_at is None:
        print("Novel_directory.txt 中未找到 ch4+ 内容，无需截断。")
    else:
        original_chapters = len(re.findall(r"第\d+章", nd_content))
        kept_chapters = len(re.findall(r"第\d+章", "\n".join(kept_lines)))
        print(f"\nNovel_directory.txt: {original_chapters}章 -> 截断到 {kept_chapters}章 (ch1-3)")
        print(f"  丢弃 {original_chapters - kept_chapters} 章的蓝图目录条目")
        if apply:
            with open(nd_path, "w", encoding="utf-8", newline="") as f:
                f.write("\n".join(kept_lines).rstrip() + "\n")

    # 4. 删除残留的 ch9+ split files（保留备份）
    if cut_at is not None:
        remaining_bp_files = [
            f for f in os.listdir(bp_dir)
            if f.startswith("chapter_") and f.endswith(".txt")
        ]
        moved_count = 0
        for fname in remaining_bp_files:
            m = re.match(r"chapter_(\d+)\.txt", fname)
            if m:
                ch = int(m.group(1))
                if ch >= 4:
                    src = os.path.join(bp_dir, fname)
                    dst = os.path.join(backup_dir, fname)
                    if apply:
                        shutil.copy2(src, dst)
                        os.remove(src)
                    moved_count += 1
        if moved_count:
            print(f"\n清理 ch9+ 蓝图文件: {moved_count} 个（已备份）")

    print(f"\n{'✅ 清理完成' if apply else '📋 DRY RUN（加 --apply 执行）'}")
    if apply:
        print("下一步：")
        print("  1. 重启 python main.py")
        print("  2. 在 UI 中设置 number_of_chapters = 10")
        print("  3. 点击「生成章节蓝图」（会从 ch4 开始生成）")
        print("  4. 蓝图生成后，再批量生成 ch4-10 章节")


if __name__ == "__main__":
    main()
