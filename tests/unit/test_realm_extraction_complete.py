# -*- coding: utf-8 -*-
"""FIX-81: extract_realms_from_architecture must capture ALL realms, including
the last one, instead of stopping early when an inline term ("三轨") appears
inside a realm's description.

Before the fix, the "三轨" stop-keyword matched inside realm #8 (归真)'s
description ("三轨主副关系完成归一"), truncating the section before realm #9
(执笔). This silently dropped the final realm from the cultivation system.
"""
from prompts.constants import extract_realms_from_architecture


_ARCH_WITH_NINE_REALMS = """## 4. 修行与战力系统

### 4.1 通用九境

1. 引炁（入门建链）
- 核心能力：感知炁流、建立周天。

2. 锻骨（躯壳重构）
- 核心能力：骨血强化、抗打击上升。

3. 开府（内府成域）
- 核心能力：体内术法内府成型。

4. 结丹（核心固化）
- 核心能力：形成可复用的核心法丹。

5. 化婴（意志具象）
- 核心能力：法丹化婴，心智与术法耦合。

6. 观天（规则观测）
- 核心能力：可观测局部规则纹理。

7. 合道（法则接驳）
- 核心能力：与某条法则长期接驳。

8. 归真（自洽归一）
- 核心能力：三轨主副关系完成归一，术法高度自洽。

9. 执笔（规则书写）
- 核心能力：可在限定范围内书写、修订、冻结规则条目。

跨境边界与硬约束：
1. 允许越阶。
"""


class TestRealmExtractionComplete:
    def test_all_nine_realms_extracted(self):
        realms = extract_realms_from_architecture(_ARCH_WITH_NINE_REALMS)
        assert realms == ["引炁", "锻骨", "开府", "结丹", "化婴", "观天", "合道", "归真", "执笔"], realms

    def test_last_realm_not_dropped_by_inline_term(self):
        realms = extract_realms_from_architecture(_ARCH_WITH_NINE_REALMS)
        assert "执笔" in realms, "9th realm '执笔' was dropped by inline '三轨' stop-keyword"

    def test_real_from_wxhyj_architecture(self):
        from pathlib import Path
        arch = Path("wxhyj/Novel_architecture.txt").read_text(encoding="utf-8", errors="replace")
        realms = extract_realms_from_architecture(arch)
        assert "执笔" in realms, f"wxhyj architecture missing 9th realm: {realms}"
        assert len(realms) == 9, f"expected 9 realms, got {len(realms)}: {realms}"
