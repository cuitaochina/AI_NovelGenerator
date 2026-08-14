# -*- coding: utf-8 -*-
"""章节正文客观指标分析。

用途：量化 2026-07-25 诊断中肉眼可见的四类通病，给出可复算的基线/对比数据。
指标全部基于正文字面特征，无主观评分，可对改造前后章节做客观对比。

用法：
    python scripts/analyze_chapter_style.py <chapter_file> [chapter_file ...]
    python scripts/analyze_chapter_style.py --dir wxhyj/chapters

输出：每章一行指标 + 全局汇总。所有指标解释见各函数 docstring。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

# ---------- 指标定义 ----------

# 明喻：中文常见明喻句式。匹配 "像/如同/仿佛/宛若/犹如 ... 一样/一般/似的"
_SIMILE_RE = re.compile(
    r"(?:像|如同|仿佛|宛若|犹如|好似|宛如)[^，。；！？\n]{1,40}?(?:一样|一般|似的|般)"
    r"|(?:像|如同|仿佛|宛若|犹如|好似|宛如)[^，。；！？\n]{1,40}",
)

# 否定三连式："不是A，不是B，而是C" / "不是A，不是B，是C"
_NEG_TRIPLE_RE = re.compile(
    r"不是[^，。\n]{1,30}?，[^。\n]{0,5}?不是[^，。\n]{1,30}?，(?:而)?是"
)

# 编辑自述泄漏：终润/出版级章节/金牌编辑等元文本
_EDITORIAL_LEAK_RE = re.compile(r"(终润定稿|出版级章节|终润思路|金牌编辑|编辑修改精评)")

# 科技词残留（与 _EPIC_QUALITY_RULES 第4条禁用清单对齐）
_TECH_VOCAB_RE = re.compile(
    r"(载体|变量|模块|编码|算法|协议|缓存|指令集|逻辑门|信号源|样本量|交叉验证)"
)


def _split_paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n+", text) if p.strip()]


def _is_short_standalone(paragraph: str, max_chars: int = 12) -> bool:
    """短句独立成段：整段是单个短句（≤max_chars 且以句号/叹号/问号结尾，无逗号连接的长句）。"""
    s = paragraph.strip()
    if len(s) > max_chars:
        return False
    # 去掉引号后的纯短句也算，如 "他睁开眼。"
    return bool(re.fullmatch(r"[“”\"'《【]?(?:[^，；]{1,12}[。！？…])", s))


def count_short_standalone_paragraphs(text: str, max_chars: int = 12) -> int:
    """短句独立成段计数。

    诊断证据：正文里 "他睁开眼。" "一座碑。" "三步。" "一道伟力。" 高频独立成段。
    偶用有效（重音/转折），通篇堆叠即为 AI 腔节奏惯性。基线数据用于对比松绑后是否下降。
    """
    return sum(1 for p in _split_paragraphs(text) if _is_short_standalone(p, max_chars))


def count_similes(text: str) -> int:
    """明喻计数。

    诊断证据：_EPIC_QUALITY_RULES 原定每千字≤2个，实测远超；且为避黑名单硬造生僻物象。
    """
    return len(_SIMILE_RE.findall(text))


def count_negative_triples(text: str) -> int:
    """否定三连式（不是A不是B而是C）计数。

    诊断证据：通篇高频出现，是 AI 腔的标志句式。新增约束要求整章≤2次。
    """
    return len(_NEG_TRIPLE_RE.findall(text))


def has_editorial_leak(text: str) -> bool:
    """是否残留编辑自述 preamble（第12章实测泄漏类型）。"""
    return bool(_EDITORIAL_LEAK_RE.search(text[:500]))


def has_tech_vocab(text: str) -> bool:
    """是否含禁用科技词。"""
    return bool(_TECH_VOCAB_RE.search(text))


# ---------- 汇总 ----------

def analyze(text: str) -> dict:
    cjk = len(re.findall(r"[\u4e00-\u9fff]", text))
    kchars = max(cjk, 1) / 1000.0
    return {
        "chars": len(text),
        "cjk_chars": cjk,
        "short_standalone": count_short_standalone_paragraphs(text),
        "short_standalone_per_k": round(count_short_standalone_paragraphs(text) / kchars, 1),
        "similes": count_similes(text),
        "similes_per_k": round(count_similes(text) / kchars, 1),
        "negative_triples": count_negative_triples(text),
        "editorial_leak": has_editorial_leak(text),
        "tech_vocab": has_tech_vocab(text),
    }


def fmt_row(num: int, name: str, m: dict) -> str:
    flag = ""
    if m["editorial_leak"]:
        flag += " [LEAK]"
    if m["tech_vocab"]:
        flag += " [TECH]"
    return (
        f"  ch{num:<3} {name[:28]:<28} "
        f"中文字={m['cjk_chars']:>5}  "
        f"短句段={m['short_standalone']:>3} ({m['short_standalone_per_k']}/k)  "
        f"明喻={m['similes']:>3} ({m['similes_per_k']}/k)  "
        f"否定三连={m['negative_triples']:>2}{flag}"
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("files", nargs="*", help="章节 txt 文件")
    ap.add_argument("--dir", help="批量分析一个目录下的 chapter_*.txt")
    args = ap.parse_args(argv)

    paths: list[Path] = []
    for f in args.files:
        p = Path(f)
        if p.is_file():
            paths.append(p)
    if args.dir:
        d = Path(args.dir)
        paths.extend(sorted(d.glob("chapter_*.txt")))
    if not paths:
        ap.error("需要至少一个章节文件或 --dir")

    print(f"分析 {len(paths)} 个章节\n")
    all_metrics = []
    for p in paths:
        m = re.search(r"chapter_(\d+)", p.name)
        num = int(m.group(1)) if m else 0
        text = p.read_text(encoding="utf-8")
        am = analyze(text)
        all_metrics.append(am)
        print(fmt_row(num, p.name, am))

    if len(all_metrics) > 1:
        print("\n" + "=" * 80)
        n = len(all_metrics)
        print(
            f"  汇总({n}章)  "
            f"短句段均={sum(x['short_standalone'] for x in all_metrics)/n:.1f}  "
            f"明喻均={sum(x['similes'] for x in all_metrics)/n:.1f}  "
            f"明喻/k均={sum(x['similes_per_k'] for x in all_metrics)/n:.1f}  "
            f"否定三连同均={sum(x['negative_triples'] for x in all_metrics)/n:.1f}  "
            f"泄漏章节={sum(1 for x in all_metrics if x['editorial_leak'])}  "
            f"含科技词章节={sum(1 for x in all_metrics if x['tech_vocab'])}"
        )
        print("\n  参考线（_EPIC_QUALITY_RULES 改造后期望）:")
        print("    明喻/k: 目标 ≤2.0（原规则即此）")
        print("    否定三连: 目标 ≤2/章（新增约束）")
        print("    泄漏: 目标 0 章")
    return 0


if __name__ == "__main__":
    sys.exit(main())
