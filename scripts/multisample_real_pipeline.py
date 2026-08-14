# -*- coding: utf-8 -*-
"""走真实 chapter.py pipeline 的多次采样，测生产路径字数稳定性。

关键区别（vs multisample_eval.py）：这个走 generate_chapter_draft，
内部经 generate_chapter_by_scenes（有第6轮的 hard_cap 字数预算控制），
是 UI 真实使用的路径。
"""
import json
import re
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

from novel_generator.chapter import generate_chapter_draft

cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
g = cfg["llm_configs"]["GLM-5.2"]
emb = cfg["embedding_configs"]["SiliconFlow"]
bp = (ROOT / "wxhyj" / "chapter_blueprints" / "chapter_1.txt").read_text(encoding="utf-8")

N = 3
out_dir = ROOT / "wxhyj" / "multisample_real"
out_dir.mkdir(parents=True, exist_ok=True)


def measure(text):
    zh = len(re.findall(r"[\u4e00-\u9fff]", text))
    paras = [p.strip() for p in text.split("\n") if p.strip()]
    simile = len(re.findall(r"犹如|宛如|恍如|有如|像是|仿佛|好似|恍若|如同", text))
    neg = len(re.findall(r"不是.{1,12}[，，].{0,3}(?:不是|更不是|也不是)", text))
    short = sum(1 for p in paras if len(p) <= 8)
    return {"zh": zh, "short": short, "short/k": round(short / max(zh, 1) * 1000, 1),
            "simile": simile, "neg": neg}


results = []
for i in range(N):
    print(f"\n[{i+1}/{N}] 真实 pipeline 生成中 (预计2-4分钟)...")
    t0 = time.time()
    try:
        content = generate_chapter_draft(
            api_key=g["api_key"], base_url=g["base_url"], model_name=g["model_name"],
            filepath=str(ROOT / "wxhyj"), novel_number=1, word_number=6000, min_word_number=4000,
            temperature=g["temperature"], user_guidance="",
            characters_involved="秦昭野,孟獠,老瘸子", key_items=bp,
            scene_location="边荒黑石矿场", time_constraint="深冬",
            embedding_api_key=emb["api_key"], embedding_url=emb["base_url"],
            embedding_interface_format=emb["interface_format"], embedding_model_name=emb["model_name"],
            embedding_retrieval_k=emb.get("retrieval_k", 4),
            interface_format=g["interface_format"], max_tokens=g["max_tokens"], timeout=600,
            language_purity_enabled=False, auto_correct_mixed_language=False, auto_optimize=False,
        )
        elapsed = time.time() - t0
        m = measure(content)
        m["elapsed"] = round(elapsed, 0)
        results.append(m)
        (out_dir / f"real_{i}.txt").write_text(content, encoding="utf-8")
        print(f"  {elapsed:.0f}s  zh={m['zh']}  short={m['short']}  simile={m['simile']}  neg={m['neg']}")
    except Exception as e:
        elapsed = time.time() - t0
        print(f"  FAIL after {elapsed:.0f}s: {type(e).__name__}: {str(e)[:120]}")

print(f"\n\n{'='*60}")
print(f"  真实 pipeline 多次采样 (n={len(results)})")
print(f"{'='*60}")
if results:
    for k in ["zh", "short", "short/k", "simile", "neg"]:
        vals = [r[k] for r in results]
        sd = statistics.stdev(vals) if len(vals) > 1 else 0
        print(f"  {k}: {round(statistics.mean(vals),1)} ± {round(sd,1)}  range={min(vals)}-{max(vals)}")
    print(f"\n  目标: zh≈6000 (4000-7200)")
    over = sum(1 for r in results if r["zh"] > 7200)
    print(f"  超标次数: {over}/{len(results)}")
(out_dir / "summary.json").write_text(
    json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
