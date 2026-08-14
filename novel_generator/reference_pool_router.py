"""参考池路由器：把架构第1节"20本参考池"从文档变成生成引擎。

架构文件定义了一套完整的参考池系统（20本顶级网文 + 场景路由 + 验收门禁），
但此前在代码层零实现——正文生成时参考池被 18000 字预算挤掉，LLM 不会
"特意借鉴"。本模块负责：
1. 解析架构第1节，提取每条参考的结构化借鉴点；
2. 按章节蓝图（章节号 + 场景类型）匹配 1-2 条参考；
3. 渲染成"技法坐标系"指令文本，供 draft prompt 单独注入（不走架构大锅，
   避免被挤掉）。

设计哲学（经用户校准）：参考池不是"本章用A下章用B"的填空题。它是一个
**技法坐标系**——告诉 LLM"同类场景被顶级网文写到天花板大概长这样"，然后
让 LLM 深度判断本章真正需要哪种叙事效果，从范例里提取**可迁移的原理**
（而非具体手法），再基于本章独家素材升华。验收不是"出现了代价"，而是
"这章做出了有依据的技法选择并做到极致、有辨识度"。
"""

from __future__ import annotations

import logging
import re
from dataclasses import asdict, dataclass, field

logger = logging.getLogger(__name__)

# 单章最多调用参考数（架构 1.3 第2条）
MAX_REFS_PER_CHAPTER = 2

# 参考→规范手法标签映射（架构 1.7.1 的8个规范标签 + 少量描述性补位）。
# 用于去同质化：架构 1.6.7 禁止同一手法标签连续两章复用，3章需覆盖≥2类。
BOOK_METHOD_TAGS: dict[str, str] = {
    "诡秘之主": "谜题回收",
    "奥术神座": "认知推导",
    "一世之尊": "历史回响",
    "凡人修仙传": "代价兑现",
    "地煞七十二变": "氛围换气",
    "灭运图录": "气运博弈",
    "佛本是道": "世界扩容",
    "紫川": "制度推进",
    "遮天": "世界扩容",
    "仙逆": "代价兑现",
    "没钱修什么仙？": "现实压力",
    "玄鉴仙族": "制度推进",
    "夜无疆": "未知压迫",
    "苟在初圣魔门当人材": "隐锋爆发",
    "借剑": "关系博弈",
    "赤心巡天": "人心议题",
    "无敌天命": "快节拍回报",
    "太荒吞天诀": "资源驱动",
    "剑来": "人心议题",
    "剑道第一仙": "认知推导",
}

_BOOK_RE = re.compile(r"\d+\.\s*《(.+?)》【(P[123])】")
_INSIGHT_RE = re.compile(r"借鉴点[:：]\s*(.+)")
# 落地行：在【场景】用【手法】达成【效果】;验收【验收】;禁借【禁借】
_LANDING_RE = re.compile(
    r"在【(.+?)】用【(.+?)】达成【(.+?)】"
    r"[;；]\s*验收【(.+?)】"
    r"[;；]\s*禁借【(.+?)】"
)
# 1.6 场景-参考快速路由表：序号. 场景（说明）：优先调用《a》《b》《c》。
_ROUTE_RE = re.compile(r"优先调用((?:《.+?》)+)")


@dataclass(frozen=True)
class ReferenceEntry:
    """一条参考池借鉴点。"""

    book: str
    priority: str  # P1 / P2 / P3
    insight: str
    scene_type: str
    method: str
    effect: str
    acceptance: str
    forbidden: str

    @property
    def method_tag(self) -> str:
        """返回规范手法标签（架构1.7.2），用于去同质化统计。"""
        return BOOK_METHOD_TAGS.get(self.book, "其他")

    def to_directive(self) -> str:
        """渲染成给 LLM 的坐标系条目（单条）。"""
        return (
            f"《{self.book}》[{self.priority}] —— {self.insight}\n"
            f"  它怎么把这类场景写到天花板：{self.method} → {self.effect}\n"
            f"  天花板长这样：{self.acceptance}\n"
            f"  它的失败模式（你尤其要避开）：{self.forbidden}"
        )


@dataclass
class RouteRule:
    """1.6 场景-参考快速路由一条。"""

    scenario: str  # 场景类型关键词，如 "开篇30章"
    chapter_range: tuple[int, int]  # 章节号区间，(0,0) 表示不限
    books: list[str]


