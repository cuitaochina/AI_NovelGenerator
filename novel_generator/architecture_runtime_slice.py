from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any


TOP_SECTION_HEADING_RE = re.compile(r"^##\s+(\d+)\.\s+.*$", re.MULTILINE)
_FOCUS_TERM_RE = re.compile(r"[A-Za-z0-9\u4e00-\u9fff·_-]{2,16}")
_FOCUS_STOP_WORDS = {
    "以及",
    "然后",
    "这个",
    "那个",
    "章节",
    "本章",
    "当前",
    "要求",
    "内容",
    "需要",
    "可以",
    "必须",
    "生成",
    "剧情",
    "人物",
    "设定",
    "世界观",
    "故事",
    "小说",
    "主线",
}


def split_top_sections(text: str) -> list[tuple[int, str]]:
    matches = list(TOP_SECTION_HEADING_RE.finditer(text or ""))
    sections: list[tuple[int, str]] = []
    for idx, match in enumerate(matches):
        section_num = int(match.group(1))
        start = match.start()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
        sections.append((section_num, text[start:end].strip()))
    return sections


def _in_ranges(section_num: int, ranges: Iterable[tuple[int, int]]) -> bool:
    for start, end in ranges:
        if start <= section_num <= end:
            return True
    return False


def build_runtime_architecture_view(
    architecture_text: str,
    ranges: tuple[tuple[int, int], ...] = ((0, 12), (88, 150)),
) -> str:
    text = (architecture_text or "").strip()
    if not text:
        return ""

    sections = split_top_sections(text)
    if not sections:
        return text

    filtered = [body for section_num, body in sections if _in_ranges(section_num, ranges)]
    return "\n\n".join(filtered).strip()


def _extract_focus_terms(*parts: Any, max_terms: int = 24) -> list[str]:
    terms: list[str] = []
    for part in parts:
        text = str(part or "")
        if not text.strip():
            continue
        for token in _FOCUS_TERM_RE.findall(text.lower()):
            if token in _FOCUS_STOP_WORDS:
                continue
            if token not in terms:
                terms.append(token)
                if len(terms) >= max_terms:
                    return terms
    return terms


def build_runtime_architecture_context(
    architecture_text: str,
    *,
    max_chars: int = 18000,
    required_sections: tuple[int, ...] = (0, 88, 141),
    focus_text: str = "",
    section_numbers_hint: tuple[int, ...] = (),
    max_chars_per_section: int = 2800,
    ignore_budget: bool = False,
) -> str:
    """
    构建“预算内运行时架构上下文”，防止整份架构塞入上下文导致漂移。
    策略：
    1) 先过滤在线执行白名单（0-12,88-141）；
    2) 必保关键节 required_sections；
    3) 结合 focus_text / section hint 对剩余节排序；
    4) 在 max_chars 预算内拼接，必要时按节截断。
    """
    runtime_text = build_runtime_architecture_view(architecture_text)
    if not runtime_text:
        text = (architecture_text or "").strip()
        return text[: max(1000, int(max_chars))] if text else ""

    if ignore_budget:
        return runtime_text

    sections = split_top_sections(runtime_text)
    if not sections:
        return runtime_text[: max(1000, int(max_chars))]

    budget = max(1000, int(max_chars))
    per_section_limit = max(300, int(max_chars_per_section))
    focus_terms = _extract_focus_terms(focus_text)
    hint_set = {int(x) for x in section_numbers_hint}

    section_map = {num: body for num, body in sections}
    ordered_numbers = [num for num, _ in sections]
    required = [num for num in required_sections if num in section_map]
    remaining = [num for num in ordered_numbers if num not in required]

    def _section_score(section_num: int, section_body: str) -> int:
        score = 0
        lowered = section_body.lower()
        if section_num in hint_set:
            score += 200
        for term in focus_terms:
            if term in lowered:
                score += 5
        return score

    ranked_remaining = sorted(
        remaining,
        key=lambda num: (_section_score(num, section_map[num]), -num),
        reverse=True,
    )
    candidates = required + ranked_remaining

    selected_parts: list[str] = []
    used_chars = 0
    truncated = False

    for section_num in candidates:
        body = section_map.get(section_num, "").strip()
        if not body:
            continue
        clipped = body
        if len(clipped) > per_section_limit:
            clipped = clipped[:per_section_limit].rstrip()
            truncated = True

        extra_sep = 2 if selected_parts else 0
        extra_len = len(clipped) + extra_sep
        remaining_budget = budget - used_chars
        if extra_len > remaining_budget:
            # required 节允许在预算末尾做最小截断保留
            if section_num in required and remaining_budget > 120:
                take_len = max(120, remaining_budget - extra_sep)
                clipped = clipped[:take_len].rstrip()
                extra_len = len(clipped) + extra_sep
                truncated = True
            else:
                continue

        if extra_len <= 0:
            continue
        selected_parts.append(clipped)
        used_chars += extra_len
        if used_chars >= budget:
            break

    context_text = "\n\n".join(selected_parts).strip()
    if not context_text:
        context_text = runtime_text[:budget]
        truncated = True

    if truncated and len(context_text) + 32 <= budget:
        context_text = (
            context_text
            + "\n\n【系统提示：运行时架构已按预算裁剪，避免上下文漂移】"
        )
    return context_text


