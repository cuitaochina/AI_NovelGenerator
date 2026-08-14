# -*- coding: utf-8 -*-
"""多次采样验证框架。

解决核心问题：LLM 单次生成的随机性 > 改动信号。要对 prompt 改动做可靠判断，
必须多次采样取统计量（均值、标准差、区间），而非依赖单次生成。

用法：
    python scripts/multisample_eval.py --scene first_chapter --n 5
    python scripts/multisample_eval.py --scene first_chapter --temps 0.6 0.8 --n 4
    python scripts/multisample_eval.py --scene first_chapter --models GLM-5.2 DeepSeek-V4-Pro --n 3

输出：每组的均值±标准差，可直接判断改动信号是否显著大于随机性。
"""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from llm_adapters import create_llm_adapter  # noqa: E402

# 用真实 first_chapter_draft_prompt 的核心约束（与生产一致）
SCENE_PROMPT = """你是顶级中文网文写手。基于以下蓝图写第1章完整正文。

【核心设定】主角秦昭野，重生边荒废脉少年，持残片（天书命轨系统载体）。世界观：边荒寒门、孟阀豪强、黑石矿场苦役。

【蓝图精要】
- 定位：废脉重生的绝境困局，以一次"有脑+够狠+有代价"的生死抉择确立人物核心基调。
- 核心冲突：秦昭野面对孟阀管事孟獠的致命施压，在"出卖无辜换活路"与"以血肉代价守住底线另寻生门"间抉择。
- 高潮：信息战与心理博弈，用残片的信息差做筹码，逼孟獠不敢杀他。
- 代价：孟獠踩断他左腿，确保他跑不了。
- 收尾：黑暗矿道中，残片发出"初鸣"，天书将启。

【硬性风格规则——违反即失败】
1. 句式控制（硬配额）：8字以内独立成段全章不超过8处，只允许用在关键转折或情绪重音处。
2. 禁止明喻堆叠：连续两句不得都使用比喻（犹如/宛如/仿佛/像/般/如同）。全段明喻不超过2处。
3. 禁止否定三连式（"不是X，不是Y，而是Z"整章不超过两次）。
4. 信息密度优先：每句话必须推进剧情、揭示人物或建立世界观中的至少一项。
5. 用具体感官细节，不用抽象形容。

【字数】目标6000字，硬性上限7200字，最低4800字。超出7200即属冗余渲染。

【输出】只输出"第1章 标题"加连续正文，不要解释、不要分节小标题、不要Markdown。"""


def build_adapter(model_name, temperature):
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    if model_name not in cfg["llm_configs"]:
        raise ValueError(f"未知模型: {model_name}")
    g = cfg["llm_configs"][model_name]
    return create_llm_adapter(
        interface_format=g["interface_format"],
        base_url=g["base_url"],
        model_name=g["model_name"],
        api_key=g["api_key"],
        temperature=temperature,
        max_tokens=min(g["max_tokens"], 16384),
        timeout=600,
    )


def measure(text):
    import re
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    simile = len(re.findall(r"犹如|宛如|恍如|有如|像是|仿佛|好似|恍若|如同", text))
    bare_like = len(re.findall(r"像", text))
    neg = len(re.findall(r"不是.{1,12}[，，].{0,3}(?:不是|更不是|也不是)", text))
    short = sum(1 for p in paras if len(p) <= 8)
    return {
        "中文字数": zh,
        "短句段": short,
        "短句段/千字": round(short / max(zh, 1) * 1000, 1),
        "比喻词": simile,
        "bare像": bare_like,
        "否定三连": neg,
    }


def run_group(label, model_name, temperature, n, out_dir):
    print(f"\n{'='*60}")
    print(f"  组: {label}  (model={model_name}, temp={temperature}, n={n})")
    print(f"{'='*60}")
    samples = []
    for i in range(n):
        t0 = time.time()
        try:
            adapter = build_adapter(model_name, temperature)
            text = adapter.invoke(SCENE_PROMPT).strip()
            elapsed = time.time() - t0
            m = measure(text)
            m["耗时s"] = round(elapsed, 0)
            samples.append(m)
            (out_dir / f"{label}_{i}.txt").write_text(text, encoding="utf-8")
            print(f"  [{i+1}/{n}] {elapsed:.0f}s {m['中文字数']}字 短句段={m['短句段']} 比喻={m['比喻词']}")
        except Exception as e:
            print(f"  [{i+1}/{n}] FAIL: {type(e).__name__}: {str(e)[:80]}")
    return samples


def summarize(samples):
    if not samples:
        return {}
    keys = [k for k in samples[0] if k != "耗时s"]
    out = {}
    for k in keys:
        vals = [s[k] for s in samples]
        mean = statistics.mean(vals)
        stdev = statistics.stdev(vals) if len(vals) > 1 else 0
        out[k] = {"mean": round(mean, 1), "stdev": round(stdev, 1), "min": min(vals), "max": max(vals)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["GLM-5.2"])
    ap.add_argument("--temps", nargs="+", type=float, default=[0.8])
    ap.add_argument("--n", type=int, default=3, help="每组采样次数")
    ap.add_argument("--out", default=str(ROOT / "wxhyj" / "multisample"))
    args = ap.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    all_results = {}
    for model in args.models:
        for temp in args.temps:
            label = f"{model}_t{temp}"
            samples = run_group(label, model, temp, args.n, out_dir)
            summary = summarize(samples)
            all_results[label] = summary

    # 汇总表
    print(f"\n\n{'='*70}")
    print("  多次采样汇总 (mean ± stdev)")
    print(f"{'='*70}")
    if not all_results:
        print("  无数据")
        return
    first_summary = next(iter(all_results.values()))
    metrics = list(first_summary.keys())
    header = f"{'指标':<14}" + "".join(f"{lbl:<26}" for lbl in all_results)
    print(header)
    print("-" * len(header))
    for m in metrics:
        row = f"{m:<12}"
        for lbl in all_results:
            s = all_results[lbl].get(m, {})
            if s:
                row += f"{s['mean']}±{s['stdev']:<22}"
            else:
                row += f"{'N/A':<26}"
        print(row)

    summary_fp = out_dir / "summary.json"
    summary_fp.write_text(json.dumps(all_results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  汇总: {summary_fp}")


if __name__ == "__main__":
    main()
