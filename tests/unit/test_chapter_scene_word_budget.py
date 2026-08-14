# -*- coding: utf-8 -*-
"""Regression: 分场景生成的动态字数预算控制。

背景（2026-07-25）：实测 9/12 章字数超标，ch8 达 23524 字（目标 6000）。
根因：generate_chapter_by_scenes 把 N 个场景拼接，每个场景只有软字数建议，
无总字数上限。LLM 普遍超出场景目标字数，N 倍叠加导致整章严重超标。

修复：按累计进度动态调整每场景的 dynamic_target，逼近 hard_cap 时压缩，
压缩态（<800字）用强措辞提示。本测试用 mock adapter 控制场景返回字数，
验证 (1) 正常时不破坏目标、(2) 超标时后续场景目标被压缩、(3) 压缩态
出现强措辞、(4) 不截断已生成内容。
"""
from __future__ import annotations

import re

from novel_generator import chapter as chapter_module


class _TargetRecordingAdapter:
    """记录每次调用收到的 dynamic_target 和完整 prompt，返回脚本化定长文本。"""

    def __init__(self, scene_char_count: int) -> None:
        self._scene_char_count = scene_char_count
        self.targets: list[int] = []
        self.prompts: list[str] = []
        self.calls = 0

    def invoke(self, prompt: str) -> str:
        # 从 prompt 里提取 "目标字数：约 N 字" 中的 N
        m = re.search(r"目标字数：约 (\d+) 字", prompt)
        self.targets.append(int(m.group(1)) if m else -1)
        self.prompts.append(prompt)
        self.calls += 1
        # 返回固定长度的场景正文（够过 >=50 字的空值校验）
        return "场景正文内容。" * (self._scene_char_count // 8)


def _blueprint_with_n_markers(n: int) -> str:
    parts = []
    for i in range(n):
        parts.append(f"场景{i}：事件{i}发生。")
    return "".join(parts)


def _stub_scenes(n: int):
    return [{"label": f"s{i}", "instruction": f"i{i}", "content": f"c{i}"} for i in range(n)]


def test_dynamic_target_stays_near_default_when_scenes_on_budget(monkeypatch) -> None:
    """当每个场景返回接近目标字数时，dynamic_target 不应被压缩。"""
    monkeypatch.setattr(
        chapter_module, "_split_blueprint_into_scenes", lambda bp, mx: _stub_scenes(4)
    )
    adapter = _TargetRecordingAdapter(1500)
    chapter_module.generate_chapter_by_scenes(
        chapter_prompt="BASE",
        blueprint_summary=_blueprint_with_n_markers(4),
        llm_adapter=adapter,
        max_scenes=4,
        scene_target_words=1500,
    )
    # 没有场景被压缩（所有 target 应 >= 1000，接近 1500）
    assert all(t >= 1000 for t in adapter.targets), (
        f"non-compressed targets: {adapter.targets}"
    )
    # 正常态不应出现压缩强措辞
    assert not any("硬性上限" in p for p in adapter.prompts), (
        "compression wording should not appear when on-budget"
    )


def test_dynamic_target_compresses_when_scenes_overshoot(monkeypatch) -> None:
    """当场景持续超长时，后续场景的 dynamic_target 必须被压缩。"""
    monkeypatch.setattr(
        chapter_module, "_split_blueprint_into_scenes", lambda bp, mx: _stub_scenes(4)
    )
    adapter = _TargetRecordingAdapter(4000)
    chapter_module.generate_chapter_by_scenes(
        chapter_prompt="BASE",
        blueprint_summary=_blueprint_with_n_markers(4),
        llm_adapter=adapter,
        max_scenes=4,
        scene_target_words=1500,
    )
    # 第一个场景不受压缩（开头还没有累计）。后面场景应明显小于 1500。
    assert adapter.targets[0] >= 1000, f"first target should be near default: {adapter.targets}"
    compressed = adapter.targets[1:]
    assert any(t < 1000 for t in compressed), (
        f"expected later scenes compressed, targets: {adapter.targets}"
    )
    # 压缩态 target < 800 时，prompt 必须出现强措辞
    assert any(t < 800 for t in compressed), (
        f"expected at least one scene in compression mode (<800), targets: {adapter.targets}"
    )
    # 至少有一个 prompt 出现压缩强措辞
    assert any("硬性上限" in p for p in adapter.prompts), (
        "compression wording (硬性上限) should appear in at least one scene prompt"
    )


def test_no_truncation_all_scenes_preserved(monkeypatch) -> None:
    """动态预算只调整目标字数，不截断已生成内容 —— 所有场景必须出现在结果里。"""
    monkeypatch.setattr(
        chapter_module, "_split_blueprint_into_scenes", lambda bp, mx: _stub_scenes(3)
    )
    adapter = _TargetRecordingAdapter(5000)  # 每场景严重超标
    result = chapter_module.generate_chapter_by_scenes(
        chapter_prompt="BASE",
        blueprint_summary=_blueprint_with_n_markers(3),
        llm_adapter=adapter,
        max_scenes=3,
        scene_target_words=1500,
    )
    # 三个场景都在结果里（不会被截断，只调目标）
    assert "场景正文内容。" in result
    # 确认调用了 3 次（没有提前 break）
    assert adapter.calls == 3