# Pattern for chapter ranges in plot-point items. Matches both
# "第3章" / "第4-5章" (subsection 15.1 style) and bare "91-95章" (15.2+ style).
_CHAPTER_RANGE_ITEM_RE = re.compile(
    r"^\s*\d+\.\s+(?:.*?第\s*)?(\d+)\s*[-—–~到]\s*(\d+)\s*章"
)
_CHAPTER_SINGLE_ITEM_RE = re.compile(
    r"^\s*\d+\.\s+(?:.*?第\s*)?(\d+)\s*章"
)


def _filter_plot_body_by_chapter(body: str, chapter: int, window: int = 15) -> str:
    """Keep only plot-point items near *chapter*, preserving headers/explanations.

    Items like '3. 第3章：...' are filtered by chapter proximity.  Non-item
    lines (section headers, explanations, subsection markers) are always kept.
    The first and last items are always retained for narrative-arc context.
    """
    lines = body.split("\n")
    # Find item lines and their chapter ranges
    item_indices: list[tuple[int, int, int]] = []  # (line_idx, lo, hi)
    for i, line in enumerate(lines):
        m = _CHAPTER_RANGE_ITEM_RE.match(line)
        if m:
            item_indices.append((i, int(m.group(1)), int(m.group(2))))
            continue
        m2 = _CHAPTER_SINGLE_ITEM_RE.match(line)
        if m2:
            ch = int(m2.group(1))
            item_indices.append((i, ch, ch))

    if not item_indices:
        return body  # No chapter-numbered items (e.g. 高光场景); keep all

    lo_bound = max(1, chapter - window)
    hi_bound = chapter + window
    keep_lines: set[int] = set()
    # Always keep first and last items for arc context
    if item_indices:
        keep_lines.add(item_indices[0][0])
        keep_lines.add(item_indices[-1][0])
    for idx, lo, hi in item_indices:
        if lo <= hi_bound and hi >= lo_bound:
            keep_lines.add(idx)

    result: list[str] = []
    prev_was_kept_item = False
    for i, line in enumerate(lines):
        is_item = any(idx == i for idx, _, _ in item_indices)
        if is_item:
            if i in keep_lines:
                result.append(line)
                prev_was_kept_item = True
            else:
                if prev_was_kept_item:
                    result.append("  ...（略去非本章邻近情节点）")
                    prev_was_kept_item = False
        else:
            result.append(line)
            prev_was_kept_item = False

    return "\n".join(result).rstrip()


