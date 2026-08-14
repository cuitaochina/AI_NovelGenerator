# -*- coding: utf-8 -*-
"""对比 baseline chapter_1.txt vs 新生成的 chapter1_new_e2e.txt 客观指标。"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent


def measure(text):
    total = len(text)
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    n_paras = len(paras)
    simile = len(re.findall(r"犹如|宛如|恍如|有如|像是|仿佛|好似|恍若|如同", text))
    bare_like = len(re.findall(r"像", text))
    ban_tail = len(re.findall(r"般", text))
    neg_triple = len(re.findall(r"不是.{1,12}[，，].{0,3}(?:不是|更不是|也不是)", text))
    short_para = sum(1 for p in paras if len(p) <= 8)
    return {
        "总字数": total,
        "段落数": n_paras,
        "均段长": round(total / max(n_paras, 1)),
        "比喻词": simile,
        "bare像": bare_like,
        "X般": ban_tail,
        "否定三连": neg_triple,
        "短句段(<=8字)": short_para,
        "短句段/千字": round(short_para / max(total, 1) * 1000, 1),
        "比喻词/千字": round(simile / max(total, 1) * 1000, 1),
    }


old = (ROOT / "wxhyj" / "chapters" / "chapter_1.txt").read_text(encoding="utf-8")
new = (ROOT / "wxhyj" / "ab_test" / "chapter1_new_e2e.txt").read_text(encoding="utf-8")

mo = measure(old)
mn = measure(new)

print("=" * 70)
print("  baseline (旧temp0.3) vs 新生成 (temp0.8+全约束+截断修复)")
print("=" * 70)
keys = list(mo.keys())
print(f"{'指标':<16}{'baseline':<14}{'新生成':<14}{'变化':<14}")
print("-" * 58)
for k in keys:
    o, n = mo[k], mn[k]
    if isinstance(o, (int, float)):
        delta = n - o
        sign = "+" if delta >= 0 else ""
        arrow = ""
        # 字数/均段长: 越接近目标越好；tic类: 越少越好
        if k in ("短句段(<=8字)", "短句段/千字", "比喻词", "比喻词/千字", "否定三连", "X般", "bare像"):
            arrow = " ↓好" if delta < 0 else (" ↑差" if delta > 0 else "")
        elif k == "总字数":
            arrow = " ↓达标" if abs(n - 6000) < abs(o - 6000) else " ↑偏离"
        print(f"{k:<14}{o:<16}{n:<16}{sign}{delta}{arrow}")

print("\n\n=== 新生成第1章 全文 ===")
print(new)
