# -*- coding: utf-8 -*-
"""确定性 tic 修复器 - 样本测试入口。

实际逻辑在 novel_generator/tic_fixer.py，已接入 quality_loop。
本脚本用于离线分析样本、验证降幅。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from novel_generator.tic_fixer import merge_short_para_runs, is_short_standalone


def main():
    sample_dir = ROOT / "wxhyj" / "multisample"
    real_dir = ROOT / "wxhyj" / "multisample_real"
    files = []
    for d in [sample_dir, real_dir]:
        if d.exists():
            files.extend(d.glob("*.txt"))

    print("=" * 60)
    print("  确定性 tic 修复器 - 样本测试")
    print("=" * 60)
    for fp in sorted(files):
        text = fp.read_text(encoding="utf-8")
        fixed, stats = merge_short_para_runs(text)
        pct = round(stats["reduction"] / max(stats["before"], 1) * 100, 0)
        print(f"  {fp.name[:35]:<36} 短句段 {stats['before']:>3}->{stats['after']:>3}  "
              f"减{stats['reduction']:>3} ({pct:.0f}%)")


if __name__ == "__main__":
    main()