@dataclass
class ReferencePool:
    """解析后的参考池快照。"""

    entries: list[ReferenceEntry] = field(default_factory=list)
    routes: list[RouteRule] = field(default_factory=list)

    def find(self, book: str) -> ReferenceEntry | None:
        for e in self.entries:
            if e.book == book:
                return e
        return None


def _strip_brackets_books(raw: str) -> list[str]:
    return re.findall(r"《(.+?)》", raw)


def parse_reference_pool(architecture_text: str) -> ReferencePool:
    """解析架构第1节，返回结构化参考池。

    解析失败时返回空池（不抛异常），保证生成链路不被参考池解析阻断。
    """
    text = architecture_text or ""
    pool = ReferencePool()

    # ---- 解析 1.1 / 1.2 的 20 条参考 ----
    # 每条结构：序号. 《书》【Pn】 + 借鉴点行 + 落地行
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = _BOOK_RE.search(line)
        if m:
            book, priority = m.group(1), m.group(2)
            insight = ""
            landing = ""
            # 向下扫描，最多看 6 行，找到借鉴点行和落地行
            for j in range(i + 1, min(i + 7, len(lines))):
                jl = lines[j]
                if _BOOK_RE.search(jl):  # 碰到下一条，停
                    break
                if not insight:
                    mi = _INSIGHT_RE.search(jl)
                    if mi:
                        insight = mi.group(1).strip()
                if not landing:
                    ml = _LANDING_RE.search(jl)
                    if ml:
                        landing = jl.strip()
                if insight and landing:
                    break
            entry = _build_entry(book, priority, insight, landing)
            if entry:
                pool.entries.append(entry)
            i = j  # 跳到下一条起点
        else:
            i += 1

    # ---- 解析 1.6 场景-参考快速路由 ----
    pool.routes = _parse_scene_routes(text)

    if not pool.entries:
        logger.warning("参考池解析为空，检查架构第1节格式")
    return pool


def _build_entry(
    book: str, priority: str, insight: str, landing: str
) -> ReferenceEntry | None:
    if not landing:
        logger.debug("参考《%s》缺少落地行，跳过", book)
        return None
    ml = _LANDING_RE.search(landing)
    if not ml:
        logger.debug("参考《%s》落地行格式不符，跳过", book)
        return None
    scene_type, method, effect, acceptance, forbidden = ml.groups()
    return ReferenceEntry(
        book=book,
        priority=priority,
        insight=insight or "",
        scene_type=scene_type,
        method=method,
        effect=effect,
        acceptance=acceptance,
        forbidden=forbidden,
    )


_ROUTE_SCENARIOS: list[tuple[str, tuple[int, int]]] = [
    ("开篇30章", (1, 30)),
    ("升级卡点", (0, 0)),
    ("权谋战争", (0, 0)),
    ("世界扩容", (0, 0)),
    ("中后期厚度", (0, 0)),
]


def _parse_scene_routes(text: str) -> list[RouteRule]:
    """解析 1.6 节的 5 条场景路由。"""
    routes: list[RouteRule] = []
    # 定位 1.6 节
    start = None
    end = None
    for idx, ln in enumerate(text.splitlines()):
        if "1.6" in ln and "场景" in ln:
            start = idx
        elif start is not None and re.match(r"###\s*1\.\d", ln):
            end = idx
            break
    if start is None:
        return routes
    block = "\n".join(text.splitlines()[start : end if end else None])

    for scenario, ch_range in _ROUTE_SCENARIOS:
        # 找到包含该场景关键词的路由行
        for ln in block.splitlines():
            if scenario in ln:
                mb = _ROUTE_RE.search(ln)
                if mb:
                    books = _strip_brackets_books(mb.group(1))
                    if books:
                        routes.append(
                            RouteRule(scenario, ch_range, books)
                        )
                break
    return routes


# 场景关键词 -> 路由表里的 scenario 名（蓝图场景类型归一化）
_SCENARIO_ALIASES: dict[str, str] = {
    "开篇": "开篇30章",
    "留存": "开篇30章",
    "立钩": "开篇30章",
    "升级": "升级卡点",
    "突破": "升级卡点",
    "升阶": "升级卡点",
    "卡点": "升级卡点",
    "战斗": "升级卡点",
    "越级": "升级卡点",
    "反杀": "升级卡点",
    "求生": "升级卡点",
    "推导": "升级卡点",
    "认知": "升级卡点",
    "权谋": "权谋战争",
    "政治": "权谋战争",
    "阵营": "权谋战争",
    "战争": "权谋战争",
    "群像": "权谋战争",
    "理念": "权谋战争",
    "智斗": "权谋战争",
    "博弈": "权谋战争",
    "交锋": "权谋战争",
    "解释权": "权谋战争",
    "质问": "权谋战争",
    "扩容": "世界扩容",
    "世界": "世界扩容",
    "地图": "世界扩容",
    "跃迁": "世界扩容",
    "厚度": "中后期厚度",
    "人心": "中后期厚度",
    "价值": "中后期厚度",
    "抉择": "中后期厚度",
}


