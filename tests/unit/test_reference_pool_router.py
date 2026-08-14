"""参考池路由器单元测试。

验证架构第1节"20本参考池"被正确解析为结构化引擎，路由选择与指令渲染符合
架构 1.3/1.5 的约束（单章≤2条、含验收硬指标、空架构不崩）。
"""

from __future__ import annotations

import io

from novel_generator.reference_pool_router import (
    ReferenceEntry,
    parse_reference_pool,
    render_reference_directive,
    select_references,
    MAX_REFS_PER_CHAPTER,
)

ARCH_PATH = r"D:\AI_NovelGenerator\wxhyj\Novel_architecture.txt"


def _load_arch() -> str:
    return io.open(ARCH_PATH, encoding="utf-8").read()


class TestParseReferencePool:
    def test_parses_all_20_entries(self):
        pool = parse_reference_pool(_load_arch())
        assert len(pool.entries) == 20

    def test_parses_all_5_routes(self):
        pool = parse_reference_pool(_load_arch())
        assert len(pool.routes) == 5

    def test_entries_have_complete_fields(self):
        pool = parse_reference_pool(_load_arch())
        for e in pool.entries:
            assert e.book, "book empty"
            assert e.priority in ("P1", "P2", "P3"), f"bad priority {e.priority}"
            assert e.insight, f"{e.book} insight empty"
            assert e.method, f"{e.book} method empty"
            assert e.acceptance, f"{e.book} acceptance empty"
            assert e.forbidden, f"{e.book} forbidden empty"

    def test_priority_distribution(self):
        pool = parse_reference_pool(_load_arch())
        counts = {}
        for e in pool.entries:
            counts[e.priority] = counts.get(e.priority, 0) + 1
        # 架构1.3: P1是硬约束，应占多数
        assert counts.get("P1", 0) >= 10

    def test_specific_entry_fields(self):
        pool = parse_reference_pool(_load_arch())
        fanren = pool.find("凡人修仙传")
        assert fanren is not None
        assert fanren.priority == "P1"
        assert "代价" in fanren.acceptance
        assert "碾压" in fanren.forbidden

    def test_empty_architecture_returns_empty_pool(self):
        pool = parse_reference_pool("")
        assert pool.entries == []
        assert pool.routes == []

    def test_malformed_landing_skipped_gracefully(self):
        # 缺落地行的条目应被跳过而非崩溃
        text = """
### 1.1 经典组
1. 《测试书》【P1】
- 借鉴点：测试。
"""
        pool = parse_reference_pool(text)
        assert pool.entries == []


