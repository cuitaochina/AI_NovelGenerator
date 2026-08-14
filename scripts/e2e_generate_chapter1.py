# -*- coding: utf-8 -*-
"""端到端验证：用真实 GLM-5.2 + 真实 chapter.py pipeline 生成第1章草稿。

九轮改动（温度0.8、字数硬上限、风格锚、反tic、截断修复）首次端到端验证。
生成后跑客观指标，和现有 baseline (chapter_1.txt: 12560字, 43短句段) 对比。
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import json
from novel_generator.chapter import generate_chapter_draft

# 真实 GLM-5.2 配置（含已改的温度0.8）
cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
g = cfg["llm_configs"]["GLM-5.2"]
emb = cfg["embedding_configs"]["SiliconFlow"]

bp = (ROOT / "wxhyj" / "chapter_blueprints" / "chapter_1.txt").read_text(encoding="utf-8")

print("=" * 60)
print("  端到端验证：真实 GLM-5.2 @ temp=" + str(g["temperature"]) + " 生成第1章")
print("=" * 60)
print(f"  字数目标: 6000 (min 4000), max_tokens={g['max_tokens']}")
t0 = time.time()

try:
    content = generate_chapter_draft(
        api_key=g["api_key"],
        base_url=g["base_url"],
        model_name=g["model_name"],
        filepath=str(ROOT / "wxhyj"),
        novel_number=1,
        word_number=6000,
        min_word_number=4000,
        temperature=g["temperature"],
        user_guidance="",
        characters_involved="秦昭野,孟獠,老瘸子",
        key_items=bp,
        scene_location="边荒黑石矿场",
        time_constraint="深冬",
        embedding_api_key=emb["api_key"],
        embedding_url=emb["base_url"],
        embedding_interface_format=emb["interface_format"],
        embedding_model_name=emb["model_name"],
        embedding_retrieval_k=emb.get("retrieval_k", 4),
        interface_format=g["interface_format"],
        max_tokens=g["max_tokens"],
        timeout=600,
        language_purity_enabled=False,  # 关掉避免额外LLM调用
        auto_correct_mixed_language=False,
        auto_optimize=False,  # 直接拿主生成结果
    )
    elapsed = time.time() - t0
    print(f"\n  生成完成: {elapsed:.0f}s, {len(content)} 字符")
    print(f"  存到: wxhyj/ab_test/chapter1_new_e2e.txt")
    out = ROOT / "wxhyj" / "ab_test" / "chapter1_new_e2e.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(content, encoding="utf-8")
except Exception as e:
    elapsed = time.time() - t0
    print(f"\n  FAILED after {elapsed:.0f}s: {type(e).__name__}: {str(e)[:200]}")
    import traceback
    traceback.print_exc()
