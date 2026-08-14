# -*- coding: utf-8 -*-
"""拦截 generate_chapter_draft 的所有 LLM 调用，按顺序打标签，验证字数约束是否真进主 prompt。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8")

import novel_generator.chapter as chapter_mod
from novel_generator.chapter import generate_chapter_draft

calls = []


class _FakeAdapter:
    def __init__(self, *a, **kw):
        pass

    def invoke(self, prompt: str) -> str:
        calls.append(prompt)
        return ""


def _fake_create(*a, **kw):
    return _FakeAdapter()


chapter_mod.create_llm_adapter = _fake_create

bp = (ROOT / "wxhyj" / "chapter_blueprints" / "chapter_1.txt").read_text(encoding="utf-8")

try:
    generate_chapter_draft(
        api_key="fake", base_url="fake", model_name="fake",
        filepath=str(ROOT / "wxhyj"), novel_number=1, word_number=6000, min_word_number=4000,
        temperature=0.8, user_guidance="",
        characters_involved="秦昭野,孟獠,老瘸子", key_items=bp,
        scene_location="边荒黑石矿场", time_constraint="深冬",
        embedding_api_key="fake", embedding_url="fake", embedding_interface_format="SiliconFlow",
        embedding_model_name="fake", interface_format="智谱AI", max_tokens=32768, timeout=30,
        language_purity_enabled=False, auto_optimize=False,
    )
except Exception as e:
    print(f"[note] raised (expected): {type(e).__name__}: {str(e)[:100]}")

print(f"\n共 {len(calls)} 次 LLM invoke")
# 存第一个 invoke 供离线分析
if calls:
    fp = ROOT / "wxhyj" / "ab_test" / "REAL_chapter1_invoke0.txt"
    fp.parent.mkdir(parents=True, exist_ok=True)
    fp.write_text(calls[0], encoding="utf-8")
    print(f"invoke#0 已存: {fp}")
for i, p in enumerate(calls):
    print(f"\n=== invoke #{i} ({len(p)} 字符) ===")
    for kw in ["硬性上限", "冗余渲染", "字数区间", "合格区间", "目标字数", "字数要求", "4500", "6000"]:
        if kw in p:
            idx = p.find(kw)
            print(f"  HIT [{kw}] @ {idx}: {p[max(0,idx-20):idx+50]}")