class TestSelectReferences:
    def test_max_two_per_chapter(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=1, scenario_hint="开篇")
        assert len(sel) <= MAX_REFS_PER_CHAPTER

    def test_battle_scene_routes_to_cost_references(self):
        pool = parse_reference_pool(_load_arch())
        # ch4 反杀 → 升级卡点路由 → 凡人修仙传(代价先行)
        sel = select_references(pool, chapter_num=4, scenario_hint="反杀")
        books = [e.book for e in sel]
        assert "凡人修仙传" in books or "奥术神座" in books

    def test_politics_scene_routes_to_group_references(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=12, scenario_hint="权谋")
        books = [e.book for e in sel]
        assert "紫川" in books or "赤心巡天" in books
    def test_ideological_battle_routes_to_group_references(self):
        pool = parse_reference_pool(_load_arch())
        # ch13 蓝图：理念博弈/历史解释权争夺/智斗 → 权谋路由
        sel = select_references(pool, chapter_num=13, scenario_hint="理念博弈 智斗 交锋")
        books = [e.book for e in sel]
        assert "紫川" in books or "赤心巡天" in books

    def test_opening_chapter_uses_opening_route(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=1, scenario_hint="")
        books = [e.book for e in sel]
        # 开篇30章路由：没钱修什么仙/无敌天命/诡秘之主
        assert any(b in books for b in ("诡秘之主", "没钱修什么仙？", "无敌天命"))

    def test_p1_preferred_over_p2(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=50, scenario_hint="厚度")
        # 至少有一条是P1
        assert any(e.priority == "P1" for e in sel)

    def test_exclude_books_respected(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(
            pool, chapter_num=4, scenario_hint="反杀",
            exclude_books=["凡人修仙传", "奥术神座"],
        )
        books = [e.book for e in sel]
        assert "凡人修仙传" not in books
        assert "奥术神座" not in books

    def test_empty_pool_returns_empty(self):
        pool = parse_reference_pool("")
        assert select_references(pool, chapter_num=1) == []


class TestRenderDirective:
    def test_directive_contains_acceptance(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=4, scenario_hint="反杀")
        rendered = render_reference_directive(sel)
        # 坐标系模式：含天花板参照 + 三步升华任务
        assert "天花板" in rendered
        assert "升华" in rendered
        assert "代价" in rendered

    def test_directive_contains_anti_cheat_warning(self):
        pool = parse_reference_pool(_load_arch())
        sel = select_references(pool, chapter_num=1)
        rendered = render_reference_directive(sel)
        # 1.5第4条反作弊：仅提书名不算命中
        assert "伪命中" in rendered or "不计入命中" in rendered

    def test_empty_entries_returns_empty(self):
        assert render_reference_directive([]) == ""

    def test_to_directive_single_entry(self):
        e = ReferenceEntry(
            book="测试", priority="P1", insight="内核",
            scene_type="场景", method="手法", effect="效果",
            acceptance="验收条件", forbidden="禁止项",
        )
        d = e.to_directive()
        assert "P1" in d
        assert "测试" in d
        assert "验收条件" in d


from novel_generator.reference_pool_router import ReferenceHitLog, BOOK_METHOD_TAGS
import tempfile


class TestMethodTag:
    def test_all_20_books_have_tag(self):
        pool = parse_reference_pool(_load_arch())
        for e in pool.entries:
            assert e.method_tag, f"{e.book} missing method_tag"
            assert e.method_tag in BOOK_METHOD_TAGS.values() or e.method_tag == "其他"

    def test_tag_covers_at_least_4_types(self):
        # 架构1.7.3：单卷method_tag至少覆盖4类
        pool = parse_reference_pool(_load_arch())
        tags = {e.method_tag for e in pool.entries}
        assert len(tags) >= 4


class TestHitLog:
    def test_record_and_read(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(5, [pool.find("紫川"), pool.find("赤心巡天")])
        assert set(log.books_in_last_n(2)) == {"紫川", "赤心巡天"}
        assert set(log.tags_in_last_n(1)) == {"制度推进", "人心议题"}

    def test_overwrite_same_chapter(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(5, [pool.find("紫川")])
        log.record(5, [pool.find("诡秘之主")])  # 覆盖
        assert log.books_in_last_n(2) == ["诡秘之主"]

    def test_dehomogenization_excludes_recent_books(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(11, [pool.find("紫川"), pool.find("赤心巡天")])
        # ch12 权谋场景，应避开上一章用过的紫川/赤心巡天
        sel = select_references(pool, 12, "权谋阵营", hit_log=log)
        books = [e.book for e in sel]
        assert "紫川" not in books
        assert "赤心巡天" not in books

    def test_homogenization_warning_on_repeat(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(11, [pool.find("紫川")])
        warnings = log.homogenization_warnings(["制度推进"])
        assert any("重复" in w for w in warnings)

    def test_no_warning_on_fresh_tag(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(11, [pool.find("紫川")])  # 制度推进
        warnings = log.homogenization_warnings(["谜题回收"])
        assert warnings == []

    def test_empty_log_returns_empty(self, tmp_path):
        log = ReferenceHitLog(str(tmp_path))
        assert log.books_in_last_n(2) == []
        assert log.homogenization_warnings(["谜题回收"]) == []

    def test_persists_across_instances(self, tmp_path):
        pool = parse_reference_pool(_load_arch())
        log1 = ReferenceHitLog(str(tmp_path))
        log1.record(3, [pool.find("诡秘之主")])
        log2 = ReferenceHitLog(str(tmp_path))
        assert log2.books_in_last_n(2) == ["诡秘之主"]

class TestReferenceAcceptance:
    """参考池技法验收（架构1.5反伪命中）—— quality_loop 集成层。"""

    def test_pseudo_hit_detected_no_cost(self, tmp_path):
        from novel_generator.quality_loop_controller import QualityLoopController
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(13, [pool.find("紫川"), pool.find("赤心巡天")])
        class _F:
            novel_path = str(tmp_path)
        method = QualityLoopController._check_reference_acceptance
        # 正文无任何代价/后果/失去词 → 伪命中
        issues, books = method(
            _F(), "风雪中他查阅古籍，与史官交锋后离开。", 13
        )
        assert books == ["紫川", "赤心巡天"]
        assert len(issues) == 1
        assert "伪命中" in issues[0]

    def test_real_fulfillment_passes(self, tmp_path):
        from novel_generator.quality_loop_controller import QualityLoopController
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(13, [pool.find("紫川")])
        class _F:
            novel_path = str(tmp_path)
        method = QualityLoopController._check_reference_acceptance
        # 正文含「折损」「代价」→ 通过
        issues, books = method(
            _F(), "他付出了折损记忆的代价，换得一线生机。", 13
        )
        assert issues == []

    def test_no_log_skips_check(self, tmp_path):
        from novel_generator.quality_loop_controller import QualityLoopController
        class _F:
            novel_path = str(tmp_path)
        method = QualityLoopController._check_reference_acceptance
        # 无 hit_log 记录的章节 → 跳过
        issues, books = method(_F(), "任意正文", 999)
        assert issues == []
        assert books == []

    def test_cost_marker_variants(self, tmp_path):
        from novel_generator.quality_loop_controller import QualityLoopController
        pool = parse_reference_pool(_load_arch())
        log = ReferenceHitLog(str(tmp_path))
        log.record(1, [pool.find("诡秘之主")])
        class _F:
            novel_path = str(tmp_path)
        method = QualityLoopController._check_reference_acceptance
        for marker in ("代价", "后果", "失去", "牺牲", "折损", "耗尽"):
            issues, _ = method(_F(), f"他承受了不可逆的{marker}。", 1)
            assert issues == [], f"代价词 {marker} 未被识别"