def extract_volume_plot_view(
    architecture_text: str,
    chapter_number: int,
    max_chars: int = 8000,
    max_chars_per_section: int = 4500,
) -> str:
    """Extract the current volume's plot-point sections for draft context.

    Sections 13-87 hold volume-specific plot points (情节点, 高光场景, etc.)
    but are excluded from the runtime whitelist ``(0-12, 88-150)``.  This
    function pulls the sections whose titles explicitly reference the
    current chapter's volume so the LLM can see *what should happen*.

    Headings are sanitised (numeric prefix replaced with a marker) so the
    result never trips :func:`contains_archive_sections`.
    """
    text = (architecture_text or "").strip()
    if not text or chapter_number < 1:
        return ""

    boundaries = parse_volume_chapter_boundaries(text)
    if not boundaries:
        return ""
    current_vol = chapter_to_volume(chapter_number, boundaries)
    if current_vol is None:
        return ""

    sections = split_top_sections(text)
    vol_re = re.compile(r"卷\s*(\d+)\s*[-—–到]\s*卷?\s*(\d+)")
    matched: list[tuple[int, str]] = []
    for section_num, body in sections:
        if not (13 <= section_num <= 87):
            continue
        title_line = body.split("\n", 1)[0] if body else ""
        m = vol_re.search(title_line)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= current_vol <= hi:
                matched.append((section_num, body))

    if not matched:
        return ""

    budget = max(1000, int(max_chars))
    per_limit = max(500, int(max_chars_per_section))
    parts: list[str] = []
    used = 0
    for section_num, body in matched:
        body = body.strip()
        # Replace numeric heading so contains_archive_sections won't flag it
        body = re.sub(r"^(##\s+)\d+\.", r"\1◆", body, count=1, flags=re.MULTILINE)
        # Filter plot-point items by chapter proximity to reduce noise
        body = _filter_plot_body_by_chapter(body, chapter_number)
        if len(body) > per_limit:
            body = body[:per_limit].rstrip()
        extra = len(body) + 2  # separator
        if used + extra > budget:
            remaining = budget - used - 2
            if remaining < 300:
                break
            body = body[:remaining].rstrip()
        parts.append(body)
        used += len(body) + 2
        if used >= budget:
            break

    if not parts:
        return ""
    header = f"【当前卷（卷{current_vol}）情节点·动态注入】\n\n"
    return header + "\n\n".join(parts)


def contains_archive_sections(runtime_text: str, archive_start: int = 13, archive_end: int = 87) -> bool:
    for section_num, _ in split_top_sections(runtime_text or ""):
        if archive_start <= section_num <= archive_end:
            return True
    return False


def build_runtime_guardrail_brief(
    architecture_text: str,
    section_numbers: tuple[int, ...] = (0, 1, 4, 88, 141),
    max_chars_per_section: int = 1600,
) -> str:
    runtime_text = build_runtime_architecture_view(architecture_text)
    if not runtime_text:
        return ""

    section_map = {section_num: body for section_num, body in split_top_sections(runtime_text)}
    parts: list[str] = []
    for section_num in section_numbers:
        body = section_map.get(section_num, "").strip()
        if not body:
            continue
        if len(body) > max_chars_per_section:
            body = body[:max_chars_per_section].rstrip()
        parts.append(body)

    if not parts:
        return ""

    return "【运行时硬约束摘要】\n" + "\n\n".join(parts)


def collect_runtime_architecture_issues(
    architecture_text: str,
    required_sections: tuple[int, ...] = (0, 88, 141),
) -> list[str]:
    runtime_text = build_runtime_architecture_view(architecture_text)
    issues: list[str] = []
    if not runtime_text.strip():
        issues.append("运行时架构为空")
        return issues

    if contains_archive_sections(runtime_text):
        issues.append("运行时架构包含归档节（13-87）")

    section_numbers = {section_num for section_num, _ in split_top_sections(runtime_text)}
    for required in required_sections:
        if required not in section_numbers:
            issues.append(f"运行时架构缺少关键节：{required}")

    return issues


# --- foreshadowing lock view (chapter-local reveal discipline) ---

_FORESHADOW_RANGE_RE = re.compile(r"(\d+)\s*[-\u2013]\s*(\d+)")
_FORESHADOW_ROW_RE = re.compile(r"^\|\s*((?:S|A|B)\d+)\s*\|(.+)$", re.MULTILINE)


def extract_foreshadowing_section(architecture_text: str) -> str:
    """Return the body of section 88 (the S/A/B foreshadowing master table)."""
    m = re.search(r"^##\s*88\.", architecture_text or "", re.MULTILINE)
    if not m:
        return ""
    start = m.start()
    nxt = re.search(r"^##\s+\d+\.", architecture_text[start + 1 :], re.MULTILINE)
    end = start + 1 + nxt.start() if nxt else len(architecture_text)
    return architecture_text[start:end]


