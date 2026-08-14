#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
网文 LoRA 训练数据准备脚本
自动下载中文网文语料 + 从项目提取高质量样本 → 输出 SFT 训练 JSONL

用法:
    python scripts/prepare_training_data.py --sources hf,local --output training_data.jsonl --max-samples 3000
    python scripts/prepare_training_data.py --sources hf --dataset wdndev/webnovel-chinese --output training_data.jsonl
    python scripts/prepare_training_data.py --sources local --output training_data.jsonl  # 只用项目自有数据
"""

import argparse
import json
import logging
import os
import random
import re
import sys
from pathlib import Path
from typing import Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = PROJECT_ROOT / "training_data.jsonl"
DEFAULT_WXHYJ = PROJECT_ROOT / "wxhyj"

MIN_PARAGRAPH_LEN = 300
MAX_PARAGRAPH_LEN = 4000
MAX_INPUT_RATIO = 0.4
INSTRUCTIONS = [
    "请用高质量的网文风格续写并完成以下段落，保持文风一致",
    "以下是一段网文的开头，请自然续写到完整",
    "请以专业网文作者的笔触完成以下场景的写作",
    "续写以下文字，保持叙事节奏和角色声音的一致性",
    "请完成以下网文段落的创作，注意感官描写和情感张力",
]


def build_sample(text: str, instruction: str | None = None) -> dict[str, str] | None:
    text = text.strip()
    if len(text) < MIN_PARAGRAPH_LEN or len(text) > MAX_PARAGRAPH_LEN:
        return None
    text = re.sub(r"\n{3,}", "\n\n", text)
    split_point = int(len(text) * MAX_INPUT_RATIO)
    for _ in range(5):
        boundary = text.rfind("。", 0, split_point)
        if boundary == -1:
            boundary = text.rfind("！", 0, split_point)
        if boundary == -1:
            boundary = text.rfind("\n", 0, split_point)
        if boundary > MIN_PARAGRAPH_LEN // 2:
            split_point = boundary + 1
            break
        split_point = int(split_point * 0.8)
    inp = text[:split_point].strip()
    out = text.strip()
    if len(inp) < 50 or len(out) - len(inp) < 100:
        return None
    return {
        "instruction": instruction or random.choice(INSTRUCTIONS),
        "input": inp,
        "output": out,
    }


def extract_from_local(wxhyj_dir: Path, max_samples: int = 500) -> list[dict]:
    samples: list[dict] = []
    chapters_dir = wxhyj_dir / "chapters"
    if not chapters_dir.exists():
        logger.warning("chapters 目录不存在: %s", chapters_dir)
        return samples
    for fname in sorted(chapters_dir.iterdir()):
        if not fname.suffix == ".txt":
            continue
        try:
            text = fname.read_text(encoding="utf-8")
        except Exception:
            continue
        lines = text.strip().split("\n")
        body_lines = []
        started = False
        for line in lines:
            stripped = line.strip()
            if not started and (stripped.startswith("第") and "章" in stripped[:10]):
                started = True
                continue
            if not started and not stripped:
                continue
            started = True
            body_lines.append(line)
        body = "\n".join(body_lines).strip()
        if not body:
            continue
        window_size = 1500
        step = 1000
        pos = 0
        while pos < len(body) and len(samples) < max_samples:
            chunk = body[pos : pos + window_size]
            if len(chunk) >= MIN_PARAGRAPH_LEN:
                sample = build_sample(chunk)
                if sample:
                    sample["source"] = f"local:{fname.name}"
                    samples.append(sample)
            pos += step
    logger.info("本地数据提取完成: %d 条", len(samples))
    return samples


def extract_from_hf_webnovel(max_samples: int = 2000) -> list[dict]:
    samples: list[dict] = []
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("需要安装 datasets: pip install datasets")
        return samples
    logger.info("从 HuggingFace 加载 wdndev/webnovel-chinese ...")
    try:
        ds = load_dataset("wdndev/webnovel-chinese", split="train", streaming=True)
    except Exception as e:
        logger.error("加载失败: %s", e)
        return samples
    count = 0
    for item in ds:
        text = item.get("text", "")
        title = item.get("title", "未知")
        if not text or len(text) < MIN_PARAGRAPH_LEN:
            continue
        paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
        random.shuffle(paragraphs)
        for para in paragraphs[:3]:
            sample = build_sample(para)
            if sample:
                sample["source"] = f"hf_webnovel:{title}"
                samples.append(sample)
                count += 1
                if count >= max_samples:
                    break
        if count >= max_samples:
            break
    logger.info("HuggingFace webnovel-chinese 提取完成: %d 条", len(samples))
    return samples


def extract_from_hf_sft(max_samples: int = 2000) -> list[dict]:
    samples: list[dict] = []
    try:
        from datasets import load_dataset
    except ImportError:
        logger.error("需要安装 datasets: pip install datasets")
        return samples
    logger.info("从 HuggingFace 加载 Lunzima/webnovel_chn_sft ...")
    try:
        ds = load_dataset("Lunzima/webnovel_chn_sft", split="train", streaming=True)
    except Exception as e:
        logger.warning("加载 Lunzima/webnovel_chn_sft 失败: %s", e)
        logger.info("尝试 zxbsmk/webnovel_cn ...")
        try:
            ds = load_dataset("zxbsmk/webnovel_cn", split="train", streaming=True)
        except Exception as e2:
            logger.error("两个 SFT 数据集都加载失败: %s", e2)
            return samples
    for item in ds:
        prompt = item.get("prompt") or item.get("instruction") or ""
        response = item.get("response") or item.get("output") or ""
        inp = item.get("input", "")
        if not response or len(response) < MIN_PARAGRAPH_LEN:
            continue
        sample = {
            "instruction": prompt[:200] if prompt else random.choice(INSTRUCTIONS),
            "input": inp[:2000] if inp else "",
            "output": response[:MAX_PARAGRAPH_LEN],
            "source": "hf_sft",
        }
        samples.append(sample)
        if len(samples) >= max_samples:
            break
    logger.info("HuggingFace SFT 数据提取完成: %d 条", len(samples))
    return samples


def extract_from_hf_coig_writer(max_samples: int = 500) -> list[dict]:
    samples: list[dict] = []
    try:
        from datasets import load_dataset
    except ImportError:
        return samples
    logger.info("从 HuggingFace 加载 m-a-p/COIG-Writer ...")
    try:
        ds = load_dataset("m-a-p/COIG-Writer", split="train", streaming=True)
    except Exception as e:
        logger.warning("COIG-Writer 加载失败: %s", e)
        return samples
    for item in ds:
        query = item.get("query", "")
        answer = item.get("answer", "")
        if not answer or len(answer) < MIN_PARAGRAPH_LEN:
            continue
        sample = {
            "instruction": query[:300] if query else random.choice(INSTRUCTIONS),
            "input": "",
            "output": answer[:MAX_PARAGRAPH_LEN],
            "source": "coig_writer",
        }
        samples.append(sample)
        if len(samples) >= max_samples:
            break
    logger.info("COIG-Writer 提取完成: %d 条", len(samples))
    return samples


def deduplicate(samples: list[dict]) -> list[dict]:
    seen: set[str] = set()
    result: list[dict] = []
    for s in samples:
        key = s["output"][:200]
        if key in seen:
            continue
        seen.add(key)
        result.append(s)
    logger.info("去重: %d → %d", len(samples), len(result))
    return result


def save_jsonl(samples: list[dict], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        for s in samples:
            clean = {k: v for k, v in s.items() if k in ("instruction", "input", "output")}
            f.write(json.dumps(clean, ensure_ascii=False) + "\n")
    total_chars = sum(len(s["output"]) for s in samples)
    logger.info("已保存 %d 条训练样本 → %s", len(samples), output_path)
    logger.info("总输出字符数: %d (约 %dK 字)", total_chars, total_chars // 1024)


def main():
    parser = argparse.ArgumentParser(description="网文 LoRA 训练数据准备")
    parser.add_argument("--sources", default="hf,local", help="数据源 (hf,local,coig,sft)")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT), help="输出 JSONL 路径")
    parser.add_argument("--max-samples", type=int, default=3000, help="最大样本数")
    parser.add_argument("--wxhyj-dir", default=str(DEFAULT_WXHYJ), help="项目章节目录")
    parser.add_argument("--no-dedup", action="store_true", help="跳过去重")
    args = parser.parse_args()

    sources = args.sources.split(",")
    all_samples: list[dict] = []
    per_source = args.max_samples // max(len(sources), 1)

    if "local" in sources:
        all_samples.extend(extract_from_local(Path(args.wxhyj_dir), per_source))
    if "hf" in sources:
        all_samples.extend(extract_from_hf_webnovel(per_source))
    if "sft" in sources:
        all_samples.extend(extract_from_hf_sft(per_source))
    if "coig" in sources:
        all_samples.extend(extract_from_hf_coig_writer(per_source))

    if not args.no_dedup:
        all_samples = deduplicate(all_samples)

    if len(all_samples) > args.max_samples:
        random.seed(42)
        random.shuffle(all_samples)
        all_samples = all_samples[: args.max_samples]

    if not all_samples:
        logger.error("未提取到任何训练样本")
        sys.exit(1)

    save_jsonl(all_samples, Path(args.output))

    from collections import Counter

    source_counts = Counter(s.get("source", "unknown") for s in all_samples)
    logger.info("数据源分布:")
    for src, cnt in source_counts.most_common():
        logger.info("  %s: %d 条 (%.1f%%)", src, cnt, cnt / len(all_samples) * 100)


if __name__ == "__main__":
    main()
