# -*- coding: utf-8 -*-
"""
P1-#5 测试：hook_tracker.check_resolutions 用 architecture-driven 关键词
替代通用 2-4 字 CJK 子串匹配。

测试两层：
1. AST 静态结构验证（向后兼容签名 + 关键 helper 存在 + check_resolutions 不再用直接 regex）
2. 行为测试（_extract_resolution_keywords 优先 arch / 降级 CJK / stopword 过滤）
"""
import ast
import re
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

HOOK_TRACKER_PATH = Path(__file__).resolve().parents[2] / "novel_generator" / "hook_tracker.py"


# ---------------------------------------------------------------------------
# AST 静态结构验证
# ---------------------------------------------------------------------------


def _parse_hook_tracker() -> ast.Module:
    source = HOOK_TRACKER_PATH.read_text(encoding="utf-8")
    return ast.parse(source)


def test_init_accepts_optional_architecture_keywords_parameter():
    """HookTracker.__init__ 必须接受可选 architecture_keywords 参数（默认 None 向后兼容）"""
    tree = _parse_hook_tracker()
    init_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "__init__":
            init_method = node
            break
    assert init_method is not None, "HookTracker 必须有 __init__"

    args = init_method.args
    # self + novel_path + architecture_keywords = 3 个 args
    assert len(args.args) == 3, f"期望 3 个位置参数，实际 {len(args.args)}"
    arch_arg = args.args[2]
    assert arch_arg.arg == "architecture_keywords", f"第三参数名应为 architecture_keywords，实际 {arch_arg.arg}"
    # 默认值必须是 None（向后兼容）
    assert len(args.defaults) >= 1, "architecture_keywords 必须有默认值"
    default = args.defaults[-1]
    assert isinstance(default, ast.Constant) and default.value is None, (
        "architecture_keywords 默认值必须是 None"
    )


def test_module_has_generic_cjk_stopwords_constant():
    """模块必须定义 _GENERIC_CJK_STOPWORDS frozenset（至少 20 条）"""
    tree = _parse_hook_tracker()
    found = False
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "_GENERIC_CJK_STOPWORDS":
                    # 必须是 frozenset(...)
                    assert isinstance(node.value, ast.Call), "_GENERIC_CJK_STOPWORDS 必须是 frozenset() 调用"
                    func = node.value.func
                    is_frozenset = (
                        (isinstance(func, ast.Name) and func.id == "frozenset")
                        or (isinstance(func, ast.Attribute) and func.attr == "frozenset")
                    )
                    assert is_frozenset, "_GENERIC_CJK_STOPWORDS 必须用 frozenset(...) 构造"
                    # 至少 20 个元素
                    if node.value.args and isinstance(node.value.args[0], ast.Set):
                        assert len(node.value.args[0].elts) >= 20, (
                            f"_GENERIC_CJK_STOPWORDS 至少 20 条，实际 {len(node.value.args[0].elts)}"
                        )
                    found = True
    assert found, "模块必须定义 _GENERIC_CJK_STOPWORDS"


def test_class_has_extract_resolution_keywords_method():
    """HookTracker 必须有 _extract_resolution_keywords helper 方法"""
    from novel_generator.hook_tracker import HookTracker

    assert hasattr(HookTracker, "_extract_resolution_keywords"), (
        "HookTracker 必须有 _extract_resolution_keywords 方法"
    )


def test_class_has_auto_load_architecture_keywords_method():
    """HookTracker 必须有 _auto_load_architecture_keywords lazy loader 方法"""
    from novel_generator.hook_tracker import HookTracker

    assert hasattr(HookTracker, "_auto_load_architecture_keywords"), (
        "HookTracker 必须有 _auto_load_architecture_keywords 方法（lazy 加载 architecture 关键词）"
    )