def parse_foreshadowing_items(section88: str) -> list[dict]:
    """Parse S/A/B table rows into structured items with setup/echo/resolve windows."""
    items: list[dict] = []
    for m in _FORESHADOW_ROW_RE.finditer(section88 or ""):
        rid = m.group(1)
        cells = [c.strip() for c in m.group(2).split("|")]
        cells = [c for c in cells if c != ""]
        desc = cells[0] if cells else ""
        ranges: list[tuple[int, int]] = []
        for c in cells[1:]:
            for rm in _FORESHADOW_RANGE_RE.finditer(c):
                ranges.append((int(rm.group(1)), int(rm.group(2))))
        if not ranges:
            continue
        items.append(
            {
                "id": rid,
                "tier": rid[0],
                "desc": desc,
                "setup": ranges[0],
                "echo": ranges[1] if len(ranges) >= 3 else None,
                "resolve": ranges[-1],
            }
        )
    return items


def _classify_foreshadow(item: dict, n: int) -> str:
    s_lo, s_hi = item["setup"]
    r_lo, r_hi = item["resolve"]
    if n < s_lo:
        return "禁止暴露"
    if n <= s_hi:
        return "仅可埋设"
    if n < r_lo:
        return "禁解可回响"
    if n <= r_hi:
        return "可回收"
    return "已过期"


def _foreshadow_lock_line(item: dict, state: str, n: int) -> str:
    s_lo, s_hi = item["setup"]
    r_lo, r_hi = item["resolve"]
    if state == "禁止暴露":
        window = f"埋设{s_lo}-{s_hi}/解决{r_lo}-{r_hi}，当前{n}远未到"
        verb = "禁止出现核心线索、命名、身份揭露或完整机制解释"
    elif state == "仅可埋设":
        window = f"埋设窗口{s_lo}-{s_hi}，当前处于埋设期"
        verb = "可埋悬念，但禁止给出成因、答案或完整解释"
    else:
        window = f"解决窗口{r_lo}-{r_hi}，当前仅可回响"
        verb = "可加深或回响，禁止正式解决或兑现"
    return f"- 【{state}】{item['id']} {item['desc']}：{window}；{verb}。"


def build_foreshadowing_lock_view(
    architecture_text: str,
    start_chapter: int,
    end_chapter: int,
    max_chars: int = 1500,
) -> str:
    """Build a chapter-local directive telling the writer which long-arc
    foreshadowing items are still locked (must not be exposed/resolved) for the
    given chapter range, so the generator does not front-load reveals that the
    architecture reserves for much later chapters.

    Strategy: always surface S-tier spine items plus any item whose setup/resolve
    window is within NEAR chapters of the current chapter; collapse far-future
    items into a single summary line to keep the directive sharp.
    """
    n = int(end_chapter)
    section88 = extract_foreshadowing_section(architecture_text or "")
    if not section88:
        return ""
    items = parse_foreshadowing_items(section88)
    if not items:
        return ""

    near = 200
    explicit: list[tuple[str, str, str]] = []
    collapsed = 0
    for it in items:
        state = _classify_foreshadow(it, n)
        if state in ("可回收", "已过期"):
            continue
        is_near = (it["setup"][0] <= n + near) or (it["resolve"][0] <= n + near)
        if it["tier"] == "S" or is_near:
            explicit.append((it["tier"], it["id"], _foreshadow_lock_line(it, state, n)))
        else:
            collapsed += 1

    order = {"S": 0, "A": 1, "B": 2}
    explicit.sort(key=lambda r: (order[r[0]], r[1]))
    body_lines = [r[2] for r in explicit]
    if collapsed:
        body_lines.append(
            f"- 【其余远期伏笔】另有 {collapsed} 条远期伏笔一律禁止提前暴露或解决，须留至各自窗口。"
        )

    header = (
        f"【伏笔锁定视图】当前章 {start_chapter}-{end_chapter}（以 {n} 章为准）。"
        "下列长线伏笔必须严格遵守进度窗口，禁止提前透支爽感：\n"
    )
    footer = (
        "\n硬规则：每条伏笔须满足“当前章≥对应窗口起点”才允许进入对应阶段；"
        "禁止用全名、直接答案、完整机制或上帝视角提前兑现；线索须残缺、被篡改或被抹去。"
    )
    out = header + "\n".join(body_lines) + footer
    if len(out) > max_chars:
        keep: list[str] = []
        used = len(header) + len(footer) + 6
        for ln in body_lines:
            if used + len(ln) + 1 > max_chars - 24:
                break
            keep.append(ln)
            used += len(ln) + 1
        keep.append("（伏笔清单已按优先级截断）")
        out = header + "\n".join(keep) + footer
    return out


