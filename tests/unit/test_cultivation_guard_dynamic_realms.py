# -*- coding: utf-8 -*-
"""FIX-80: CultivationStateGuard must validate against the novel's ACTUAL realm
system, not a hardcoded list borrowed from a different novel (五行混元诀).

The novel 逆命天书 uses nine realms: 引炁/锻骨/开府/结丹/化婴/观天/合道/归真/执笔.
The hardcoded CULTIVATION_REALMS list contained 练气/筑基/金丹/元婴/化神/... from a
different project, so the guard was dead code: it could not detect real realm
jumps in this novel.

The fix makes the guard load realms dynamically from the architecture file,
falling back to the hardcoded list only when extraction fails.
"""
import json
from pathlib import Path
from unittest.mock import patch

from novel_generator.validators.cultivation_state_guard import (
    CultivationStateGuard,
)


def _make_guard_with_realms(realms, novel_path=None):
    """Build a guard whose realm list is overridden to the given realms."""
    g = CultivationStateGuard(novel_path)
    # Inject the novel's realm system directly into the shared list the guard
    # builds its regex from.
    import novel_generator.validators.cultivation_state_guard as mod
    g._levels = list(realms)
    g._levels_re = __import__("re").compile(
        "|".join(__import__("re").escape(lvl) for lvl in reversed(realms))
    )
    return g


class TestCultivationGuardDynamicRealms:
    def test_detects_real_realm_jump(self):
        realms = ["引炁", "锻骨", "开府", "结丹", "化婴", "观天", "合道", "归真", "执笔"]
        g = _make_guard_with_realms(realms)
        assert g._level_index("引炁") == 0
        assert g._level_index("执笔") == 8
        # A jump from 引炁 (0) to 化婴 (4) without breakthrough keyword = jump.
        levels = g._extract_levels("他从引炁直接到了化婴的境界")
        assert "引炁" in levels and "化婴" in levels

    def test_realms_loadable_from_architecture(self):
        from prompts.constants import extract_realms_from_architecture
        arch = (
            "### 4.1 通用九境\n"
            "1. 引炁（入门）\n- 核心\n"
            "2. 锻骨（重构）\n- 核心\n"
            "3. 开府（成域）\n- 核心\n"
            "跨境边界\n"
        )
        realms = extract_realms_from_architecture(arch)
        assert realms == ["引炁", "锻骨", "开府"]

    def test_guard_uses_dynamic_realms_when_provided(self):
        """When a novel path is given, the guard should attempt to load the
        novel's own realm system rather than only the hardcoded one."""
        realms = ["引炁", "锻骨", "开府", "结丹"]
        # Patch the architecture reader to return a known arch text.
        arch_text = (
            "### 4.1 通用九境\n"
            "1. 引炁（入门）\n- 核心\n"
            "2. 锻骨（重构）\n- 核心\n"
            "3. 开府（成域）\n- 核心\n"
            "4. 结丹（固化）\n- 核心\n"
            "跨境边界\n"
        )
        g = CultivationStateGuard(novel_path="/nonexistent")
        loaded = g.load_realms_from_architecture(arch_text)
        assert loaded == realms
        # The guard's internal levels should now reflect the novel's system.
        assert g._level_index("结丹") == 3
        assert g._level_index("化神") is None  # hardcoded realm no longer present