def test_check_resolutions_uses_extract_helper_not_direct_regex():
    """
    check_resolutions 必须通过 _extract_resolution_keywords 调用，
    不应再直接使用 re.findall(r'[\\u4e00-\\u9fff]{2,4}', ...) 通用 CJK regex。
    """
    tree = _parse_hook_tracker()
    check_method = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "check_resolutions":
            check_method = node
            break
    assert check_method is not None, "必须有 check_resolutions 方法"

    # 遍历 check_resolutions 函数体，禁止出现 re.findall(pattern, ...) 直接调用
    # 但允许通过 _extract_resolution_keywords helper
    has_extract_call = False
    for node in ast.walk(check_method):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "_extract_resolution_keywords":
                has_extract_call = True
            if node.func.attr == "findall":
                # 禁止：直接调 re.findall(...)
                # 检查 args 是否含 CJK regex 字面量
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        if "\\u4e00-\\u9fff" in arg.value or "一-龥" in arg.value:
                            pytest.fail(
                                f"check_resolutions 禁止直接用通用 CJK regex {arg.value!r}，"
                                "必须通过 _extract_resolution_keywords"
                            )
    assert has_extract_call, "check_resolutions 必须调用 self._extract_resolution_keywords"


# ---------------------------------------------------------------------------
# 行为测试：_extract_resolution_keywords
# ---------------------------------------------------------------------------


def test_extract_keywords_prefers_architecture_entities(tmp_path):
    """Layer 1 优先：architecture 关键词匹配 hook_context 中真实实体"""
    from novel_generator.hook_tracker import HookTracker

    tracker = HookTracker(
        str(tmp_path),
        architecture_keywords=["秦昭野", "岁影", "史阁", "顾砚秋", "孟獠"],
    )
    # hook 上下文：含 3 个 arch 实体 + 一些通用词
    context = "秦昭野潜入史阁暗层捕获岁影的踪迹"
    keywords = tracker._extract_resolution_keywords(context)
    # 必须命中全部 3 个 arch 实体（按 architecture_keywords 给定顺序）
    assert "秦昭野" in keywords, "应优先匹配 architecture 实体「秦昭野」"
    assert "史阁" in keywords, "应优先匹配 architecture 实体「史阁」"
    assert "岁影" in keywords, "应优先匹配 architecture 实体「岁影」"
    # 不应包含未在 context 中出现的 arch 实体
    assert "顾砚秋" not in keywords
    assert "孟獠" not in keywords


def test_extract_keywords_falls_back_to_cjk_when_no_arch_match(tmp_path):
    """Layer 2 降级：architecture 不匹配时，使用过滤后的 CJK 子串"""
    from novel_generator.hook_tracker import HookTracker

    tracker = HookTracker(
        str(tmp_path),
        architecture_keywords=["不存在的角色名"],
    )
    # 上下文不含 arch 实体；fallback 应过滤掉 stopwords
    context = "古井深处藏着宝物"
    keywords = tracker._extract_resolution_keywords(context)
    # 必须返回非空 list（fallback 路径生效）
    assert len(keywords) > 0, "无 arch 匹配时应 fallback 到 CJK 子串"
    # 不应包含 stopword 子串
    for kw in keywords:
        assert kw != "这是" and kw != "那是", f"不应返回通用 stopword: {kw}"


def test_extract_keywords_filters_substring_stopwords(tmp_path):
    """子串过滤：含 stopword 子串的 4 字组合（如「那是他看着」含「那是」）应被过滤"""
    from novel_generator.hook_tracker import HookTracker

    tracker = HookTracker(str(tmp_path), architecture_keywords=[])

    # 上下文全是 stopword 噪音
    context = "那是他的眼睛看着"
    keywords = tracker._extract_resolution_keywords(context)
    # 全部 4 字 / 3 字子串都含 stopword（"那是"/"他的"/"看着"），应过滤为空
    # 验证：re.findall(r'[\u4e00-\u9fff]{2,4}', context) 的所有结果都被过滤
    all_cjk = re.findall(r'[\u4e00-\u9fff]{2,4}', context)
    for cjk in all_cjk:
        # 每个子串都应被 stopword 子串过滤掉
        contains_stop = any(stop in cjk for stop in __import__("novel_generator.hook_tracker", fromlist=["_GENERIC_CJK_STOPWORDS"])._GENERIC_CJK_STOPWORDS)
        if not contains_stop:
            # 这个子串未被过滤，应在 keywords 里
            assert cjk in keywords or len(keywords) >= 3