# --- fate-alteration cadence view (改命经济纪律) ---

_FATE_SUBSECTION_RE = re.compile(r"^###\s*(136\.\d+)\s", re.MULTILINE)


def extract_section_136(architecture_text: str) -> str:
    """Return the body of section 136 (the deep-repair patch)."""
    m = re.search(r"^##\s*136\.", architecture_text or "", re.MULTILINE)
    if not m:
        return ""
    start = m.start()
    nxt = re.search(r"^##\s+\d+\.", architecture_text[start + 1 :], re.MULTILINE)
    end = start + 1 + nxt.start() if nxt else len(architecture_text)
    return architecture_text[start:end]


def _extract_fate_subsection(section136: str, sub_num: str) -> str:
    """Extract one ### 136.X subsection body (header through next ### or EOF)."""
    pat = re.compile(rf"^###\s*{re.escape(sub_num)}\s.*$", re.MULTILINE)
    m = pat.search(section136 or "")
    if not m:
        return ""
    start = m.start()
    nxt = re.search(r"^###\s+\d+\.\d+\s", section136[start + 1 :], re.MULTILINE)
    end = start + 1 + nxt.start() if nxt else len(section136)
    return section136[start:end].strip()


# Cooling distances in chapters (from 136.3.1). Deterministic spec, not parsed
# at call time so the directive is always sharp even if prose wording drifts.
_FATE_COOLING = {"小改命": 8, "中改命": 15, "大改命": 30}
_FATE_COOLING_STR = "、".join(f"{k}≥{v}章" for k, v in _FATE_COOLING.items())


def build_fate_alteration_cadence_view(
    architecture_text: str,
    start_chapter: int,
    end_chapter: int,
    max_chars: int = 1200,
) -> str:
    """Build a chapter-local directive on fate-alteration (改命) economy so the
    generator spaces fate edits by chapter difference (not in-world time),
    respects per-volume budgets, frames cooldowns in world-internal terms, and
    does not convert into a power-fantasy treadmill.

    The prior-events visibility comes from the existing prior_progress_brief
    (global_summary.txt), which records the last 改命; this directive supplies
    the *rules* the brief does not carry.
    """
    section136 = extract_section_136(architecture_text or "")
    if not section136:
        return ""

    # Compact rule digest pulled from the spec subsections (kept as concise
    # verbatim-ish phrases so the directive stays sharp and authoritative).
    rules = [
        f"改命冷却按章号差执行：{_FATE_COOLING_STR}（上一章改命后，本章距其不足该间距即禁止再次改命）。",
        "改命分级：大改命=结论改命（改写既定结局）；止损改命=中/小改命（仅缩减损失规模，不得把反派结构性胜场改写为“未发生”）。",
        "卷预算：每卷结论改命≤1次，止损改命≤2次；同一卷出现第二次结论改命即判红灯。",
        "冷却须用世界内化表达（如“因果反噬未尽，灵台无余力支撑第二次干涉”），禁止“X日内不得改命/冷却CD/读条”等游戏数值表述。",
        "每卷≥2章“静场余波章”：只写代价回响与礼制恢复，不写战力/数值升级。",
    ]
    body = "\n".join(f"- {r}" for r in rules)

    exec_directive = (
        f"\n本章执行：先查阅前文定稿摘要确认“最近一次改命的章节号与类型”，再按上述章号差判断本章是否允许改命。"
        f"当前章 {start_chapter}-{end_chapter}：若距上次改命不足冷却间距，本章必须改用纯智斗/肉体意志/他人破局推进，不得依赖天书改命取胜。"
        "若本章确需改命，须显式写出代价兑现（记忆抹除/能力衰减/寿元损耗），不得“无代价翻盘”。"
    )

    header = f"【改命经济纪律】当前章 {start_chapter}-{end_chapter}。改命必须遵守下列经济规则，禁止滥用：\n"
    out = header + body + exec_directive
    if len(out) > max_chars:
        out = out[: max_chars - 3].rstrip() + "…"
    return out


