# -*- coding: utf-8 -*-
"""润色 A/B：用第9轮新生成的章节，过 GLM-5.2 润色，对比 tic 变化。
LoRA-Qwen 未运行，故只测 GLM-5.2 润色 vs 不过润色。
"""
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from novel_generator.quality_loop_controller import QualityLoopController

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
g = cfg["llm_configs"]["GLM-5.2"]

# 新章节原文
draft = (ROOT / "wxhyj" / "ab_test" / "chapter1_new_e2e.txt").read_text(encoding="utf-8")
print(f"原文: {len(re.findall(r'[\u4e00-\u9fff]', draft))} 中文字")


def measure(text):
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    simile = len(re.findall(r"犹如|宛如|恍如|有如|像是|仿佛|好似|恍若|如同", text))
    neg = len(re.findall(r"不是.{1,12}[，，].{0,3}(?:不是|更不是|也不是)", text))
    short = sum(1 for p in paras if len(p) <= 8)
    return {
        "中文字": zh,
        "短句段": short,
        "短句段/千字": round(short / max(zh, 1) * 1000, 1),
        "比喻词": simile,
        "否定三连": neg,
    }


# 用 GLM-5.2 同时作 llm_config 和 polish_llm_config
loop = QualityLoopController(
    novel_path=str(ROOT / "wxhyj"),
    llm_config=g,
    polish_llm_config=g,
)

print("\n开始 GLM-5.2 润色 (预计2-4分钟)...")
t0 = time.time()
try:
    polished = loop._polish_content(draft)
    elapsed = time.time() - t0
    print(f"润色完成: {elapsed:.0f}s, {len(re.findall(r'[\u4e00-\u9fff]', polished))} 中文字")

    out = ROOT / "wxhyj" / "ab_test" / "chapter1_polished_glm52.txt"
    out.write_text(polished, encoding="utf-8")
    print(f"存到: {out}")

    mo = measure(draft)
    mp = measure(polished)
    print("\n" + "=" * 55)
    print("  润色 A/B: 原文(draft) vs GLM-5.2润色后")
    print("=" * 55)
    print(f"{'指标':<14}{'原文':<14}{'润色后':<14}{'变化'}")
    print("-" * 55)
    for k in mo:
        d = mp[k] - mo[k]
        sign = "+" if d >= 0 else ""
        print(f"{k:<12}{mo[k]:<16}{mp[k]:<16}{sign}{d}")

    # 检查 preamble 泄漏
    leak = any(kw in polished for kw in ["终润定稿", "出版级章节", "润色要求", "原章节"])
    print(f"\npreamble泄漏: {'是 ❌' if leak else '否 ✓'}")
except Exception as e:
    elapsed = time.time() - t0
    print(f"\nFAILED after {elapsed:.0f}s: {type(e).__name__}: {str(e)[:200]}")
    import traceback
    traceback.print_exc()