def _normalize_scenario(hint: str) -> str:
    """把蓝图里的场景关键词归一化到 1.6 路由表的 scenario 名。"""
    if not hint:
        return ""
    for kw, scenario in _SCENARIO_ALIASES.items():
        if kw in hint:
            return scenario
    return ""


def select_references(
    pool: ReferencePool,
    chapter_num: int,
    scenario_hint: str = "",
    *,
    max_refs: int = MAX_REFS_PER_CHAPTER,
    exclude_books: list[str] | None = None,
    hit_log: "ReferenceHitLog | None" = None,
) -> list[ReferenceEntry]:
    """为本章挑选 1-2 条参考作为技法坐标系。

    选取优先级：
    1. 场景路由命中（1.6 表）且章节号在区间内；
    2. 无场景命中时，按章节号落入"开篇30章"或"中后期"用默认路由；
    3. 按 P1>P2>P3 排序，取前 max_refs 条；
    4. 去除 exclude_books（用于去同质化：排除上一章用过的）。

    注意：这只是坐标系初筛，不是"必须套用"。LLM 会基于本章素材深度
    判断并升华，可能完全不照搬任何一条（见 render_reference_directive）。
    """
    if not pool.entries:
        return []

    exclude = set(exclude_books or [])
    # 去同质化：近2章用过的书并入排除集（架构1.6.7）
    recent_tags: list[str] = []
    if hit_log is not None:
        exclude |= set(hit_log.books_in_last_n(2))
        recent_tags = hit_log.tags_in_last_n(1)
    scenario = _normalize_scenario(scenario_hint)

    # 收集候选：先按场景路由
    candidates: list[ReferenceEntry] = []
    seen_books: set[str] = set()

    # 1. 场景路由命中
    for rule in pool.routes:
        if scenario and rule.scenario == scenario:
            lo, hi = rule.chapter_range
            ch_ok = (lo == 0 and hi == 0) or (lo <= chapter_num <= hi)
            if ch_ok:
                for bk in rule.books:
                    if bk in exclude or bk in seen_books:
                        continue
                    entry = pool.find(bk)
                    if entry:
                        candidates.append(entry)
                        seen_books.add(bk)

    # 2. 章节号兜底：开篇30章 / 中后期厚度
    if not candidates:
        fallback_route = None
        for rule in pool.routes:
            if chapter_num <= 30 and rule.scenario == "开篇30章":
                fallback_route = rule
                break
            if chapter_num > 30 and rule.scenario == "中后期厚度":
                fallback_route = rule
                break
        if fallback_route:
            for bk in fallback_route.books:
                if bk in exclude or bk in seen_books:
                    continue
                entry = pool.find(bk)
                if entry:
                    candidates.append(entry)
                    seen_books.add(bk)

    # 3. 候选不足时，补 P1 通用条目（保证总有坐标系注入）
    if len(candidates) < max_refs:
        p1_left = [
            e for e in pool.entries
            if e.priority == "P1"
            and e.book not in exclude
            and e.book not in seen_books
        ]
        for e in p1_left:
            if len(candidates) >= max_refs:
                break
            candidates.append(e)
            seen_books.add(e.book)

    # 4. 按 P1>P2>P3 排序
    order = {"P1": 0, "P2": 1, "P3": 2}
    # 去同质化：同优先级内避开上一章用过的手法标签（架构1.6.7）
    def _sort_key(e: ReferenceEntry):
        tag_penalty = 1 if (recent_tags and e.method_tag in recent_tags) else 0
        return (order.get(e.priority, 9), tag_penalty)
    candidates.sort(key=_sort_key)
    return candidates[:max_refs]