# --- classical-style guard view (反现代词汇渗透) ---

import re  # noqa: E402  (redundant when appended to slice module; harmless)

# Modern management / business / game-mechanic vocabulary banned from prose per
# section 136.4 of the architecture. The narrative_purity_validator already
# covers HUD/system-panel/data-flow terms; this list covers the *other* family
# (管理/商业/司法/游戏机制) that 136.4 explicitly forbids and that the existing
# validator does NOT catch. Each entry maps the banned term to a classical
# replacement so the generator has a concrete substitute, not just a prohibition.
_CLASSICAL_REPLACEMENTS = [
    ("外挂", "秘契"),
    ("爆点", "命局转折"),
    ("爽点", "势逆而转"),
    ("脚本", "旧章暗律"),
    ("后门", "阙文旁门"),
    ("直播", "众目公证"),
    ("KPI", "考核功果"),
    ("净收益", "实得余利"),
    ("铁律", "不易之则"),
    ("投资", "下注"),
    ("案例", "旧档"),
    ("卷宗", "旧档"),
    ("模型", "推演之理"),
    ("复核", "复勘"),
    ("概率", "或然之数"),
    ("变量", "易动之数"),
    ("数据", "见闻之实"),
    ("计算", "推演"),
    ("参数", "度数"),
]


def build_classical_style_guard_view(
    architecture_text: str,
    start_chapter: int,
    end_chapter: int,
    max_chars: int = 900,
) -> str:
    """Build a chapter-local directive forbidding modern management/business/
    game-mechanic vocabulary in prose, each with a classical replacement, so the
    generator does not let modern words (投资/案例/模型/概率...) leak into a
    classical-style xianxia narrative.

    Architecture section 136.4 defines the hard table; this directive makes it
    visible to the blueprint generator at write time (the existing
    narrative_purity_validator only catches HUD/data-flow terms, not this family).
    """
    header = f"【古典文风守则】当前章 {start_chapter}-{end_chapter}。正文严禁出现下列现代管理/商业/游戏机制词汇，须替换为古典表达：\n"
    lines = [f"- “{term}” -> “{repl}”" for term, repl in _CLASSICAL_REPLACEMENTS]
    body = "\n".join(lines)
    footer = (
        "\n硬规则：以上词汇不得直接落入正文（含旁白、人物对话、心理描写）；"
        "若确需表达其含义，必须使用古典替换词或改写整句。"
        "角色台词同样受此约束（如商青阙的台词不得说“投资”，须说“下注/纳资”）。"
    )
    out = header + body + footer
    if len(out) > max_chars:
        out = out[: max_chars - 3].rstrip() + "…"
    return out


# --- volume-scope information lock (卷级信息透支防护) ---

_VOLUME_HEADER_RE = re.compile(r"卷(\d+)《[^》]*》[^。\n]*?情节点")
_CHAPTER_RANGE_RE = re.compile(r"第?(\d+)[-—~](\d+)章")


def parse_volume_chapter_boundaries(architecture_text: str) -> list[tuple[int, int, int]]:
    """Parse chapter->volume mapping from plot-point sections.

    Returns a sorted list of (volume_num, start_chapter, end_chapter). Each
    volume's end chapter is the largest chapter number found within its
    plot-point section. Robust to outlier values (caps at prev+200).
    """
    text = architecture_text or ""
    lines = text.split("\n")
    vol_max: dict[int, int] = {}
    current_vol: int | None = None
    for ln in lines:
        vm = _VOLUME_HEADER_RE.search(ln)
        if vm:
            current_vol = int(vm.group(1))
            vol_max.setdefault(current_vol, 0)
        if current_vol is not None:
            for cm in _CHAPTER_RANGE_RE.finditer(ln):
                hi = int(cm.group(2))
                if hi > vol_max[current_vol]:
                    vol_max[current_vol] = hi
    if not vol_max:
        return []
    boundaries: list[tuple[int, int, int]] = []
    sorted_vols = sorted(vol_max.keys())
    prev_end = 0
    for v in sorted_vols:
        end = vol_max[v]
        # Outlier guard: if a parsed end jumps absurdly (>2x prev + 200), the
        # parser likely caught a stray reference. Fall back to prev + 200.
        if prev_end > 0 and end > prev_end * 2 + 200:
            end = prev_end + 200
        boundaries.append((v, prev_end + 1, end))
        prev_end = end
    return boundaries


