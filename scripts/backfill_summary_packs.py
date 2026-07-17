# -*- coding: utf-8 -*-
"""Backfill missing semantic summary packs from existing chapter text.

Chapters whose finalization crashed (e.g. NameErrors in memory_tree /
semantic_compressor steps) never persisted a ``chapter_NNNNNN_pack.json``.
This script regenerates those packs from the chapter text so that
``load_recent_packs`` has memory context to inject for subsequent generations.

Usage (run from the project root, e.g. D:\\AI_NovelGenerator):
    python scripts/backfill_summary_packs.py wxhyj
    python scripts/backfill_summary_packs.py wxhyj 1 10
    python scripts/backfill_summary_packs.py wxhyj 1 10 --no-llm

``--no-llm`` uses the rule-based compressor (free, lower fidelity). Without it,
the script reads config.json for LLM credentials and uses the configured model.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

# Allow running from project root without install.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from novel_generator.semantic_compressor import (  # noqa: E402
    compress_chapter_summary,
    save_pack,
)


def _find_chapter_text(novel_dir: str, chapter: int) -> str | None:
    for name in (f"chapter_{chapter}.txt", f"Chapter_{chapter}.txt"):
        p = os.path.join(novel_dir, "chapters", name)
        if os.path.exists(p):
            return p
        p2 = os.path.join(novel_dir, name)
        if os.path.exists(p2):
            return p2
    return None


def _build_llm_adapter(novel_dir: str):
    cfg_path = os.path.join(novel_dir, "config.json")
    if not os.path.exists(cfg_path):
        return None
    try:
        cfg = json.load(open(cfg_path, encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    api_key = cfg.get("llm_api_key") or cfg.get("api_key") or ""
    if not api_key:
        return None
    try:
        from llm_adapters import create_llm_adapter

        return create_llm_adapter(
            api_key=api_key,
            base_url=cfg.get("llm_base_url", ""),
            model_name=cfg.get("llm_model", cfg.get("model_name", "")),
            temperature=float(cfg.get("temperature", 0.7)),
            interface_format=cfg.get("llm_interface_format", "openai"),
            max_tokens=int(cfg.get("max_tokens", 4096)),
            timeout=int(cfg.get("timeout", 600)),
        )
    except Exception as exc:  # noqa: BLE001
        print(f"  [warn] could not build LLM adapter: {exc}")
        return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("novel_dir", help="Novel project directory (e.g. wxhyj)")
    ap.add_argument("start", type=int, nargs="?", default=1)
    ap.add_argument("end", type=int, nargs="?", default=9999)
    ap.add_argument("--no-llm", action="store_true", help="rule-based compression only")
    ap.add_argument("--force", action="store_true", help="overwrite existing packs")
    args = ap.parse_args()

    novel_dir = args.novel_dir
    if not os.path.isdir(novel_dir):
        print(f"novel dir not found: {novel_dir}")
        return 1

    sl_dir = os.path.join(novel_dir, "story_ledger")
    chapters_sl = os.path.join(sl_dir, "chapters")
    os.makedirs(chapters_sl, exist_ok=True)

    adapter = None if args.no_llm else _build_llm_adapter(novel_dir)
    if adapter is None and not args.no_llm:
        print("[info] no usable LLM adapter; falling back to rule-based compression")

    rebuilt = 0
    skipped = 0
    chapter = args.start
    while chapter <= args.end:
        text_path = _find_chapter_text(novel_dir, chapter)
        if not text_path:
            if chapter > args.end and chapter > args.start + 50:
                break
            chapter += 1
            continue
        pack_path = os.path.join(chapters_sl, f"chapter_{chapter:06d}_pack.json")
        if os.path.exists(pack_path) and not args.force:
            skipped += 1
            chapter += 1
            continue
        text = open(text_path, encoding="utf-8", errors="replace").read()
        if len(text.strip()) < 100:
            print(f"  ch{chapter}: text too short, skip")
            chapter += 1
            continue
        mode = "LLM" if adapter else "rule"
        pack = compress_chapter_summary(text, chapter, adapter)
        save_pack(pack, sl_dir)
        rebuilt += 1
        print(f"  ch{chapter}: rebuilt ({mode}) -> {pack_path}")
        chapter += 1
        # Stop once we run past the last available chapter text.
        if chapter > args.end:
            break

    print(f"\nDone: {rebuilt} rebuilt, {skipped} skipped (already present).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