def render_reference_directive(entries: list[ReferenceEntry]) -> str:
    """把选中的参考渲染成 draft prompt 注入用的"技法坐标系"指令块。

    坐标系模式：范例只提供"天花板长什么样"，具体写法由 LLM 基于本章
    独家素材深度判断 + 升华。避免"套模板"，强制技法自觉。
    """
    if not entries:
        return ""
    header = (
        "【技法坐标系·天花板参照】下面是同类场景被顶级网文写到天花板时的样子。"
        "这不是要你照搬——它们提供的是\"什么叫做到了极致\"的参照系，以及各自"
        "踩过的坑。"
    )
    body = "\n\n".join(e.to_directive() for e in entries)
    footer = (
        "\n\n【你的任务·三步】"
        "1. 先判断：本章真正要击中读者的哪种体验（悬念/痛感/厚度/爽感的可信度）？"
        "不要为了用某本参考而硬套。"
        "2. 再提取：从上面范例中提炼可迁移的\"原理\"（为什么它生效），而不是照搬手法。"
        "3. 最后升华：用本章独家的人物/伏笔/节拍，把这个原理写成比范例更贴合本作的样子。"
        "\n【交付标准】这章必须有一个让读者记得住的瞬间，且你能说清它用的是哪一类"
        "技法、为什么比套路写法更好。如果正文读起来和任意一章通用修仙文没有区别，"
        "即视为未达标。仅提书名不触发技法，不计入命中。"
    )
    return f"{header}\n\n{body}{footer}"


def to_log_dict(entries: list[ReferenceEntry]) -> list[dict]:
    """序列化成 reference_hit_log 用的记录骨架（供 finalize 填充证据句）。"""
    return [asdict(e) for e in entries]

import json
import os


class ReferenceHitLog:
    """参考池命中日志：跨章去同质化 + 命中验证的持久化层。

    落地架构 1.4（reference_hit_log 模板）/1.6.7（去同质化门禁）/1.7.2（method_tag 统计）。
    存储在项目目录的 reference_hit_log.json，每章生成后追加一条记录。
    """

    def __init__(self, project_dir: str):
        self.path = os.path.join(project_dir, "reference_hit_log.json")
        self.records: list[dict] = self._load()

    def _load(self) -> list[dict]:
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return []

    def _save(self) -> None:
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.records, f, ensure_ascii=False, indent=2)
        except OSError as e:
            logger.warning("参考池日志写入失败: %s", e)

    def record(self, chapter: int, entries: list[ReferenceEntry]) -> None:
        """记录本章命中的参考（生成后调用）。同章重复调用会覆盖该章记录。"""
        self.records = [r for r in self.records if r.get("chapter") != chapter]
        for e in entries:
            self.records.append({
                "chapter": chapter,
                "book": e.book,
                "priority": e.priority,
                "method_tag": e.method_tag,
                "insight": e.insight,
                "acceptance": e.acceptance,
            })
        # 按章节排序，便于人工查看
        self.records.sort(key=lambda r: (r.get("chapter", 0), r.get("book", "")))
        self._save()

    def books_in_last_n(self, n_chapters: int) -> list[str]:
        """最近 n_chapters 章用过的书（去重）。"""
        if not self.records:
            return []
        max_ch = max(r.get("chapter", 0) for r in self.records)
        threshold = max_ch - n_chapters
        return list({r["book"] for r in self.records if r.get("chapter", 0) > threshold})

    def tags_in_last_n(self, n_chapters: int) -> list[str]:
        """最近 n_chapters 章用过的手法标签。"""
        if not self.records:
            return []
        max_ch = max(r.get("chapter", 0) for r in self.records)
        threshold = max_ch - n_chapters
        return list({r["method_tag"] for r in self.records if r.get("chapter", 0) > threshold})

    def homogenization_warnings(self, current_tags: list[str]) -> list[str]:
        """检查本章标签是否触发去同质化门禁（架构 1.6.7）。返回警告列表。

        1. 上一章用过的标签不应在本章复用；
        2. 近3章应覆盖≥2类不同标签。
        """
        warnings: list[str] = []
        if not self.records:
            return warnings
        max_ch = max(r.get("chapter", 0) for r in self.records)
        prev_tags = {
            r["method_tag"] for r in self.records if r.get("chapter", 0) == max_ch
        }
        overlap = set(current_tags) & prev_tags
        if overlap:
            warnings.append(
                f"去同质化警告：标签 {overlap} 与上一章重复（架构1.6.7禁止连续复用）"
            )
        last3 = self.tags_in_last_n(2)  # 含当前max_ch，再加前2章
        if len(set(last3) | set(current_tags)) < 2 and (last3 or current_tags):
            warnings.append("去同质化警告：近3章手法标签覆盖<2类")
        return warnings