def chapter_to_volume(chapter: int, boundaries: list[tuple[int, int, int]]) -> int | None:
    """Return the volume number containing *chapter*, or None if unmapped."""
    for vol, lo, hi in boundaries:
        if lo <= chapter <= hi:
            return vol
    return None


# Curated table of the architecture's explicitly-scheduled MAJOR reveals that
# the generator is most prone to front-loading. Each entry: (concept, unlock
# volume, what is allowed before that volume). Mirrors the _FATE_COOLING design:
# a deterministic spec encoded as a constant, not parsed at call time, so the
# directive stays sharp even if prose wording drifts.
_LOCKED_REVEALS: list[tuple[str, int, str]] = [
    ("执笔者/执笔席位的完整机制与真实身份",
     33, "可埋'书写者''某类存在'的残缺暗示，禁止解释其运作、来源或成员名单"),
    ("商青阙的真实身份与守门人角色",
     33, "只能呈现其行为与立场，禁止点明其身份本质或与执笔者的关系"),
    ("天书源海的本质、起源与设定揭面",
     33, "天书只能是'残缺本能'，禁止解释其源头、源海结构或完整规则"),
    ("命轨税的起源与终极运作机制",
     35, "可展示改命代价的体感后果，禁止解释命轨税的规则起源或终极目的"),
    ("伪重启枢纽与静默王朝的真相",
     29, "禁止出现'伪重启''静默王朝'等终局机制概念"),
    ("众生议会与终局制度规则",
     35, "禁止出现终局议政机构、席位制度或'谁来书写命运'的终局命题"),
    ("新秩序人间规则与终局法理",
     39, "禁止预设或描述任何终局秩序框架"),
    ("秦昭野起源古碑的完整真相",
     17, "古碑只能是'不明来历的异象源'，禁止解释其与天书源海或执笔者的关联"),
]


def build_volume_scope_lock_view(
    architecture_text: str,
    start_chapter: int,
    end_chapter: int,
    max_chars: int = 1400,
) -> str:
    """Build a chapter-local directive listing volume-scoped reveals that are
    still locked (must not be explained/resolved) for the given chapter range.

    This complements the foreshadowing lock (section 88) by gating the
    architecture's broader volume-scoped information schedule — preventing the
    generator from front-loading endgame mechanisms, identities, and setting
    truths that the architecture reserves for much later volumes.
    """
    n = int(end_chapter)
    boundaries = parse_volume_chapter_boundaries(architecture_text or "")
    if not boundaries:
        return ""
    current_vol = chapter_to_volume(n, boundaries)
    if current_vol is None:
        return ""

    # Reveal is locked if its unlock volume is strictly greater than current.
    locked = [
        (concept, unlock, hint)
        for concept, unlock, hint in _LOCKED_REVEALS
        if unlock > current_vol
    ]
    if not locked:
        return ""

    lines = [
        f"- 【锁至卷{unlock}】{concept}：{hint}。"
        for concept, unlock, hint in locked
    ]
    header = (
        f"【卷级信息锁定】当前章 {start_chapter}-{end_chapter} 位于卷{current_vol}。"
        "以下终局级设定/机制/身份由架构预留至远期卷次揭面，本章一律禁止"
        "完整解释、命名定义或身份实锤（可留残缺暗示）：\n"
    )
    footer = (
        "\n硬规则：这些概念只能以'未解之谜/残缺线索/角色不自知'形式出现；"
        "禁止任何角色的全知叙述、内心独白完整解释、或旁白设定陈述。"
    )
    out = header + "\n".join(lines) + footer
    if len(out) > max_chars:
        keep: list[str] = []
        used = len(header) + len(footer) + 6
        for ln in lines:
            if used + len(ln) + 1 > max_chars - 24:
                break
            keep.append(ln)
            used += len(ln) + 1
        keep.append("（卷级锁定清单已按优先级截断）")
        out = header + "\n".join(keep) + footer
    return out
