#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
A/B 温度 + prompt 约束对比测试

用同一个场景，分别用不同温度和不同 prompt 约束各生成一遍，
跑客观风格指标对比，判断各杠杆对"明喻堆叠/短句泛滥/否定三连"
等 LLM 写作惯性的影响。

用法:
    python scripts/ab_test_temperature.py
    python scripts/ab_test_temperature.py --temps 0.3 0.8 --mode constrained
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from llm_adapters import create_llm_adapter  # noqa: E402

# ── 中性 prompt：基本场景要求，不刻意禁比喻 ──
SCENE_PROMPT = """你是一位顶级中文网文写手。请用冷峻克制的笔法写一段小说开篇场景，约600字。

【世界观】边荒黑石矿场，深冬。十五岁的废脉少年秦昭野在一处废弃矿道的冻土中苏醒。他刚经历前世死亡的闪回——在一座虚空古碑前被某种力量"抹除"。此刻触觉先回归：手指嵌入冻土，后脑剧痛，满嘴血腥。他意识到自己重生到了这具废脉躯壳里，而绑腿里藏着一块异常的黑色残片。

【视角】第三人称受限视角，贴秦昭野的意识。

【风格基调】压抑、凛冽、绝境求生。用具体感官细节而非抽象形容。

【字数】500-700字。直接输出正文，不要标题、不要解释、不要旁白。"""

# ── 约束态 prompt：加入明确反 tic 规则 ──
CONSTRAINED_PROMPT = """你是一位顶级中文网文写手。请用冷峻克制的笔法写一段小说开篇场景，约600字。

【世界观】边荒黑石矿场，深冬。十五岁的废脉少年秦昭野在一处废弃矿道的冻土中苏醒。他刚经历前世死亡的闪回——在一座虚空古碑前被某种力量"抹除"。此刻触觉先回归：手指嵌入冻土，后脑剧痛，满嘴血腥。他意识到自己重生到了这具废脉躯壳里，而绑腿里藏着一块异常的黑色残片。

【视角】第三人称受限视角，贴秦昭野的意识。

【风格基调】压抑、凛冽、绝境求生。

【硬性风格规则——违反即失败】
1. 信息密度优先：每句话必须推进剧情、揭示人物或建立世界观中的至少一项。禁止纯氛围渲染的空转句。
2. 禁止明喻堆叠：连续两句不得都使用比喻（犹如/宛如/仿佛/像/般/如同）。全段明喻不超过2处。
3. 禁止否定三连式（"不是X，不是Y，而是Z"这种句式整段最多用1次）。
4. 短句独立成段（8字以内独占一行）全段不超过3次。不要用碎句制造廉价节奏。
5. 用具体感官细节，不用抽象形容。能一句话写清的绝不用三句铺陈。

【字数】500-700字。直接输出正文，不要标题、不要解释、不要旁白。"""

PROMPTS = {"neutral": SCENE_PROMPT, "constrained": CONSTRAINED_PROMPT}


def build_adapter(temperature: float):
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    g = cfg["llm_configs"]["GLM-5.2"]
    return create_llm_adapter(
        interface_format=g["interface_format"],
        base_url=g["base_url"],
        model_name=g["model_name"],
        api_key=g["api_key"],
        temperature=temperature,
        max_tokens=min(g["max_tokens"], 4096),
        timeout=300,
    )


def measure(text: str) -> dict:
    total = len(text)
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    n_paras = len(paras)
    # "像"单独也算比喻（前一轮漏了 bare 像）
    simile = len(re.findall(r"犹如|宛如|恍如|有如|像是|仿佛|好似|恍若|如同", text))
    bare_like = len(re.findall(r"像", text))
    ban_tail = len(re.findall(r"般", text))
    neg_triple = len(re.findall(r"不是.{1,12}[，，].{0,3}(?:不是|更不是|也不是)", text))
    short_para = sum(1 for p in paras if len(p) <= 8)
    return {
        "总字数": total,
        "段落数": n_paras,
        "均段长": round(total / max(n_paras, 1)),
        "比喻词(犹如/仿佛等)": simile,
        "bare像": bare_like,
        "X般(比喻尾)": ban_tail,
        "否定三连": neg_triple,
        "短句独立段(<=8字)": short_para,
        "短句段/千字": round(short_para / max(total, 1) * 1000, 1),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--temps", nargs="+", type=float, default=[0.3, 0.8])
    ap.add_argument("--mode", choices=list(PROMPTS.keys()), default="neutral")
    ap.add_argument("--out", default=str(ROOT / "wxhyj" / "ab_test"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    prompt = PROMPTS[args.mode]

    results = {}
    for temp in args.temps:
        label = f"t{temp}_{args.mode}"
        print(f"\n{'='*50}")
        print(f"  生成中: {label}")
        print(f"{'='*50}")
        adapter = build_adapter(temp)
        t0 = time.time()
        try:
            text = adapter.invoke(prompt).strip()
        except Exception as e:
            print(f"  FAIL: {e}")
            results[label] = {"error": str(e)}
            continue
        elapsed = time.time() - t0
        print(f"  {elapsed:.1f}s, {len(text)} chars")

        fname = out_dir / f"{label}.txt"
        fname.write_text(text, encoding="utf-8")
        metrics = measure(text)
        metrics["耗时s"] = round(elapsed, 1)
        results[label] = metrics

    ok = {k: r for k, r in results.items() if "error" not in r}
    if not ok:
        print("  ALL FAILED")
        return
    print(f"\n\n{'='*60}")
    print(f"  [{args.mode}] 客观指标对比")
    print(f"{'='*60}")
    keys = list(next(iter(ok.values())).keys())
    header = f"{'指标':<22}" + "".join(f"{k:<18}" for k in ok)
    print(header)
    print("-" * len(header))
    for k in keys:
        row = f"{k:<20}"
        for label in ok:
            row += f"{str(ok[label][k]):<18}"
        print(row)

    summary = out_dir / "summary.json"
    prev = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
    prev.update(results)
    summary.write_text(json.dumps(prev, ensure_ascii=False, indent=2), encoding="utf-8")
    for label in ok:
        fp = out_dir / f"{label}.txt"
        if fp.exists():
            print(f"\n--- {label} 前250字 ---")
            print(fp.read_text(encoding="utf-8")[:250])


if __name__ == "__main__":
    main()