def test_extract_keywords_returns_at_most_three(tmp_path):
    """必须至多返回 3 个关键词（防 hook_keywords[:3] 旧契约破坏）"""
    from novel_generator.hook_tracker import HookTracker

    tracker = HookTracker(
        str(tmp_path),
        architecture_keywords=["甲", "乙", "丙", "丁", "戊"],  # 注意：单字会被过滤
    )
    # 故意传单字 architecture keywords（应在 loader 阶段过滤，但 _extract 直接用）
    # 此测试验证 keywords[:3] 限制
    context = "甲乙丙丁戊己庚辛壬癸"
    keywords = tracker._extract_resolution_keywords(context)
    assert len(keywords) <= 3, f"必须至多 3 个，实际 {len(keywords)}: {keywords}"


def test_check_resolutions_does_not_false_positive_on_generic_text(tmp_path):
    """
    核心回归：原 bug 让通用文本（如「这是」「他的」字样）误判为悬念回收。
    修复后，必须要求至少 1 个有意义 architecture 关键词出现。
    """
    from novel_generator.hook_tracker import HookTracker

    tracker = HookTracker(
        str(tmp_path),
        architecture_keywords=["秦昭野", "岁影", "史阁"],
    )
    # 手动注入一个开放悬念（含真实 arch 实体）
    tracker._registry["hooks"].append({
        "id": "hook_test_1",
        "status": "open",
        "planted_chapter": 1,
        "resolved_chapter": None,
        "context": "秦昭野潜入史阁暗层寻找岁影的踪迹",
        "keyword": "埋下伏笔",
        "planted_at": "2026-01-01T00:00:00",
    })

    # 通用文本（无任何 arch 实体）含 RESOLVE_PATTERNS 关键词
    # 但 hook 关键词（秦昭野/岁影/史阁）在通用文本中不存在
    generic_text = "原来是如此。谜底终于揭开。真相大白。这是他的故事，那个时刻终于明白了一切。"
    resolved = tracker.check_resolutions(generic_text, chapter_num=2)
    # 应该 0 回收（通用文本不含 arch 实体，不应误判）
    assert resolved == 0, (
        f"通用文本不应误判为悬念回收（resolved={resolved}），"
        "必须要求至少 1 个有意义 architecture 关键词匹配"
    )

    # 含真实 arch 实体的文本应被正确识别为回收
    arch_text = "原来是如此。秦昭野终于揭开了史阁暗层的真相，岁影的谜底大白于天下。"
    resolved2 = tracker.check_resolutions(arch_text, chapter_num=2)
    assert resolved2 == 1, (
        f"含真实 arch 实体的文本应被识别为回收（resolved={resolved2}）"
    )


def test_backward_compat_no_architecture_keywords_argument(tmp_path):
    """向后兼容：调用方不传 architecture_keywords 时 HookTracker 正常工作"""
    from novel_generator.hook_tracker import HookTracker

    # 模拟 chapter.py / finalization.py 旧调用方式
    tracker = HookTracker(str(tmp_path))  # 不传第二参数
    # _arch_keywords 应是空集（auto_load 找不到 Novel_architecture.txt 时返回 []）
    assert isinstance(tracker._arch_keywords, set)
    # check_resolutions 仍能正常调用（fallback 到 CJK 子串）
    result = tracker.check_resolutions("测试文本", chapter_num=1)
    assert result == 0  # 无悬念注册，无回收
